"""Not alma: Obsidian'a, sadece 'Jarvis Notları' klasörüne, sadece EKLEME yaparak yazar.

Mevcut notları asla silmez ya da üzerine yazmaz. Her gün için bir dosya: 2026-11-06.md
"""

import datetime as dt
import os
from pathlib import Path

from . import STR, ToolResult, tool

_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def notes_dir(ctx) -> Path:
    return Path(os.path.expanduser(ctx.cfg.get("tools", {}).get("notes_dir", "~/Masaüstü/Notlar/Jarvis Notları")))


def today_file(ctx, day: dt.date | None = None) -> Path:
    day = day or dt.date.today()
    return notes_dir(ctx) / f"{day:%Y-%m-%d}.md"


@tool("take_note", "Kullanıcının söylediğini Obsidian'a not olarak kaydeder.", {"text": STR}, ["text"],
      confirm_text=lambda c, a: f"Şunu not alayım mı efendim: {a.get('text', '').strip()}")
def take_note(ctx, text: str):
    text = text.strip()
    if not text:
        return ToolResult("Neyi not alayım efendim?", ok=False)
    f = today_file(ctx)
    line = f"- {dt.datetime.now():%H:%M} {text}\n"
    if ctx.dry_run:
        return ToolResult("Not aldım efendim.", data={"file": str(f), "line": line})
    f.parent.mkdir(parents=True, exist_ok=True)
    new = not f.exists()
    with open(f, "a", encoding="utf-8") as fh:       # "a" → sadece sona ekler
        if new:
            d = dt.date.today()
            fh.write(f"---\ntags: [jarvis, not]\n---\n# Jarvis Notları — {d.day} {_MONTHS[d.month - 1]} {d.year}\n\n")
        fh.write(line)
    return ToolResult("Not aldım efendim.", data={"file": str(f)})


@tool("read_notes", "Bugün alınan notları okur.", readonly=True)
def read_notes(ctx):
    f = today_file(ctx)
    if not f.exists():
        return ToolResult("Bugün henüz not almadınız efendim.")
    items = [ln[2:].split(" ", 1)[1] for ln in f.read_text(encoding="utf-8").splitlines()
             if ln.startswith("- ") and " " in ln[2:]]
    if not items:
        return ToolResult("Bugün henüz not almadınız efendim.")
    return ToolResult(f"Bugün {len(items)} notunuz var efendim: " + ". ".join(items[-5:]) + ".")
