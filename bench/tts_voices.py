"""Aşama 1 — Piper Türkçe ses (Eren).

Eren sesini indirir, aynı cümleleri seslendirir, hızını ölçer
ve sonuçları bench/out/tts_<ses>.wav olarak kaydeder.

Kullanım:  .venv/bin/python bench/tts_voices.py [--play]
"""

import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

from piper import PiperVoice

from pronounce import pronounce

ROOT = Path(__file__).resolve().parent.parent
VOICE_DIR = ROOT / "models" / "piper"
OUT = ROOT / "bench" / "out"
HF = "https://huggingface.co"
# ad: (depo, onnx dosyası, config dosyası)
VOICE_SRC = {
    "eren": ("99eren99/piper-turkish-tts", "model.onnx", "config.json"),
}
VOICES = list(VOICE_SRC)

TEXT = (
    "Buyurun efendim, sizi dinliyorum. "
    "YouTube'u açıyorum. Jarvis projesinde Claude Code başlatıldı. "
    "Spotify'da sıradaki şarkıya geçtim, GitHub sayfanız da açık. "
    "Pil yüzde yetmiş sekiz, şarj takılı değil. "
    "Çöp kutusunu boşaltacağım efendim, onaylıyor musunuz?"
)


def download(name):
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    repo, onnx, cfg = VOICE_SRC[name]
    for src, ext in ((onnx, ".onnx"), (cfg, ".onnx.json")):
        dst = VOICE_DIR / f"{name}{ext}"
        if not dst.exists():
            print(f"indiriliyor: {dst.name}")
            urllib.request.urlretrieve(f"{HF}/{repo}/resolve/main/{src}", dst)
    return VOICE_DIR / f"{name}.onnx"


def synth(voice, text, path):
    with wave.open(str(path), "wb") as wf:
        if hasattr(voice, "synthesize_wav"):  # piper-tts >= 1.3
            voice.synthesize_wav(text, wf)
        else:
            voice.synthesize(text, wf)
    with wave.open(str(path)) as wf:
        return wf.getnframes() / wf.getframerate()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    play = "--play" in sys.argv
    for name in VOICES:
        try:
            model = download(name)
            t = time.perf_counter()
            voice = PiperVoice.load(str(model))
        except Exception as e:
            print(f"{name:12s} YÜKLENEMEDİ: {e}")
            continue
        load = time.perf_counter() - t
        out = OUT / f"tts_{name}.wav"
        t = time.perf_counter()
        dur = synth(voice, pronounce(TEXT), out)
        gen = time.perf_counter() - t
        print(f"{name:12s} yükleme {load:.2f}s | {dur:.1f}s ses {gen:.2f}s'de üretildi "
              f"(gerçek zamandan {dur / gen:.0f}x hızlı) → {out}")
        if play:
            print(f"  ▶ {name} çalıyor...")
            subprocess.run(["pw-play", str(out)])
