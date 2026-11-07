"""Eren: ritim ve duraklama denemeleri (metin hattı: sözlük + trnorm; hafif robot efekti).

Ayarlar:
  ritim (noise_w)   → hece sürelerindeki doğal değişkenlik
  virgül duraklaması → virgülde ek nefes payı (sn)
  cümle arası        → cümleler arasındaki boşluk (sn)

Kullanım:  .venv/bin/python bench/rhythm.py
"""

import re

import numpy as np
from piper import PiperVoice

from jarvis_voice import OUT, ROOT, finalize
from speech_style import robot, say
from textnorm import prepare

PARAGRAPH = (
    "Günaydın efendim. Saat 08:15, hava 12°C ve parçalı bulutlu. "
    "Bugün iki toplantınız var, ilki 10:00'da. "
    "Ayrıca dün akşam Claude Code'da yarım kalan bir işiniz vardı, kaldığınız yerden açayım mı? "
    "Bu arada pil %64, şarja takmanızı öneririm."
)

VARIANTS = {
    # ad: (tonlama, ritim, virgül sn, cümle arası sn)
    "ritim_0_mevcut": (0.40, 0.30, 0.00, 0.30),
    "ritim_1_dogal": (0.45, 0.60, 0.12, 0.45),
    "ritim_2_nefesli": (0.45, 0.60, 0.22, 0.65),
    "ritim_3_canli": (0.55, 0.80, 0.15, 0.50),
}


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


if __name__ == "__main__":
    voice = PiperVoice.load(str(ROOT / "models" / "piper" / "eren.onnx"))
    sr = voice.config.sample_rate
    sents = [prepare(s) for s in sentences(PARAGRAPH)]
    print("\n".join(sents), "\n")
    for name, (ns, nw, cp, sp) in VARIANTS.items():
        parts = [np.zeros(int(sr * 0.3), dtype=np.float32)]
        for s in sents:
            parts += [robot(say(voice, s, 1.12, ns, nw, cp), sr), np.zeros(int(sr * sp), dtype=np.float32)]
        path = OUT / f"{name}.wav"
        finalize(parts, sr, path)
        print("→", path)
