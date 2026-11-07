"""Donanım gerektirmeyen çekirdek parçaların testleri.

Çalıştır:  .venv/bin/python -m pytest -q
"""

import pytest

from jarvis.commands import SHUTDOWN, SLEEP, system_command
from jarvis.llm import split_sentences
from jarvis.stt import is_hallucination
from jarvis.tts.textnorm import clean_for_speech, prepare


@pytest.mark.parametrize("text, expected", [
    ("Jarvis tamamen kapan", SHUTDOWN),
    ("Jarvis, tamamen kapan.", SHUTDOWN),
    ("tamamen kapan", SHUTDOWN),
    ("Jarvis kapan", SLEEP),
    ("Jarvis, Kapan", SLEEP),          # Whisper'ın gerçek çıktısı
    ("kapan", SLEEP),
    ("Tamam Jarvis, kapanabilirsin.", SLEEP),
    ("Teşekkürler Jarvis, uyu.", SLEEP),
    ("Spotify'ı kapat", None),          # araç komutu, uyku değil
    ("Pencereyi kapan diye bağırdım", None),
    ("Nasılsın Jarvis", None),
    ("Kapanış saati kaçta?", None),
])
def test_system_command(text, expected):
    assert system_command(text) == expected


def test_split_sentences_waits_for_space():
    done, rest = split_sentences("Buyurun efendim. Saat on")
    assert done == ["Buyurun efendim."]
    assert rest == "Saat on"


def test_split_sentences_keeps_decimal_and_abbreviation():
    done, rest = split_sentences("Pil 8.5 saat dayanır. Dr. Ahmet geldi mi? ")
    assert done == ["Pil 8.5 saat dayanır.", "Dr. Ahmet geldi mi?"]
    assert rest == ""


def test_clean_for_speech_removes_emoji_and_markdown():
    assert clean_for_speech("**Elbette** efendim! 😊 🎵") == "Elbette efendim!"
    assert clean_for_speech("- madde bir\n- madde iki") == "madde bir madde iki"


def test_prepare_numbers_and_words():
    out = prepare("Saat 14:30'da Claude Code'da %45 CPU.")
    assert "on dört otuz" in out
    assert "yüzde kırk beş" in out
    assert "Klod kod" in out or "klod kod" in out.lower()
    assert "si pi yu" in out.lower()
    assert "[[ sˈaat ]]" in out          # kulakla seçilen telaffuz
    assert out.endswith(".")


def test_prepare_phoneme_fix_only_exact_word():
    assert "[[" not in prepare("Saatler geçmiyor.")
    assert "[[ ilcˈi ]]" in prepare("ilki onda.")


@pytest.mark.parametrize("text, bad", [
    ("Altyazı M.K.", True),
    ("İzlediğiniz için teşekkürler.", True),
    ("Teşekkürler Jarvis.", False),
    ("YouTube'u aç.", False),
])
def test_hallucination(text, bad):
    assert is_hallucination(text) is bad


@pytest.mark.parametrize("text, small", [
    ("Nasılsın Jarvis?", True), ("Jarvis, teşekkürler.", True), ("Günaydın!", True), ("Hey Jarvis naber", True),
    ("Nasılsın, pilim kaç?", False), ("Teşekkürler, şimdi müziği durdur", False), ("YouTube'u aç", False),
])
def test_smalltalk(text, small):
    from jarvis.commands import is_smalltalk
    assert is_smalltalk(text) is small


# ---------------------------------------------------------------- arayüz (Aşama 2.5)
def test_mode_command():
    from jarvis.commands import mode_command
    assert mode_command("Jarvis panel modu") == "panel"
    assert mode_command("normal pencereye geç") == "window"
    assert mode_command("Tam ekran moduna geç") == "hud"
    assert mode_command("YouTube'u tam ekran yap") is None      # video tam ekranı, mod değil
    assert mode_command("saat kaç") is None


def test_bus_history_merges_continuation():
    from jarvis.bus import NullBus
    b = NullBus()
    b.message("user", "nasılsın")
    b.message("jarvis", "İyiyim efendim.")
    b.message("more", "Size nasıl yardımcı olabilirim?")
    b.message("more", "")                       # boş mesaj yok sayılır
    assert list(b.history) == [("user", "nasılsın"),
                               ("jarvis", "İyiyim efendim. Size nasıl yardımcı olabilirim?")]


def test_bus_answer_only_while_confirming():
    from jarvis.bus import NullBus
    b = NullBus()
    b.answer(True)                              # onay beklenmiyorken basılan düğme yok sayılır
    assert b.answers.empty()
    b.set_state("confirm", "Açayım mı efendim?")
    b.answer(True)
    assert b.answers.get_nowait() is True and b.wakeup.is_set()


def test_bus_dbus_roundtrip(tmp_path):
    import shutil
    import subprocess
    import pytest
    from jarvis.bus import NAME, PATH, AlreadyRunning, Bus
    if not shutil.which("gdbus") or subprocess.run(["gdbus", "call", "--session", "-d", "org.freedesktop.DBus",
                                                     "-o", "/", "-m", "org.freedesktop.DBus.GetId"],
                                                    capture_output=True).returncode:
        pytest.skip("oturum D-Bus'ı yok")
    if subprocess.run(["gdbus", "introspect", "--session", "-d", NAME, "-o", PATH], capture_output=True).returncode == 0:
        pytest.skip("gerçek Jarvis çalışıyor")
    b = Bus(tmp_path)
    try:
        def call(*a):
            return subprocess.run(["gdbus", "call", "--session", "-d", NAME, "-o", PATH, *a],
                                  capture_output=True, text=True, timeout=5).stdout
        b.set_state("listening")
        b.set_mode("window")
        b.set_mode("yok")                            # bilinmeyen görünüm → değişmez
        assert b.mode == "window"
        import time
        for _ in range(20):                          # D-Bus adı birkaç ms içinde görünür
            props = call("-m", "org.freedesktop.DBus.Properties.GetAll", NAME)
            if "'listening'" in props and "'window'" in props:
                break
            time.sleep(0.1)
        assert "'listening'" in props and "'window'" in props
        call("-m", NAME + ".SendText", "saat kaç")
        assert b.commands.get(timeout=2) == ("text", "saat kaç")
        with pytest.raises(AlreadyRunning):
            Bus(tmp_path)
        assert '"window"' in (tmp_path / "arayuz.json").read_text()
    finally:
        b.close()


def test_listener_abort_and_level():
    import threading
    import numpy as np
    from jarvis.listen import Listener, level

    class FakeMic:
        alive = True
        def read(self, timeout=0.5):
            return np.zeros(1280, dtype=np.int16)

    ev = threading.Event()
    ev.set()
    cfg = {"vad_threshold": 0.5, "max_duration": 15, "end_silence": 0.8, "min_speech": 0.3}
    assert Listener(FakeMic(), cfg).capture(5, abort=ev) is None     # arayüz komutu → hemen döner
    assert level(np.zeros(1280, dtype=np.int16)) == 0.0
    assert level((np.ones(1280) * 30000).astype(np.int16)) == 1.0


# ---------------------------------------------------------------- hata defteri
def test_is_complaint():
    from jarvis.commands import is_complaint
    for t in ["Yapamadın", "Jarvis olmadı", "yanlış açtın, Firefox demiştim", "bunu yapamamışsın", "hata defterine yaz",
              "çalışmadı"]:
        assert is_complaint(t), t
    for t in ["YouTube'u aç", "saat kaç", "olmadı mı diye hatırlat bana yarın sabah toplantıdan önce raporu kontrol "
              "etmeyi ve sonra da Ahmet'i aramayı unutma lütfen"]:
        assert not is_complaint(t), t


def test_faillog_appends(tmp_path):
    from jarvis.faillog import FailLog, TurnRecord
    fl = FailLog(str(tmp_path))
    rec = TurnRecord("Spotify'da Tarkan çal", tools=[{"name": "spotify_play", "args": {"query": "Tarkan"},
                                                      "ok": True, "say": "çalınıyor", "cancelled": False}],
                     said=["Tarkan çalınıyor efendim."])
    fl.add("Kullanıcı: yapamadın", rec, note="yanlış şarkı açtın")
    fl.add("Yapamadı", TurnRecord("mail at", said=["Maalesef e-posta gönderemiyorum efendim."]))
    text = (tmp_path / "Hata Defteri.md").read_text()
    assert text.count("- [ ] düzeltildi") == 2 and "# Jarvis Hata Defteri" in text
    assert "`spotify_play(query='Tarkan')` → ✓" in text and "yanlış şarkı açtın" in text


def test_turn_record_detects_failures():
    from jarvis.faillog import TurnRecord
    assert TurnRecord("x", said=["Maalesef bunu yapamıyorum efendim."]).said_cant()
    assert not TurnRecord("x", said=["Tabii efendim."]).said_cant()
    r = TurnRecord("x", tools=[{"name": "a", "args": {}, "ok": False, "say": "", "cancelled": True}])
    assert not r.failed_tools()                  # kullanıcının iptal ettiği hata sayılmaz


def test_config_set_value_keeps_comments(tmp_path):
    import tomllib
    from jarvis.config import set_value
    f = tmp_path / "c.toml"
    f.write_text('[tools]\nonay_modu = "riskli"   # yorum\nsehir = ""\n\n[listen]\nfollowup_timeout = 20.0 # sn\n',
                 encoding="utf-8")
    set_value("tools", "sehir", 'Ankara "merkez"', f)
    set_value("listen", "followup_timeout", 30.0, f)
    set_value("arayuz", "yazili_cevap_sesli", False, f)
    set_value("tools", "yeni", 3, f)
    text = f.read_text(encoding="utf-8")
    assert 'onay_modu = "riskli"   # yorum' in text and "followup_timeout = 30.0 # sn" in text
    d = tomllib.loads(text)
    assert d["tools"]["sehir"] == 'Ankara "merkez"' and d["tools"]["yeni"] == 3
    assert d["arayuz"]["yazili_cevap_sesli"] is False
