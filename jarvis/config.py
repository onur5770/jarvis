"""config.toml dosyasını okur; arayüzden değiştirilen tek tek ayarları yorumları bozmadan yazar."""

import json
import re
import tomllib
from pathlib import Path

from . import ROOT


def load(path: str | Path | None = None) -> dict:
    p = Path(path) if path else ROOT / "config.toml"
    with open(p, "rb") as f:
        return tomllib.load(f)


def _toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    return json.dumps(str(v), ensure_ascii=False)        # TOML temel dizgesi = JSON dizgesi


def set_value(section: str, key: str, value, path: str | Path | None = None):
    """[section] altındaki `key = ...` satırının sadece DEĞERİNİ değiştirir (satır sonu yorumu korunur).
    Anahtar yoksa bölümün sonuna eklenir."""
    p = Path(path) if path else ROOT / "config.toml"
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    head = re.compile(r"^\s*\[([^\]]+)\]\s*(#.*)?$")
    kv = re.compile(rf"^(\s*{re.escape(key)}\s*=\s*)(\"(?:[^\"\\]|\\.)*\"|[^#\n]*?)(\s*(#.*)?)(\n?)$")
    cur, last_in_section = None, None
    for i, line in enumerate(lines):
        m = head.match(line)
        if m:
            cur = m.group(1).strip()
            continue
        if cur == section:
            last_in_section = i
            m = kv.match(line)
            if m:
                lines[i] = f"{m.group(1)}{_toml_value(value)}{m.group(3)}{m.group(5)}"
                break
    else:
        if last_in_section is None:
            lines.append(f"\n[{section}]\n{key} = {_toml_value(value)}\n")
        else:
            lines.insert(last_in_section + 1, f"{key} = {_toml_value(value)}\n")
    text = "".join(lines)
    tomllib.loads(text)                       # bozuk dosya yazılmasın
    p.write_text(text, encoding="utf-8")
