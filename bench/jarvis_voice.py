"""Aşama 1 — Eren sesini "Jarvis'leştirme" denemeleri.

Yavaş tempo + daha kalın ton + hafif oda yankısı + dijital tını.
Her varyantı bench/out/jarvis_<ad>.wav olarak kaydeder.

Kullanım:  .venv/bin/python bench/jarvis_voice.py
"""

import wave
from pathlib import Path

import numpy as np
from piper import PiperVoice, SynthesisConfig
from scipy.signal import butter, resample_poly, sosfilt
from fractions import Fraction

from pronounce import pronounce

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "bench" / "out"
TEMPO = 1.12  # kullanıcının beğendiği yavaşlık

SENTENCES = [
    "Buyurun efendim, sizi dinliyorum.",
    "YouTube'u açıyorum.",
    "Jarvis projesinde Claude Code başlatıldı.",
    "Pil yüzde yetmiş sekiz, şarj takılı değil.",
    "Çöp kutusunu boşaltacağım efendim, onaylıyor musunuz?",
]


def synth(voice, text, semitones):
    """Ton kalınlaştırma: sesi biraz hızlı üretip yavaşlatarak örnekleme (perdeyi düşürür)."""
    r = 2 ** (semitones / 12)  # <1 → kalın
    cfg = SynthesisConfig(length_scale=TEMPO * r)
    a = np.concatenate([c.audio_int16_array for c in voice.synthesize(pronounce(text), syn_config=cfg)])
    a = a.astype(np.float32) / 32768
    if semitones:
        f = Fraction(1 / r).limit_denominator(100)
        a = resample_poly(a, f.numerator, f.denominator).astype(np.float32)
    return a


def reverb(a, sr, size=0.22, mix=0.12, seed=0):
    """Kısa, sentetik oda yankısı (üstel sönen gürültü ile konvolüsyon)."""
    n = int(sr * size)
    rng = np.random.default_rng(seed)
    ir = rng.standard_normal(n) * np.exp(-np.linspace(0, 7, n))
    ir = sosfilt(butter(2, 4000, "low", fs=sr, output="sos"), ir)
    ir /= np.abs(ir).sum() / 4
    wet = np.convolve(a, ir)[: len(a)]
    return (1 - mix) * a + mix * wet


def digital(a, sr, mix=0.18):
    """Hafif 'yapay zekâ' tınısı: kısa gecikmeli kopyalar (tarak filtresi) + parlaklık."""
    out = a.copy()
    for ms, g in ((6, mix), (11, mix * 0.6)):
        d = int(sr * ms / 1000)
        out[d:] += g * a[:-d]
    hp = sosfilt(butter(2, 110, "high", fs=sr, output="sos"), out)
    presence = sosfilt(butter(2, [2500, 5000], "band", fs=sr, output="sos"), hp)
    return hp + 0.25 * presence


def finalize(parts, sr, path):
    a = np.concatenate(parts)
    a = a / max(np.abs(a).max(), 1e-6) * 0.85
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


VARIANTS = {
    # ad: (yarım ton, yankı, dijital)
    "1_kalin": (-1.5, False, False),
    "2_kalin_oda": (-1.5, True, False),
    "3_kalin_dijital": (-1.5, True, True),
    "4_cok_kalin_dijital": (-3.0, True, True),
}

if __name__ == "__main__":
    voice = PiperVoice.load(str(ROOT / "models" / "piper" / "eren.onnx"))
    sr = voice.config.sample_rate
    fade = int(sr * 0.02)
    for name, (st, rv, dg) in VARIANTS.items():
        parts = []
        for s in SENTENCES:
            a = synth(voice, s, st)
            a[:fade] *= np.linspace(0, 1, fade)
            if dg:
                a = digital(a, sr)
            if rv:
                a = np.concatenate([a, np.zeros(int(sr * 0.2), dtype=np.float32)])
                a = reverb(a, sr)
            parts += [np.zeros(int(sr * 0.25)), a, np.zeros(int(sr * 0.15))]
        path = OUT / f"jarvis_{name}.wav"
        finalize(parts, sr, path)
        print("→", path)
