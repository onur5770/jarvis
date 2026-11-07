"""Aşama 1 — Konuşma tarzı denemeleri (hafif robot efekti sabit).

Piper ayarları:
  length_scale  → tempo (büyük = yavaş)
  noise_scale   → tonlama değişkenliği (büyük = daha canlı, küçük = düz)
  noise_w_scale → ritim / hece süresi değişkenliği (büyük = daha doğal akış)
Ayrıca virgüllerde ve cümle aralarında duraklama süresi.

Kullanım:  .venv/bin/python bench/speech_style.py
"""

import re

import numpy as np
from piper import PiperVoice, SynthesisConfig

from jarvis_voice import OUT, ROOT, SENTENCES, finalize
from pronounce import pronounce
from robot_voice import metallic, ring_mod

ROBOT_HAFIF = dict(rf=30, rd=0.15, mms=4.0, mfb=0.35, mmix=0.35)

STYLES = {
    # ad: (tempo, tonlama, ritim, virgül duraklaması sn, cümle arası sn)
    "stil_0_mevcut": (1.12, 0.40, 0.30, 0.00, 0.40),   # beğenilen robot_1_hafif ile aynı
    "stil_1_akici": (1.12, 0.55, 0.60, 0.00, 0.40),
    "stil_2_canli": (1.10, 0.70, 0.80, 0.00, 0.40),
    "stil_3_duraklamali": (1.12, 0.55, 0.60, 0.15, 0.55),
    "stil_4_agir_sakin": (1.25, 0.45, 0.50, 0.18, 0.60),
}


def robot(a, sr):
    p = ROBOT_HAFIF
    return ring_mod(metallic(a, sr, p["mms"], p["mfb"], p["mmix"]), sr, p["rf"], p["rd"])


def say(voice, text, tempo, ns, nw, comma_pause):
    sr = voice.config.sample_rate
    cfg = SynthesisConfig(length_scale=tempo, noise_scale=ns, noise_w_scale=nw)
    # Virgüllerde ek duraklama için cümleyi parçalara böl
    chunks = re.split(r"(?<=,)\s+", pronounce(text)) if comma_pause else [pronounce(text)]
    out = []
    for i, ch in enumerate(chunks):
        a = np.concatenate([c.audio_int16_array for c in voice.synthesize(ch, syn_config=cfg)]).astype(np.float32) / 32768
        fade = int(sr * 0.02)
        a[:fade] *= np.linspace(0, 1, fade)
        out.append(a)
        if i < len(chunks) - 1:
            out.append(np.zeros(int(sr * comma_pause), dtype=np.float32))
    return np.concatenate(out)


if __name__ == "__main__":
    voice = PiperVoice.load(str(ROOT / "models" / "piper" / "eren.onnx"))
    sr = voice.config.sample_rate
    for name, (tempo, ns, nw, cp, sp) in STYLES.items():
        parts = [np.zeros(int(sr * 0.25))]
        for s in SENTENCES:
            parts += [robot(say(voice, s, tempo, ns, nw, cp), sr), np.zeros(int(sr * sp))]
        path = OUT / f"{name}.wav"
        finalize(parts, sr, path)
        print("→", path)
