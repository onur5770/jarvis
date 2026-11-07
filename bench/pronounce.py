"""Seslendirmeden önce İngilizce kelimeleri Türkçe okunuşlarına çevirir.

"Claude Code'u aç" → "Klod Kod'u aç". Türkçe ekler (kesme işaretinden sonrası) korunur.
Yeni kelime eklemek için sözlüğe bir satır eklemen yeterli.
"""

import re

PRONOUNCE = {
    "claude code": "klod kod",
    "claude": "klod",
    "code": "kod",
    "youtube": "yutub",
    "google": "gugıl",
    "github": "githab",
    "spotify": "spotifay",
    "chrome": "krom",
    "firefox": "fayırfoks",
    "jarvis": "carvis",
    "obsidian": "obsidiyın",
    "linux": "linuks",
    "ubuntu": "ubuntu",
    "wifi": "vayfay",
    "online": "onlayn",
    "email": "imeyl",
    "e-mail": "imeyl",
    "cpu": "si pi yu",
    "gpu": "ci pi yu",
    "usb": "yu es bi",
    "ai": "ey ay",
}

_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(PRONOUNCE, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def _sub(m):
    word = m.group(0)
    out = PRONOUNCE[word.lower()]
    return out.capitalize() if word[0].isupper() else out


def pronounce(text: str) -> str:
    return _PATTERN.sub(_sub, text)


if __name__ == "__main__":
    for t in ["Jarvis projesinde Claude Code başlatıldı.", "YouTube'u açıyorum efendim.",
              "Google'da aradım, GitHub'da da buldum.", "Spotify'da müzik çalıyor."]:
        print(f"{t}  →  {pronounce(t)}")
