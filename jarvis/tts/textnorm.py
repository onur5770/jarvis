"""Seslendirmeden önce metni hazırlar:
temizlik → telaffuz sözlüğü → trnorm → noktalama düzeltmesi → ses birimi düzeltmeleri.

Sıra önemli: önce İngilizce kelimeler ve kısaltmalar okunuşa çevrilir
(trnorm "CPU"yu "ce pe u" yapmasın diye), sonra trnorm sayıları, saatleri,
paraları ve kısaltmaları okunuşa çevirir. En sonda kulağa yanlış gelen
kelimeler elle yazılmış ses birimleriyle değiştirilir.
"""

import re
import unicodedata

from trnorm import normalize

from .pronounce import pronounce

_END = ".!?…"

# Kullanıcının kulakla seçtiği okunuşlar (Piper / eSpeak ses birimleri).
# Yeni kelime: bench/pron_fix.py ile A/B/C üret, dinle, seçileni buraya ekle.
PHONEME_FIX = {
    "saat": "sˈaat",   # SA-at (2026-11-06, seçenek C)
    "ilki": "ilcˈi",   # net i + ince k (2026-11-06, seçenek C)
}

_FIX_PATTERN = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, PHONEME_FIX)) + r")(?!\w)", re.IGNORECASE)
_MARKDOWN = re.compile(r"[*_`#>~|]|^\s*[-•]\s+", re.MULTILINE)


def clean_for_speech(text: str) -> str:
    """Emoji, markdown ve sesli okunamayacak sembolleri temizler."""
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("So", "Sk", "Cs", "Co")
                   and not (0x1F000 <= ord(ch) <= 0x1FFFF) and ch not in "‍️")
    text = _MARKDOWN.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def _fix(m):
    return f"[[ {PHONEME_FIX[m.group(0).lower()]} ]]"


def prepare(text: str) -> str:
    text = clean_for_speech(text)
    if not text:
        return ""
    out = normalize(pronounce(text)).strip()
    # trnorm bazen cümle sonu işaretini siliyor → tonlama bozulmasın diye geri ekle
    if text[-1] in _END and (not out or out[-1] not in _END):
        out += text[-1]
    return _FIX_PATTERN.sub(_fix, out)
