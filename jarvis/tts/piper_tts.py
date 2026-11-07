"""Piper (Eren) ses motoru — Aşama 1'de kulakla ayarlanan hâli."""

import re

import numpy as np
from piper import PiperVoice, SynthesisConfig

from .. import ROOT
from .effects import fade_in, robot_light
from .textnorm import prepare


class PiperTTS:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.voice = PiperVoice.load(str(ROOT / cfg["voice"]))
        self.sample_rate = self.voice.config.sample_rate
        self._syn = SynthesisConfig(length_scale=cfg["tempo"], noise_scale=cfg["noise_scale"],
                                    noise_w_scale=cfg["noise_w"])

    def _raw(self, text: str) -> np.ndarray:
        chunks = [c.audio_int16_array for c in self.voice.synthesize(text, syn_config=self._syn)]
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks).astype(np.float32) / 32768

    def synth(self, sentence: str) -> np.ndarray:
        """Tek cümleyi seslendirir (metin hazırlama + virgül duraklamaları + efekt)."""
        text = prepare(sentence)
        if not text:
            return np.zeros(0, dtype=np.float32)
        sr = self.sample_rate
        pause = np.zeros(int(sr * self.cfg["comma_pause"]), dtype=np.float32)
        parts = []
        pieces = re.split(r"(?<=,)\s+", text) if self.cfg["comma_pause"] > 0 else [text]
        for i, piece in enumerate(pieces):
            parts.append(fade_in(self._raw(piece), sr))
            if i < len(pieces) - 1:
                parts.append(pause)
        a = np.concatenate(parts)
        if self.cfg.get("robot", True):
            a = robot_light(a, sr)
        tail = np.zeros(int(sr * self.cfg["sentence_pause"]), dtype=np.float32)
        return np.concatenate([a, tail])
