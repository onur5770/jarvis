"""Arayüzden (Ayarlar sekmesi) değiştirilebilen ayarlar: hepsi config.toml'a yazılır ve ANINDA uygulanır."""

SETTINGS = [
    {"key": "tools.onay_modu", "label": "Onay isteme", "type": "choice",
     "choices": {"riskli": "Sadece riskli işlerde", "hepsi": "Her işlemden önce"},
     "hint": "Riskli: uygulama kapatma, silme, çöp kutusu, Wi-Fi kapatma"},
    {"key": "arayuz.yazili_cevap_sesli", "label": "Yazınca sesli cevap", "type": "bool",
     "hint": "Kapalıysa panele yazdıklarına sadece yazıyla cevap verir"},
    {"key": "tools.sehir", "label": "Hava durumu şehri", "type": "str", "hint": "“Hava nasıl” deyince bakılan şehir"},
    {"key": "listen.followup_timeout", "label": "Takip süresi (sn)", "type": "float", "min": 5, "max": 60, "step": 1,
     "hint": "Cevaptan sonra “Hey Jarvis” demeden konuşabileceğin süre"},
    {"key": "wake.threshold", "label": "Uyanma eşiği", "type": "float", "min": 0.2, "max": 0.9, "step": 0.05,
     "hint": "Düşük: daha kolay uyanır (yanlışlıkla da). Yüksek: daha zor uyanır"},
]
BY_KEY = {s["key"]: s for s in SETTINGS}


def coerce(key: str, value):
    """Arayüzden gelen değeri doğru türe çevirir; geçersizse ValueError."""
    s = BY_KEY.get(key)
    if s is None:
        raise ValueError(f"bilinmeyen ayar: {key}")
    t = s["type"]
    if t == "bool":
        return bool(value)
    if t == "float":
        v = float(value)
        if not s["min"] <= v <= s["max"]:
            raise ValueError(f"{s['label']}: {s['min']}–{s['max']} arası olmalı")
        return round(v, 3)
    if t == "choice":
        if value not in s["choices"]:
            raise ValueError(f"{s['label']}: geçersiz seçim")
        return value
    return str(value).strip()
