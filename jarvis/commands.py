"""Sistem komutları: LLM'e gitmeden, doğrudan ve sabit şekilde algılanır.

"Jarvis kapan"          → uyku (dinlemeye devam eder)
"Jarvis tamamen kapan"  → program tamamen kapanır
"araçları yenile"       → komutlar.yaml yeniden yüklenir

Ayrıca onay cevaplarını ("evet", "hayır") anlayan is_yes().
"""

import re

SLEEP = "sleep"
SHUTDOWN = "shutdown"
RELOAD = "reload"

_SLEEP_WORDS = {"kapan", "kapa", "kapanabilirsin", "kapansana", "uyu", "uyku moduna geç", "sus", "yeter"}


def _norm(text: str) -> str:
    t = text.replace("İ", "i").replace("I", "ı").lower()
    t = re.sub(r"[^\wçğıöşü ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def system_command(text: str) -> str | None:
    t = _norm(text)
    # Önce "tamamen" kontrol edilir ki "kapan" ile karışmasın
    if re.search(r"\btamamen kapa", t):
        return SHUTDOWN
    if re.search(r"\b(araçları|komutları) (yenile|güncelle|yeniden yükle)", t):
        return RELOAD
    rest = re.sub(r"\b(jarvis|carvis|cervis|hey|tamam|teşekkürler|teşekkür ederim|sağ ol|artık|şimdilik)\b", " ", t)
    rest = re.sub(r"\s+", " ", rest).strip()
    if rest in _SLEEP_WORDS:
        return SLEEP
    return None


_YES = {"evet", "onaylıyorum", "onayla", "onaylarım", "tamam", "olur", "yap", "peki", "eminim", "kesinlikle",
        "aynen", "elbette", "tabii", "tabi", "doğru", "devam"}
_NO = {"hayır", "iptal", "vazgeç", "vazgeçtim", "yapma", "dur", "olmaz", "istemiyorum", "bekle", "değil"}


def is_yes(text: str) -> bool:
    """Onay sorusuna verilen cevap EVET mi? Belirsizse / hayırsa False (güvenli taraf)."""
    words = set(_norm(text).split())
    if not words or words & _NO:
        return False
    return bool(words & _YES)


# Kısa sohbet cümleleri: bunlarda modele araç verilmez (küçük model "nasılsın"da bile araç çağırabiliyor)
_SMALLTALK = re.compile(
    r"^(hey |selam |merhaba )?(jarvis )?(nasılsın|naber|ne haber|napıyorsun|ne yapıyorsun|iyi misin|keyfin nasıl|"
    r"günaydın|iyi akşamlar|iyi geceler|tünaydın|merhaba|selam|selamlar|teşekkürler|teşekkür ederim|çok teşekkürler|"
    r"sağ ol|sağol|eyvallah|harikasın|aferin|bravo|çok iyisin)( jarvis)?$")


def is_smalltalk(text: str) -> bool:
    return bool(_SMALLTALK.match(_norm(text)))
