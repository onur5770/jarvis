"""Konuşmayı yakalar: sen konuşmaya başlayınca kaydeder, susunca durur (Silero VAD)."""

import collections
import logging
import time

import numpy as np
from openwakeword.vad import VAD

from .audio import Mic

log = logging.getLogger(__name__)

FRAME = 480          # 30 ms @ 16 kHz
FRAME_S = FRAME / 16000


def level(frame: np.ndarray) -> float:
    """Ses seviyesi 0..1 (−60 dBFS → 0, −10 dBFS → 1)."""
    rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2))) / 32768 + 1e-9
    return min(1.0, max(0.0, (20 * np.log10(rms) + 60) / 50))


class Listener:
    def __init__(self, mic: Mic, cfg: dict):
        self.mic = mic
        self.cfg = cfg

    def capture(self, start_timeout: float, abort=None, on_level=None, on_start=None) -> np.ndarray | None:
        """Bir konuşmayı kaydeder. Konuşma olmazsa ya da çok kısaysa None döner.

        abort   : threading.Event — kurulursa (ör. arayüzden komut geldi) hemen None döner
        on_level: her 80 ms'de mikrofon seviyesi (0..1) ile çağrılır (arayüzdeki küre için)
        on_start: konuşma başladığı an bir kez çağrılır
        """
        c = self.cfg
        vad = VAD()  # her kayıtta temiz durum
        pre = collections.deque(maxlen=int(0.3 / FRAME_S))  # ilk hece kesilmesin
        buf: list[np.ndarray] = []
        rest = np.zeros(0, dtype=np.int16)
        started, waited, speech, silence, total = False, 0.0, 0.0, 0.0, 0.0
        deadline = time.monotonic() + start_timeout + c["max_duration"] + 2

        while time.monotonic() < deadline:
            if abort is not None and abort.is_set():
                return None
            frame = self.mic.read(timeout=0.5)
            if frame is None:
                if not self.mic.alive:
                    return None
                continue
            if on_level:
                on_level(level(frame))
            x = np.concatenate([rest, frame])
            n = len(x) // FRAME * FRAME
            rest = x[n:]
            for i in range(0, n, FRAME):
                chunk = x[i:i + FRAME]
                is_speech = vad.predict(chunk, frame_size=FRAME) > c["vad_threshold"]
                if not started:
                    pre.append(chunk)
                    if is_speech:
                        started, buf = True, list(pre)
                        speech = FRAME_S
                        if on_start:
                            on_start()
                    else:
                        waited += FRAME_S
                        if waited >= start_timeout:
                            return None
                    continue
                buf.append(chunk)
                total += FRAME_S
                if is_speech:
                    speech += FRAME_S
                    silence = 0.0
                else:
                    silence += FRAME_S
                if silence >= c["end_silence"] or total >= c["max_duration"]:
                    if speech < c["min_speech"]:
                        log.info("çok kısa ses (%.2f sn), yok sayıldı", speech)
                        return None
                    return np.concatenate(buf)
        return np.concatenate(buf) if started and speech >= c["min_speech"] else None
