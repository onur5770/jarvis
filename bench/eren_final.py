"""Eren'in şu anki en iyi hâli (Aşama 2'de TTS modülünün temeli olacak).

Metin: telaffuz sözlüğü + trnorm + ses birimi düzeltmeleri (textnorm.prepare)
Konuşma: tempo 1.12, tonlama 0.45, ritim 0.60, virgülde 0.12 sn, cümle arası 0.45 sn
Ses: başta 20 ms yumuşak giriş + hafif robot efekti, ses rengi değişikliği yok

Kullanım:  .venv/bin/python bench/eren_final.py ["okunacak metin"]
"""

import sys

import numpy as np
from piper import PiperVoice

from jarvis_voice import OUT, ROOT, finalize
from rhythm import PARAGRAPH, sentences
from speech_style import robot, say
from textnorm import prepare

EREN = dict(tempo=1.12, ns=0.45, nw=0.60, comma=0.12, sentence=0.45)


def render(voice, text):
    sr = voice.config.sample_rate
    parts = [np.zeros(int(sr * 0.25), dtype=np.float32)]
    for s in sentences(text):
        a = say(voice, prepare(s), EREN["tempo"], EREN["ns"], EREN["nw"], EREN["comma"])
        parts += [robot(a, sr), np.zeros(int(sr * EREN["sentence"]), dtype=np.float32)]
    return parts, sr


if __name__ == "__main__":
    voice = PiperVoice.load(str(ROOT / "models" / "piper" / "eren.onnx"))
    parts, sr = render(voice, sys.argv[1] if len(sys.argv) > 1 else PARAGRAPH)
    path = OUT / "eren_guncel.wav"
    finalize(parts, sr, path)
    print("→", path)
