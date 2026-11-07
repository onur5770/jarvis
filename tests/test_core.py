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
