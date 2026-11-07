"""Konuşma → metin (faster-whisper, GPU)."""

import logging
import re

import numpy as np

from . import cuda_libs  # noqa: F401  (faster_whisper'dan önce yüklenmeli)
from faster_whisper import WhisperModel  # noqa: E402

log = logging.getLogger(__name__)

# Whisper'ın sessizlikte/gürültüde uydurduğu bilinen ifadeler (altyazılı videolardan öğrenmiş)
HALLUCINATIONS = [
    "altyazı", "abone ol", "izlediğiniz için", "bir sonraki videoda", "videoyu beğen",
    "amara.org", "www.", "http", "m.k.",
]


def is_hallucination(text: str) -> bool:
    t = text.replace("İ", "i").replace("I", "ı").lower()  # Türkçe İ/I önce, sonra lower()
    return any(h in t for h in HALLUCINATIONS)


class STT:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        kw = dict(device=cfg["device"], compute_type=cfg["compute_type"])
        try:
            # Önce bilgisayardaki kopya: internete hiç çıkmasın (yavaş/engelli ağda açılış takılıyordu)
            self.model = WhisperModel(cfg["model"], local_files_only=True, **kw)
        except Exception:
            log.info("Whisper modeli bilgisayarda yok, indiriliyor...")
            self.model = WhisperModel(cfg["model"], **kw)
        self.transcribe(np.zeros(16000, dtype=np.int16))  # ısınma

    def transcribe(self, audio16: np.ndarray) -> str:
        audio = audio16.astype(np.float32) / 32768
        segments, _ = self.model.transcribe(
            audio, language="tr", beam_size=self.cfg["beam_size"], vad_filter=False,
            condition_on_previous_text=False, hotwords=self.cfg["hotwords"])
        parts = [s.text.strip() for s in segments if s.no_speech_prob < 0.6]
        text = re.sub(r"\s+", " ", " ".join(parts)).strip()
        if text and is_hallucination(text):
            log.info("uydurma metin atlandı: %r", text)
            return ""
        return text
