"""Seslendirmeden önce metni hazırlar:
telaffuz sözlüğü → trnorm → noktalama düzeltmesi → ses birimi düzeltmeleri.

Sıra önemli: önce İngilizce kelimeler ve kısaltmalar okunuşa çevrilir
(trnorm "CPU"yu "ce pe u" yapmasın diye), sonra trnorm sayıları, saatleri,
paraları ve kısaltmaları okunuşa çevirir. En sonda kulağa yanlış gelen
kelimeler elle yazılmış ses birimleriyle değiştirilir.
"""

import re

from trnorm import normalize

from pronounce import pronounce

_END = ".!?…"

# Kullanıcının kulakla seçtiği okunuşlar (Piper / eSpeak ses birimleri).
# Yeni kelime: pron_fix.py ile A/B/C üret, dinle, seçileni buraya ekle.
PHONEME_FIX = {
    "saat": "sˈaat",   # SA-at (2026-11-06, seçenek C)
    "ilki": "ilcˈi",   # net i + ince k (2026-11-06, seçenek C)
}

_FIX_PATTERN = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, PHONEME_FIX)) + r")(?!\w)", re.IGNORECASE)


def _fix(m):
    return f"[[ {PHONEME_FIX[m.group(0).lower()]} ]]"


def prepare(text: str) -> str:
    text = text.strip()
    out = normalize(pronounce(text)).strip()
    # trnorm bazen cümle sonu işaretini siliyor → tonlama bozulmasın diye geri ekle
    if text and text[-1] in _END and (not out or out[-1] not in _END):
        out += text[-1]
    return _FIX_PATTERN.sub(_fix, out)


if __name__ == "__main__":
    for t in ["Saat 14:30'da toplantınız var, hazırlayayım mı?", "Bugün iki toplantınız var, ilki 10:00'da.",
              "Saatler geçmiyor.", "CPU kullanımı %45."]:
        print(f"{t}\n  → {prepare(t)}")
