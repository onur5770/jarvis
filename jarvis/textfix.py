"""Küçük modelin sık yaptığı Türkçe hatalarını, cümle seslendirilmeden ve ekrana yazılmadan önce düzeltir.

Soru eki: kişi eki "mi"den SONRA gelir ve "mi" ayrı yazılır.
  "seçersiniz mi" / "seçersinizmi" → "seçer misiniz"     "bahsederiz mi" → "bahseder miyiz"
  "geliyorsun mu" → "geliyor musun"                       "yapmazsınız mı" → "yapmaz mısınız"
(Sadece fiil gibi -r/-z ile biten köklerde; "kızım mı" gibi isimlere dokunulmaz.)
"""

import re

_VOWELS = "aıoueiöü"
_Q_VOWEL = {"a": "ı", "ı": "ı", "o": "u", "u": "u", "e": "i", "i": "i", "ö": "ü", "ü": "ü"}

# kök (r/z ile biter) + kişi eki + (boşluk) + mi
_PAT = re.compile(r"\b(\w*?\w(?:r|z))(sınız|siniz|sunuz|sünüz|sın|sin|sun|sün|ız|iz|uz|üz)\s?(mı|mi|mu|mü)\b",
                  re.IGNORECASE)


def _qv(stem: str) -> str:
    for c in reversed(stem.lower()):
        if c in _VOWELS:
            return _Q_VOWEL[c]
    return "i"


def _fix_q(m: re.Match) -> str:
    stem, person = m.group(1), m.group(2).lower()
    if len(stem) < 3:
        return m.group(0)
    v = _qv(stem)
    if person.startswith("s") and person.endswith("z"):       # siz
        tail = f"s{v}n{v}z"
    elif person.startswith("s"):                              # sen
        tail = f"s{v}n"
    else:                                                     # biz
        tail = f"y{v}z"
    return f"{stem} m{v}{tail}"


def fix_turkish(text: str) -> str:
    return _PAT.sub(_fix_q, text)
