"""Söz kesme yardımcılarının ve anında susturmanın testleri."""

import threading
import time

import numpy as np
import pytest

from jarvis.audio import Player
from jarvis.bargein import find_keyword, is_echo, remainder_after_keyword


@pytest.mark.parametrize("text, found", [
    ("Jarvis.", True),
    ("Jarvis, dur.", True),
    ("Carvis bekle", True),          # Whisper'ın yanlış yazımı
    ("Jarvis'e bir şey sorayım", True),
    ("Dur bir saniye", False),
    ("Hava çok güzel", False),
])
def test_find_keyword(text, found):
    assert (find_keyword(text) is not None) is found


@pytest.mark.parametrize("text, rest", [
    ("Jarvis, dur, saat kaç?", "saat kaç"),
    ("Jarvis bekle bir saniye, YouTube'u aç", "youtube'u aç"),
    ("Jarvis dur", ""),
    ("Jarvis.", ""),
    ("Tamam Jarvis, bugün günlerden ne?", "bugün günlerden ne"),
])
def test_remainder(text, rest):
    assert remainder_after_keyword(text) == rest


def test_is_echo():
    spoken = ["Gayet iyiyim efendim, teşekkür ederim.", "Size nasıl yardımcı olabilirim?"]
    assert is_echo("Size nasıl yardımcı olabilirim", spoken)
    assert is_echo("nasıl yardımcı olabilirim", spoken)       # kesit
    assert not is_echo("Jarvis dur", spoken)
    assert not is_echo("Jarvis saat kaç", spoken)


def test_player_stop_is_instant():
    p = Player(22050, silent=True)
    p.play(np.zeros(22050 * 5, dtype=np.float32))   # 5 sn ses
    p.play(np.zeros(22050 * 5, dtype=np.float32))
    interrupt = threading.Event()
    threading.Timer(0.3, interrupt.set).start()
    t = time.monotonic()
    assert p.wait(0.1, interrupt=interrupt) is False
    p.stop()
    assert time.monotonic() - t < 1.0
    assert p.wait(0.0) is True                         # kuyrukta bir şey kalmadı
    p.close()
