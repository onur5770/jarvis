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


# Görünüm modu: "Jarvis panel modu", "normal pencereye geç", "tam ekran yap"
_MODES = [("hud", r"\b(tam ekran mod|tam ekrana geç|hud)"),       # "YouTube'u tam ekran yap" mod değil
          ("window", r"\b(normal pencere|pencere mod|büyük pencere)"),
          ("panel", r"\b(küçük panel|panel mod|panele geç)")]


def mode_command(text: str) -> str | None:
    t = _norm(text)
    if len(t.split()) > 6:          # uzun cümle → bir istek, mod komutu değil
        return None
    for mode, pat in _MODES:
        if re.search(pat, t):
            return mode
    return None


# Kullanıcı Jarvis'in bir önceki işi yapamadığını söylüyor → hata defteri
_COMPLAINT = re.compile(
    r"\b(yapama(dın|mışsın|dınız|mışsınız)|yapma(dın|mışsın)|olmadı|olmamış|çalışmadı|çalışmıyor|beceremedin|"
    r"açama(dın|mışsın)|açma(dın|mışsın)|yanlış (yaptın|anladın|açtın|oldu|yaptınız|anladınız|şarkı|liste)|"
    r"başlamadı|çalmadı|çalmıyor|açılmadı|açılmıyor|değişmedi|^hani\b|"
    r"hata yaptın|hatalı (oldu|yaptın)|hata defterine|hatalara (ekle|kaydet|yaz)|bunu (kaydet|not et) düzelt)")


# Kullanıcı bir önceki işi düzeltiyor ("hayır, 23 olanı", "2023 değil") → defter + istek yine işlenir
_CORRECTION = re.compile(r"^(hayır|yok|olmaz|o değil|onu değil)\b|\b\w+ değil( (ya|olum|be|lan|ki))?$")


def is_correction(text: str) -> bool:
    t = _norm(text)
    return len(t.split()) <= 12 and bool(_CORRECTION.search(t))


def is_complaint(text: str) -> bool:
    t = _norm(text)
    return len(t.split()) <= 14 and bool(_COMPLAINT.search(t))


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
