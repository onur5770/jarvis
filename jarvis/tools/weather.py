"""Hava durumu: internetten (Open-Meteo, ücretsiz, anahtar gerekmez) öğrenir.

Jarvis'in internete çıkan tek aracı budur ve sadece okuma yapar. Gönderilen tek şey şehir adı ve
koordinattır. Şehir söylenmezse config.toml → [tools] sehir kullanılır.
"""

import json
import logging
import urllib.parse
import urllib.request

from . import STR, ToolResult, tool

log = logging.getLogger(__name__)

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
DAYS = {"today": 0, "tomorrow": 1}

# WMO hava kodları → Türkçe
WMO = {
    0: "açık", 1: "çoğunlukla açık", 2: "parçalı bulutlu", 3: "kapalı",
    45: "sisli", 48: "kırağılı sis",
    51: "hafif çiseleme", 53: "çiseleme", 55: "yoğun çiseleme", 56: "dondurucu çiseleme", 57: "dondurucu çiseleme",
    61: "hafif yağmurlu", 63: "yağmurlu", 65: "şiddetli yağmurlu", 66: "dondurucu yağmur", 67: "dondurucu yağmur",
    71: "hafif kar yağışlı", 73: "kar yağışlı", 75: "yoğun kar yağışlı", 77: "kar taneli",
    80: "hafif sağanak yağışlı", 81: "sağanak yağışlı", 82: "şiddetli sağanak yağışlı",
    85: "kar sağanaklı", 86: "yoğun kar sağanaklı",
    95: "gök gürültülü fırtınalı", 96: "dolu ve fırtına ihtimalli", 99: "dolu ve fırtına ihtimalli",
}

_geo_cache: dict[str, dict] = {}


def _get(url: str, params: dict, timeout: float = 6.0) -> dict:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}", headers={"User-Agent": "jarvis-asistan"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def locative(name: str) -> str:
    """'Ankara' → "Ankara'da", 'Eskişehir' → "Eskişehir'de", 'Bitlis' → "Bitlis'te" (ünlü uyumu + sertleşme)."""
    low = name.replace("İ", "i").replace("I", "ı").lower()
    vowels = [c for c in low if c in "aıoueiöü"]
    v = "a" if (vowels and vowels[-1] in "aıou") else "e"
    c = "t" if low and low[-1] in "fstkçşhp" else "d"
    return f"{name}'{c}{v}"


def degrees(t: float) -> str:
    n = round(t)
    return f"eksi {abs(n)}" if n < 0 else str(n)


def geocode(city: str) -> dict | None:
    key = city.strip().lower()
    if key in _geo_cache:
        return _geo_cache[key]
    res = _get(GEO_URL, {"name": city.strip(), "count": 5, "language": "tr", "format": "json"}).get("results") or []
    if not res:
        return None
    best = next((r for r in res if r.get("country_code") == "TR"), res[0])   # aynı adlı yerlerde Türkiye öncelikli
    place = {"name": best["name"], "lat": best["latitude"], "lon": best["longitude"]}
    _geo_cache[key] = place
    return place


def describe(place: str, data: dict, day: str) -> str:
    """Open-Meteo cevabından tek, kısa, sesli okunacak Türkçe cümle."""
    d = data["daily"]
    i = DAYS.get(day, 0)
    hi, lo = degrees(d["temperature_2m_max"][i]), degrees(d["temperature_2m_min"][i])
    rain = (d.get("precipitation_probability_max") or [None] * 3)[i]
    rain_txt = f", yağış ihtimali yüzde {rain}" if rain is not None and rain >= 20 else ""
    if i == 0:
        cur = data["current"]
        sky = WMO.get(cur["weather_code"], "")
        feels = round(cur["apparent_temperature"])
        feel_txt = f", hissedilen {degrees(feels)}" if abs(feels - round(cur["temperature_2m"])) >= 3 else ""
        return (f"{locative(place)} şu an {degrees(cur['temperature_2m'])} derece{feel_txt}, hava {sky} efendim. "
                f"Bugün en yüksek {hi}, en düşük {lo} derece{rain_txt}.")
    sky = WMO.get(d["weather_code"][i], "")
    return f"Yarın {locative(place)} hava {sky}, en yüksek {hi}, en düşük {lo} derece{rain_txt} efendim."


@tool("weather", "Hava durumunu internetten öğrenir (bugün ya da yarın). Şehir söylenmediyse city boş bırakılır.",
      {"city": STR | {"description": "Şehir adı, ör. 'Ankara'. Kullanıcı söylemediyse boş bırak."},
       "day": {"type": "string", "enum": list(DAYS)}}, readonly=True)
def weather(ctx, city: str = "", day: str = "today"):
    city = (city or "").strip() or ctx.cfg.get("tools", {}).get("sehir", "").strip()
    if not city:
        return ToolResult("Hangi şehir için bakayım efendim?", ok=False)
    day = day if day in DAYS else "today"
    try:
        place = geocode(city)
        if not place:
            return ToolResult(f"{city} diye bir yer bulamadım efendim.", ok=False)
        data = _get(FORECAST_URL, {
            "latitude": place["lat"], "longitude": place["lon"], "timezone": "auto", "forecast_days": 3,
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"})
    except Exception as e:      # internet yok, site cevap vermiyor...
        log.warning("hava durumu alınamadı: %s", e)
        return ToolResult("Şu an hava durumuna ulaşamıyorum efendim, internet bağlantısını kontrol eder misiniz?",
                          ok=False)
    return ToolResult(describe(place["name"], data, day), data={"place": place})
