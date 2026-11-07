"""Aşama 1 — Eren sesini robotikleştirme denemeleri (hafiften güçlüye).

Kullanıcının beğendiği yavaş tempo (1.12), doğal ton (kalınlaştırma yok).
Efektler: halka modülasyonu (ring mod, klasik robot tınısı) + metalik
tarak filtresi (geri beslemeli kısa gecikme) + isteğe bağlı oda yankısı.

Kullanım:  .venv/bin/python bench/robot_voice.py
"""

import numpy as np
from scipy.signal import lfilter

from jarvis_voice import OUT, ROOT, SENTENCES, finalize, reverb, synth
from piper import PiperVoice


def ring_mod(a, sr, freq, depth):
    """Sesi düşük frekanslı bir sinüsle çarpar → titreşimli, robotik tını."""
    t = np.arange(len(a)) / sr
    return a * (1 - depth + depth * np.sin(2 * np.pi * freq * t))


def metallic(a, sr, ms, feedback, mix):
    """Geri beslemeli tarak filtresi → metalik rezonans."""
    d = max(1, int(sr * ms / 1000))
    den = np.zeros(d + 1)
    den[0], den[d] = 1.0, -feedback
    wet = lfilter([1.0], den, a)
    wet /= max(np.abs(wet).max(), 1e-6) / max(np.abs(a).max(), 1e-6)
    return (1 - mix) * a + mix * wet


VARIANTS = {
    # ad: (ring frekans, ring derinlik, metal ms, metal geri besleme, metal karışım, yankı)
    "robot_1_hafif": (30, 0.15, 4.0, 0.35, 0.35, False),
    "robot_2_orta": (40, 0.30, 5.0, 0.55, 0.45, True),
    "robot_3_metalik": (50, 0.40, 3.0, 0.70, 0.60, True),
    "robot_4_guclu": (60, 0.65, 5.0, 0.75, 0.65, True),
}

if __name__ == "__main__":
    voice = PiperVoice.load(str(ROOT / "models" / "piper" / "eren.onnx"))
    sr = voice.config.sample_rate
    fade = int(sr * 0.02)
    for name, (rf, rd, mms, mfb, mmix, rv) in VARIANTS.items():
        parts = []
        for s in SENTENCES:
            a = synth(voice, s, 0)
            a[:fade] *= np.linspace(0, 1, fade)
            a = metallic(a, sr, mms, mfb, mmix)
            a = ring_mod(a, sr, rf, rd)
            if rv:
                a = reverb(np.concatenate([a, np.zeros(int(sr * 0.2), dtype=np.float32)]), sr, mix=0.10)
            parts += [np.zeros(int(sr * 0.25)), a, np.zeros(int(sr * 0.15))]
        path = OUT / f"{name}.wav"
        finalize(parts, sr, path)
        print("→", path)
