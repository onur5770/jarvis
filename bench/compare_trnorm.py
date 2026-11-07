"""Eren: trnorm'suz ve trnorm'lu telaffuz karşılaştırması.

Her cümle önce sadece telaffuz sözlüğüyle (A), sonra trnorm + sözlükle (B)
okunur. Aralarında kısa bir "bip" var.

Kullanım:  .venv/bin/python bench/compare_trnorm.py
"""

import numpy as np
from piper import PiperVoice
from trnorm import normalize

from jarvis_voice import OUT, ROOT, finalize
from pronounce import pronounce
from speech_style import robot, say

HARD = [
    "Saat 14:30'da toplantınız var efendim.",
    "Pil %78, şarj takılı değil.",
    "Bugün 06.11.2026, hava 12°C.",
    "Ücret 1.250,50 TL, 3. kata gelin.",
    "CPU kullanımı %45, RAM'de 8,6 GB boş.",
    "Claude Code'da 2.500 token kullandınız.",
    "Dr. Ahmet Bey 2. kattaki 15 numaralı odada.",
    "YouTube'da 3 video buldum, ilki 12 dk.",
]


def beep(sr, f=1200, dur=0.06):
    t = np.arange(int(sr * dur)) / sr
    return (np.sin(2 * np.pi * f * t) * 0.25 * np.hanning(len(t))).astype(np.float32)


if __name__ == "__main__":
    voice = PiperVoice.load(str(ROOT / "models" / "piper" / "eren.onnx"))
    sr = voice.config.sample_rate
    gap = lambda s: np.zeros(int(sr * s), dtype=np.float32)
    parts = [gap(0.3)]
    for text in HARD:
        a_text = pronounce(text)
        b_text = pronounce(normalize(text))
        print(f"A: {a_text}\nB: {b_text}\n")
        for t in (a_text, b_text):
            parts += [robot(say(voice, t, 1.12, 0.4, 0.3, 0), sr), gap(0.35)]
            if t is a_text:
                parts += [beep(sr), gap(0.35)]
        parts += [gap(0.9)]
    path = OUT / "karsilastirma_trnorm.wav"
    finalize(parts, sr, path)
    print("→", path)
