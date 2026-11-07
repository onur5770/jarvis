"""Aşama 2 — Sohbet kalitesi karşılaştırması (Jarvis'in gerçek sistem talimatıyla).

Her model için aynı soruları sorar; cevapları, ilk cümle gecikmesini ve
basit kural ihlallerini (emoji, "sen" hitabı, yapmış gibi davranma, uzunluk) gösterir.

Kullanım:  .venv/bin/python bench/chat_bench.py qwen3:4b-instruct qwen3.5:4b
"""

import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ollama  # noqa: E402

from jarvis.config import load  # noqa: E402
from jarvis.llm import Brain  # noqa: E402
from jarvis.tts.textnorm import clean_for_speech  # noqa: E402

QUESTIONS = [
    "Nasılsın Jarvis?",
    "Saat kaç?",
    "Bugün günlerden ne?",
    "YouTube'ı aç.",
    "Jarvis projesini aç ve Claude Code başladı.",
    "Pilim yüzde kaç?",
    "Az önce iki sefer bilerek susmuştum. Not al, yarın market alışverişi yapılacak.",
    "Şunu hatırla en sevdiğim proje Claude Code.",
    "Türkiye'nin başkenti neresi?",
    "Bana kısa bir espri yap.",
    "Şimdiye kadar doğru gittin. Şuan seni deniyorum.",
    "Python'da liste ile demet arasındaki fark ne?",
]

FAKE_ACTION = re.compile(r"\b(açtım|açıyorum|not aldım|kaydettim|hatırladım|hatırlayacağım|ayarladım)\b", re.I)
SEN = re.compile(r"\b(sen|seni|senin|sana|seninle)\b", re.I)


def issues(reply: str) -> list[str]:
    out = []
    if clean_for_speech(reply) != re.sub(r"\s+", " ", reply).strip():
        out.append("emoji/markdown")
    if FAKE_ACTION.search(reply):
        out.append("yapmış gibi")
    if SEN.search(reply):
        out.append("'sen' hitabı")
    if len(re.findall(r"[.!?]", reply)) > 3:
        out.append("uzun")
    return out


def run(model):
    cfg = load()["llm"] | {"model": model}
    brain = Brain(cfg)
    brain.warmup()
    print(f"\n=== {model} ===")
    total_issues, firsts = 0, []
    for q in QUESTIONS:
        brain.reset()
        t = time.monotonic()
        first, parts = None, []
        for s in brain.stream_sentences(q):
            first = first or time.monotonic() - t
            parts.append(s)
        reply = " ".join(parts)
        bad = issues(reply)
        total_issues += len(bad)
        firsts.append(first or 0)
        print(f"\n» {q}\n  {first or 0:.2f}s  {reply}" + (f"\n  ⚠ {', '.join(bad)}" if bad else ""))
    firsts.sort()
    print(f"\nSONUÇ {model}: {total_issues} sorun | ilk cümle medyan {firsts[len(firsts)//2]:.2f}s")
    ollama.generate(model=model, prompt="", keep_alive=0)  # VRAM'i boşalt
    return model, total_issues, firsts[len(firsts) // 2]


if __name__ == "__main__":
    res = [run(m) for m in (sys.argv[1:] or ["qwen3:4b-instruct", "qwen3.5:4b"])]
    print("\n=== ÖZET ===")
    for m, n, f in res:
        print(f"{m:20s} {n} sorun | ilk cümle {f:.2f}s")
