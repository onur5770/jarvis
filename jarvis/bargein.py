"""Söz kesme: Jarvis konuşurken "Jarvis" denirse susar.

Yankı engellemeli mikrofon (PipeWire WebRTC AEC) Jarvis konuşurken dinlenir.
Konuşma algılanınca ara ara Whisper ile yazıya çevrilir; içinde "Jarvis"
geçiyorsa `triggered` olayı kurulur (ana döngü sesi hemen keser). Kullanıcı
cümlesini bitirince `done` kurulur ve "Jarvis"ten sonra söylenen kısım
`remainder` olarak verilir ("Jarvis, dur, saat kaç?" → "saat kaç?").
"""

import difflib
import logging
import re
import threading

import numpy as np
from openwakeword.vad import VAD

from .audio import Mic

log = logging.getLogger(__name__)

FRAME = 480
FRAME_S = FRAME / 16000

_KEYWORDS = {"jarvis", "carvis", "cervis", "çarvis", "jarvıs", "jervis", "yarvis", "harvis", "carviz", "jarviz"}
_FILLER = {"dur", "sus", "bekle", "bir", "saniye", "dakika", "hey", "tamam", "pardon", "efendim"}


def _norm(text: str) -> str:
    t = text.replace("İ", "i").replace("I", "ı").lower()
    t = re.sub(r"[^\wçğıöşü' ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def find_keyword(text: str) -> int | None:
    """Metinde 'Jarvis' (veya Whisper'ın yanlış yazımları) varsa kelime indeksini döndürür."""
    for i, w in enumerate(_norm(text).split()):
        w = w.split("'")[0]
        if w in _KEYWORDS or difflib.SequenceMatcher(None, w, "jarvis").ratio() >= 0.75:
            return i
    return None


def remainder_after_keyword(text: str) -> str:
    """'Jarvis, dur, saat kaç?' → 'saat kaç'. Sadece dolgu kelimeleri kaldıysa boş döner."""
    idx = find_keyword(text)
    if idx is None:
        return ""
    words = _norm(text).split()[idx + 1:]
    while words and words[0] in _FILLER:
        words.pop(0)
    return " ".join(words) if len(words) >= 2 else ""


def is_echo(heard: str, spoken: list[str]) -> bool:
    """Duyulan metin Jarvis'in az önce söylediğine çok benziyorsa (yankı artığı) True."""
    h = _norm(heard)
    if not h:
        return False
    for s in spoken[-3:]:
        sn = _norm(s)
        if difflib.SequenceMatcher(None, h, sn).ratio() >= 0.6:
            return True
        # Kısa duyulan parça Jarvis'in cümlesinin içinden bir kesitse
        if len(h) >= 8 and h in sn:
            return True
    return False


class BargeIn(threading.Thread):
    def __init__(self, mic: Mic, stt, cfg: dict):
        super().__init__(name="bargein", daemon=True)
        self.mic, self.stt, self.cfg = mic, stt, cfg
        self.spoken: list[str] = []      # Jarvis'in bu cevapta söyledikleri (yankı kontrolü için)
        self.triggered = threading.Event()  # → sesi hemen kes
        self.done = threading.Event()       # → kullanıcı cümlesini bitirdi
        self.remainder = ""
        self.heard = ""
        self._halt = threading.Event()

    def halt(self):
        self._halt.set()

    def _check(self, buf) -> str | None:
        text = self.stt.transcribe(np.concatenate(buf))
        if not text:
            return None
        if find_keyword(text) is None:
            log.debug("söz kesme: anahtar kelime yok: %r", text)
            return None
        if is_echo(text, self.spoken):
            log.debug("söz kesme: yankı sanıldı: %r", text)
            return None
        return text

    def run(self):
        c = self.cfg
        vad = VAD()
        rest = np.zeros(0, dtype=np.int16)
        buf: list[np.ndarray] = []
        speech = silence = since_check = 0.0
        end_silence = c["end_silence"]  # tetiklendikten sonra kullanıcının cümlesini bitirmesini bekle
        while not self._halt.is_set():
            frame = self.mic.read(timeout=0.2)
            if frame is None:
                continue
            x = np.concatenate([rest, frame])
            n = len(x) // FRAME * FRAME
            rest = x[n:]
            for i in range(0, n, FRAME):
                chunk = x[i:i + FRAME]
                is_speech = vad.predict(chunk, frame_size=FRAME) > c["vad_threshold"]
                if not buf and not is_speech:
                    continue
                buf.append(chunk)
                if is_speech:
                    speech += FRAME_S
                    since_check += FRAME_S
                    silence = 0.0
                else:
                    silence += FRAME_S

                if not self.triggered.is_set():
                    seg_end = silence >= 0.35
                    if (since_check >= c["check_every"] or seg_end) and speech >= c["min_speech"]:
                        since_check = 0.0
                        text = self._check(buf)
                        if text:
                            log.info("✋ söz kesildi: %r", text)
                            self.heard = text
                            self.triggered.set()
                    if seg_end and not self.triggered.is_set():   # anahtar kelime yoktu → sıfırla
                        buf, speech, silence, since_check = [], 0.0, 0.0, 0.0
                        vad = VAD()
                elif silence >= end_silence or len(buf) * FRAME_S >= c["max_command"]:
                    text = self.stt.transcribe(np.concatenate(buf)) or self.heard
                    self.heard = text
                    self.remainder = remainder_after_keyword(text)
                    log.info("söz kesme sonrası: %r → komut: %r", text, self.remainder)
                    self.done.set()
                    return
