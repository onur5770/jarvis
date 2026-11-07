"""Araç testleri — hepsi kuru modda ya da geçici klasörlerde; gerçek sisteme dokunmaz."""

import datetime as dt
import json
import time
from pathlib import Path

import pytest

from jarvis import ROOT
from jarvis.commands import RELOAD, is_yes, system_command
from jarvis.tools import Context, Registry
from jarvis.tools.claude_usage import collect, human
from jarvis.tools.custom import load_custom
from jarvis.tools.memory import Memory
from jarvis.tools.reminders import parse_at, when_text
from jarvis.tools.web import normalize_url


@pytest.fixture
def ctx(tmp_path):
    cfg = {"tools": {"notes_dir": str(tmp_path / "notlar"), "folders": {"jarvis": str(ROOT)}}}
    return Context(cfg=cfg, root=ROOT, data_dir=tmp_path / "data", dry_run=True,
                   memory=Memory(tmp_path / "data" / "hafiza.json"))


@pytest.fixture
def reg(ctx):
    return Registry(ctx)


def test_registry_loads_builtins_and_yaml(reg):
    for name in ["open_url", "web_search", "open_app", "open_folder", "open_project_with_claude", "media_control",
                 "set_volume", "system_info", "set_reminder", "take_note", "remember", "claude_usage", "screen"]:
        assert name in reg.tools
    assert reg.tools["cop_kutusunu_bosalt"].confirm is True       # yaml: onay yazılmadı → onay ister
    assert reg.tools["wifi_ac"].confirm is False
    assert reg.needs_confirm("close_app")


@pytest.mark.parametrize("given, url", [
    ("youtube", "https://www.youtube.com"),
    ("YouTube.com", "https://www.youtube.com"),
    ("github.com/onur", "https://github.com/onur"),
    ("https://ornek.com/a", "https://ornek.com/a"),
    ("eksi sozluk", "https://www.google.com/search?q=eksi+sozluk"),
])
def test_normalize_url(given, url):
    assert normalize_url(given) == url


def test_open_url_and_search_dry(reg):
    assert "YouTube" in reg.run("open_url", {"url": "youtube"}).say
    r = reg.run("web_search", {"query": "lofi müzik", "site": "youtube"})
    assert "youtube.com/results?search_query=lofi+m" in r.data["url"]


def test_folder_resolution(reg):
    r = reg.run("open_folder", {"folder": "İndirilenler"})
    assert r.ok and r.data["path"].endswith("İndirilenler")
    r = reg.run("open_project_with_claude", {"project": "jarvis projesi"})
    assert r.ok and r.data["path"] == str(ROOT)
    assert not reg.run("open_folder", {"folder": "kesinlikleolmayanklasorxyz"}).ok


def test_open_app_finds_installed(reg):
    r = reg.run("open_app", {"app": "Spotify'ı"})
    assert r.ok, r.say


def test_system_info_reads_real_values(reg):
    for kind in ("battery", "memory", "disk", "cpu"):
        r = reg.run("system_info", {"kind": kind})
        assert r.ok and "efendim" in r.say and any(ch.isdigit() for ch in r.say)


def test_volume_dry(reg):
    assert reg.run("set_volume", {"percent": 40}).say == "Ses yüzde 40 oldu efendim."
    assert reg.run("set_volume", {"percent": 140}).data["percent"] == 100


def test_unknown_tool_and_bad_args(reg):
    assert not reg.run("olmayan_arac", {}).ok
    assert not reg.run("open_url", {"yanlis": 1}).ok


def test_parse_at():
    now = dt.datetime(2026, 11, 6, 15, 0)
    assert parse_at("17:30", now) == dt.datetime(2026, 11, 6, 17, 30)
    assert parse_at("09.15", now) == dt.datetime(2026, 11, 7, 9, 15)     # geçti → yarın
    assert parse_at("25:00", now) is None
    assert when_text(now + dt.timedelta(minutes=10), now) == "10 dakika sonra"


def test_reminder_dry(reg):
    r = reg.run("set_reminder", {"text": "çayı demle", "minutes": 10})
    assert r.ok and "10 dakika sonra" in r.say
    assert not reg.run("set_reminder", {"text": "x"}).ok         # zaman yok


def test_reminder_fires(tmp_path):
    fired = []
    c = Context(cfg={}, root=ROOT, data_dir=tmp_path, dry_run=False, announce=fired.append)
    from jarvis.tools.reminders import Reminders
    rem = Reminders(c)
    rem.add(dt.datetime.now() + dt.timedelta(seconds=1), "test")
    time.sleep(2.5)
    assert fired and "test" in fired[0]
    assert json.loads((tmp_path / "hatirlaticilar.json").read_text()) == []


def test_memory(tmp_path):
    m = Memory(tmp_path / "h.json")
    assert m.add("Kullanıcının en sevdiği proje Jarvis")
    assert not m.add("Kullanıcının en sevdiği proje Jarvis.")       # tekrar
    m.add("Kullanıcı kahveyi şekersiz içer")
    assert "Jarvis" in m.prompt_block()
    assert m.remove("kahve") == "Kullanıcı kahveyi şekersiz içer"
    assert Memory(tmp_path / "h.json").facts[0]["fact"].startswith("Kullanıcının")   # diske yazıldı


def test_take_note_appends_only(tmp_path):
    cfg = {"tools": {"notes_dir": str(tmp_path / "n")}}
    reg = Registry(Context(cfg=cfg, root=ROOT, data_dir=tmp_path, dry_run=False, memory=Memory(tmp_path / "m.json")))
    reg.run("take_note", {"text": "market alışverişi"})
    reg.run("take_note", {"text": "faturayı öde"})
    content = next((tmp_path / "n").glob("*.md")).read_text()
    assert "market alışverişi" in content and "faturayı öde" in content and content.count("# Jarvis Notları") == 1
    assert "2 notunuz" in reg.run("read_notes", {}).say


def test_claude_usage_dedupes(tmp_path):
    proj = tmp_path / "p"
    proj.mkdir()
    now = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    line = lambda mid: json.dumps({"type": "assistant", "timestamp": now, "sessionId": "s1",
                                   "message": {"id": mid, "usage": {"input_tokens": 10, "output_tokens": 100,
                                                                    "cache_read_input_tokens": 1000,
                                                                    "cache_creation_input_tokens": 0}}})
    (proj / "a.jsonl").write_text("\n".join([line("m1"), line("m1"), line("m2"), '{"type":"user"}']))
    t = collect(tmp_path, dt.datetime.now() - dt.timedelta(hours=1))
    assert t["messages"] == 2 and t["output"] == 200 and t["total"] == 2220 and t["sessions"] == 1
    assert human(1_234_567) == "1,2 milyon" and human(45_300) == "45 bin" and human(2_000_000) == "2 milyon"


def test_custom_yaml_quoting(tmp_path):
    y = tmp_path / "k.yaml"
    y.write_text('- ad: yankila\n  açıklama: test\n  komut: echo {metin}\n  parametreler: [metin]\n  onay: false\n'
                 '  söyle: "{metin} yazıldı"\n- ad: eksik\n  komut: x\n', encoding="utf-8")
    tools = load_custom(y)
    assert [t.name for t in tools] == ["yankila"]                # eksik alanlı girdi atlandı
    c = Context(cfg={}, root=ROOT, data_dir=tmp_path, dry_run=False)
    r = tools[0].fn(c, metin="a; rm -rf /tmp/x")                  # kabuk yok → tek argüman, zararsız
    assert r.ok and r.say == "a; rm -rf /tmp/x yazıldı"


@pytest.mark.parametrize("text, yes", [
    ("Evet.", True), ("Evet, onaylıyorum", True), ("Tamam yap", True),
    ("Hayır", False), ("İptal et", False), ("", False), ("Ne dedin?", False), ("Evet, yok hayır dur", False),
])
def test_is_yes(text, yes):
    assert is_yes(text) is yes


def test_reload_command():
    assert system_command("Jarvis, araçları yenile") == RELOAD


@pytest.mark.parametrize("text, expected", [
    ("Unutma, annemin doğum günü 12 Mart", "remember"),
    ("Bunu unutmayın lütfen", "remember"),
    ("Kahve bilgisini unut", "forget"),
])
def test_guard_unutma(text, expected):
    from jarvis.assistant import Assistant
    from jarvis.llm import ToolCall
    assert Assistant._guard(ToolCall("forget", {"fact": "x"}), text).name == expected


def test_forget_needs_confirmation(reg):
    assert reg.needs_confirm("forget")


def test_guard_uses_user_text():
    from jarvis.assistant import Assistant
    from jarvis.llm import ToolCall
    c = Assistant._guard(ToolCall("forget", {"fact": "yanlış bilgi"}), "Unutma, annemin doğum günü 12 Mart")
    assert c.name == "remember" and c.args["fact"] == "Kullanıcı şunu söyledi: annemin doğum günü 12 Mart"


@pytest.mark.parametrize("text, fact", [
    ("Şunu hatırla, en sevdiğim proje Jarvis", "Kullanıcı şunu söyledi: en sevdiğim proje Jarvis"),
    ("Jarvis, aklında tut: kahvemi şekersiz içerim.", "Kullanıcı şunu söyledi: kahvemi şekersiz içerim"),
])
def test_guard_remember_uses_user_words(text, fact):
    from jarvis.assistant import Assistant
    from jarvis.llm import ToolCall
    c = Assistant._guard(ToolCall("remember", {"fact": "Kullanıcının en sevdiği projesi bilinmiyor"}), text)
    assert c.name == "remember" and c.args["fact"] == fact


def test_guard_leaves_other_remember_alone():
    from jarvis.assistant import Assistant
    from jarvis.llm import ToolCall
    c = Assistant._guard(ToolCall("remember", {"fact": "Kullanıcının annesinin doğum günü 12 Mart"}),
                         "Annemin doğum gününün 12 Mart olduğunu hatırla")
    assert c.args["fact"] == "Kullanıcının annesinin doğum günü 12 Mart"


def test_confirm_mode_all_vs_risky(reg, ctx):
    # varsayılan "hepsi": okuma dışındaki her işlem onaylı
    assert reg.needs_confirm("open_url") and reg.needs_confirm("set_volume") and reg.needs_confirm("take_note")
    assert not reg.needs_confirm("system_info") and not reg.needs_confirm("claude_usage")
    ctx.cfg["tools"]["onay_modu"] = "riskli"
    assert not reg.needs_confirm("open_url") and reg.needs_confirm("close_app") and reg.needs_confirm("forget")


@pytest.mark.parametrize("name, args, expected", [
    ("open_url", {"url": "youtube"}, "YouTube sitesini açayım mı efendim?"),
    ("web_search", {"query": "lofi müzik", "site": "youtube"}, "YouTube'da lofi müzik araması yapayım mı efendim?"),
    ("open_project_with_claude", {"project": "jarvis projesi"}, "jarvis klasöründe Claude Code'u başlatayım mı efendim?"),
    ("open_folder", {"folder": "İndirilenler"}, "İndirilenler klasörünü açayım mı efendim?"),
    ("set_volume", {"percent": 40}, "Sesi yüzde 40 yapayım mı efendim?"),
    ("media_control", {"action": "pause"}, "Müziği durdurayım mı efendim?"),
    ("set_reminder", {"text": "çayı demle", "minutes": 10}, "10 dakika sonra çayı demle için hatırlatma kurayım mı efendim?"),
    ("remember", {"fact": "Kullanıcı şunu söyledi: kahvemi şekersiz içerim"}, "Şunu aklımda tutayım mı efendim: kahvemi şekersiz içerim"),
    ("open_folder", {"folder": "kesinlikleolmayanklasorxyz"}, None),     # bulunamayacak → sorma
])
def test_confirm_questions_show_understanding(reg, name, args, expected):
    assert reg.confirm_question(name, args) == expected


# ---------------------------------------------------------------- hava durumu (internet yok, sahte veri)
def test_weather_locative_and_degrees():
    from jarvis.tools.weather import degrees, locative
    assert [locative(x) for x in ["Ankara", "Eskişehir", "Bitlis", "Muş", "İzmir", "Sinop"]] == \
        ["Ankara'da", "Eskişehir'de", "Bitlis'te", "Muş'ta", "İzmir'de", "Sinop'ta"]
    assert degrees(-2.6) == "eksi 3" and degrees(4.4) == "4"


def test_weather_describe():
    from jarvis.tools.weather import describe
    data = {"current": {"temperature_2m": 5.2, "apparent_temperature": 1.4, "weather_code": 2},
            "daily": {"temperature_2m_max": [8.1, 11, 9], "temperature_2m_min": [-1.6, 5, 3],
                      "weather_code": [2, 61, 0], "precipitation_probability_max": [10, 70, 0]}}
    today = describe("Ankara", data, "today")
    assert today.startswith("Ankara'da şu an 5 derece, hissedilen 1, hava parçalı bulutlu efendim.")
    assert "en düşük eksi 2" in today and "yağış" not in today          # %10 → söylenmez
    assert describe("Ankara", data, "tomorrow") == \
        "Yarın Ankara'da hava hafif yağmurlu, en yüksek 11, en düşük 5 derece, yağış ihtimali yüzde 70 efendim."


def test_weather_needs_city_and_is_readonly(reg):
    reg.ctx.cfg["tools"]["sehir"] = ""
    assert reg.tools["weather"].readonly and not reg.needs_confirm("weather")
    assert reg.run("weather", {}).say == "Hangi şehir için bakayım efendim?"


def test_riskli_mode_only_risky_tools_ask(reg):
    reg.ctx.cfg["tools"]["onay_modu"] = "riskli"
    assert not reg.needs_confirm("open_url") and not reg.needs_confirm("set_volume")
    assert reg.needs_confirm("close_app") and reg.needs_confirm("forget") and reg.needs_confirm("cancel_reminders")
    assert reg.needs_confirm("cop_kutusunu_bosalt") and not reg.needs_confirm("gece_isigi_ac")


# ---------------------------------------------------------------- Spotify
def test_spotify_best_playlist():
    from jarvis.tools.spotify import best_playlist
    pl = [{"name": "Spor 💪"}, {"name": "Ders Çalışma"}, {"name": "İngilizce Pop"}]
    assert best_playlist("ders çalışma", pl)["name"] == "Ders Çalışma"
    assert best_playlist("spor", pl)["name"] == "Spor 💪"
    assert best_playlist("ingilizce pop", pl)["name"] == "İngilizce Pop"
    assert best_playlist("rock", pl) is None


def test_spotify_without_api_opens_search(reg, monkeypatch):
    import jarvis.tools.spotify as sp
    opened = []
    monkeypatch.setattr(sp, "open_uri", lambda ctx, uri: opened.append(uri))
    reg.ctx.cfg.setdefault("spotify", {})["client_id"] = ""
    res = reg.run("spotify_play", {"query": "Tarkan Kuzu Kuzu", "kind": "track"})
    assert opened == ["spotify:search:Tarkan%20Kuzu%20Kuzu"] and "arama açtım" in res.say
    reg.run("spotify_play", {"query": "beğenilenler", "kind": "playlist"})     # model liste sansa da
    assert opened[-1] == "spotify:collection:tracks"


def test_spotify_pkce():
    import base64
    import hashlib
    from jarvis.tools.spotify import auth_url, pkce_pair
    v, c = pkce_pair()
    assert 43 <= len(v) <= 128
    assert c == base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    assert "code_challenge_method=S256" in auth_url("abc", c, "st") and "127.0.0.1%3A8888" in auth_url("abc", c, "st")


def test_spotify_playlist_numbers_exact():
    from jarvis.tools.spotify import best_playlist, clean_name
    pl = [{"name": "2023 Şişede Saklı Listem"}, {"name": "23"}, {"name": "4 Mayıs"}, {"name": "Yeni dönem"}]
    assert clean_name("23 liste") == "23" and clean_name("spor playlistimi") == "spor"
    assert best_playlist("23 liste", pl)["name"] == "23"
    assert best_playlist("23", [{"name": "2023 Şişede Saklı Listem"}]) is None    # 23 ≠ 2023
    assert best_playlist("mayıs", pl)["name"] == "4 Mayıs"
    assert best_playlist("yeni donem", pl)["name"] == "Yeni dönem"


def test_correction_detection():
    from jarvis.commands import is_complaint, is_correction
    assert is_correction("hayır adı sadece 23 olan listeyi") and is_correction("2023 değil olum")
    assert not is_correction("23 listesini aç")
    assert is_complaint("şarkı başlamadı") and is_complaint("hani")


def test_guard_volume_words():
    from jarvis.assistant import Assistant
    from jarvis.llm import ToolCall
    c = Assistant._guard(ToolCall("player_volume", {"change": "up"}), "sesini aç spotifyın orta düzeyde")
    assert c.args == {"percent": 50}
    c = Assistant._guard(ToolCall("set_volume", {"percent": 20}), "sesi orta düzeye getir yüzde 20")
    assert c.args == {"percent": 20}                # yüzde söylendiyse dokunulmaz


# ---------------------------------------------------------------- WhatsApp / rehber
def test_phone_and_contacts(reg):
    from jarvis.tools.messaging import _dative, find_contact, normalize_phone
    assert normalize_phone("0532 123 45 67") == normalize_phone("+90 532 123 4567") == "905321234567"
    assert normalize_phone("5321234567") == "905321234567" and normalize_phone("123") is None
    c = {"Ahmet": "+905321234567", "Ayşe Yılmaz": "+905551112233"}
    assert find_contact("Ahmet'e", c)[0] == "Ahmet" and find_contact("ayşe", c)[0] == "Ayşe Yılmaz"
    assert find_contact("Mehmet", c) is None
    assert [_dative(x) for x in ["Ahmet", "Ayşe", "Onur", "Ali"]] == ["Ahmet'e", "Ayşe'ye", "Onur'a", "Ali'ye"]


def test_whatsapp_flow(reg, tmp_path):
    reg.ctx.dry_run = False
    reg.ctx.data_dir = tmp_path
    ran = []
    reg.ctx.run = lambda cmd, **k: ran.append(cmd)
    assert "bilmiyorum" in reg.run("whatsapp_message", {"person": "Ahmet", "message": "selam"}).say
    assert "eklendi" in reg.run("save_contact", {"name": "Ahmet'in", "phone": "0532 123 45 67"}).say
    res = reg.run("whatsapp_message", {"person": "ahmet", "message": "yarın geliyorum"})
    assert res.ok and "Enter" in res.say
    assert ran[-1] == ["xdg-open", "https://web.whatsapp.com/send?phone=905321234567&text=yar%C4%B1n%20geliyorum"]


def test_dedupe_whatsapp_with_search():
    from jarvis.assistant import Assistant
    from jarvis.llm import ToolCall
    calls = [ToolCall("web_search", {"query": "x"}), ToolCall("whatsapp_message", {"person": "A", "message": "x"})]
    assert [c.name for c in Assistant._dedupe_calls(calls)] == ["whatsapp_message"]
    assert len(Assistant._dedupe_calls([ToolCall("web_search", {"query": "x"})])) == 1
