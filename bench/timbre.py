"""Eren: ses rengi (timbre) denemeleri — Praat "Change gender" ile.

Perde (pitch) ve gırtlak rezonansı (formant) birbirinden bağımsız ayarlanır:
  formant < 1  → daha büyük/dolgun gırtlak hissi (daha "iri" ses)
  formant > 1  → daha küçük/genç gırtlak hissi
  pitch        → yarım ton cinsinden perde kaydırma
  aralık       → tonlama genişliği (1 = aynı, >1 daha melodik, <1 daha düz)

Ritim ayarları: ritim_1_dogal (kullanıcının seçtiği). Metin: sözlük + trnorm.
Hafif robot efekti en sonda uygulanır.

Kullanım:  .venv/bin/python bench/timbre.py
"""

import numpy as np
import parselmouth
from parselmouth.praat import call
from piper import PiperVoice

from jarvis_voice import OUT, ROOT, finalize
from rhythm import PARAGRAPH, sentences
from speech_style import robot, say
from textnorm import prepare

DOGAL = dict(ns=0.45, nw=0.60, cp=0.12, sp=0.45)

VARIANTS = {
    # ad: (formant oranı, perde yarım ton, tonlama aralığı)
    "renk_0_mevcut": (1.00, 0.0, 1.00),
    "renk_1_iri": (0.92, 0.0, 1.00),
    "renk_2_olgun": (0.95, -1.0, 0.90),
    "renk_3_genc": (1.06, 1.0, 1.05),
    "renk_4_melodik": (1.00, 0.0, 1.35),
    "renk_5_derin_sakin": (0.90, -2.0, 0.85),
}


def change_timbre(a, sr, formant, semitones, pitch_range):
    if formant == 1.0 and semitones == 0.0 and pitch_range == 1.0:
        return a
    snd = parselmouth.Sound(a.astype(np.float64), sampling_frequency=sr)
    pitch = call(snd.to_pitch(), "Get quantile", 0, 0, 0.5, "Hertz")  # mevcut medyan perde
    new_median = pitch * 2 ** (semitones / 12)
    out = call(snd, "Change gender", 60, 400, formant, new_median, pitch_range, 1.0)
    return out.values[0].astype(np.float32)


if __name__ == "__main__":
    voice = PiperVoice.load(str(ROOT / "models" / "piper" / "eren.onnx"))
    sr = voice.config.sample_rate
    sents = [prepare(s) for s in sentences(PARAGRAPH)]
    raw = [say(voice, s, 1.12, DOGAL["ns"], DOGAL["nw"], DOGAL["cp"]) for s in sents]  # aynı çekim, adil karşılaştırma
    for name, (fm, st, rng) in VARIANTS.items():
        parts = [np.zeros(int(sr * 0.3), dtype=np.float32)]
        for a in raw:
            b = change_timbre(a, sr, fm, st, rng)
            fade = int(sr * 0.02)
            b[:fade] *= np.linspace(0, 1, fade)
            parts += [robot(b, sr), np.zeros(int(sr * DOGAL["sp"]), dtype=np.float32)]
        path = OUT / f"{name}.wav"
        finalize(parts, sr, path)
        print("→", path)
