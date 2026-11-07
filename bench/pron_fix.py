"""Eren: sorunlu kelimeler için alternatif okunuşlar (ses birimiyle elle yazım).

Her kelime kendi cümlesi içinde A/B/C olarak okunur. Önündeki bip sayısı
seçeneği gösterir: 1 bip = A (şu anki), 2 bip = B, 3 bip = C.

Kullanım:  .venv/bin/python bench/pron_fix.py
"""

import numpy as np
from piper import PiperVoice

from compare_trnorm import beep
from jarvis_voice import OUT, ROOT, finalize
from speech_style import robot, say

DOGAL = dict(ns=0.45, nw=0.60, cp=0.12)

# kelime: (cümle şablonu, {seçenek: ses birimleri})
WORDS = {
    "saat": ("{} sekiz on beş.", {
        "A": "saˈat",      # şu anki: sa-AT
        "B": "sˈaːt",      # tek uzun hece: sāt
        "C": "sˈaat",      # vurgu başta: SA-at
    }),
    "ilki": ("Bugün iki toplantınız var, {} onda.", {
        "A": "ɪlkˈɪ",      # şu anki: gevşek ı'ya yakın i
        "B": "ilkˈi",      # gergin i
        "C": "ilcˈi",      # gergin i + ince k
    }),
    "takmanızı öneririm": ("Bu arada pil yüzde altmış dört, şarj {}.", {
        "A": "takmˈanɯzɯ œneɾˈiɾɪm",   # şu anki
        "B": "takmˈanɯzɯ œneɾˈiɾim",   # sondaki i gergin
        "C": "takmanɯzˈɯ œneɾˈiɾim",   # vurgu sonda + gergin i
    }),
}

if __name__ == "__main__":
    voice = PiperVoice.load(str(ROOT / "models" / "piper" / "eren.onnx"))
    sr = voice.config.sample_rate
    gap = lambda s: np.zeros(int(sr * s), dtype=np.float32)
    for word, (template, opts) in WORDS.items():
        parts = [gap(0.3)]
        for n, (label, ph) in enumerate(opts.items(), 1):
            for _ in range(n):
                parts += [beep(sr), gap(0.12)]
            parts += [gap(0.25)]
            text = template.format(f"[[ {ph} ]]")
            parts += [robot(say(voice, text, 1.12, DOGAL["ns"], DOGAL["nw"], 0), sr), gap(0.8)]
        path = OUT / f"telaffuz_{word.split()[0]}.wav"
        finalize(parts, sr, path)
        print(f"{word:20s} → {path}")
