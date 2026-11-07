"""Tarayıcı açmadan bilgi: soruyu internetten (resmi, ücretsiz kaynaklar) bakıp DOĞRUDAN cevaplar.

  ask_web      : Wikipedia'da (Türkçe) arar, bulduğu özetlere göre soruyu Jarvis'in beyniyle 1-2 cümlede cevaplar
  exchange_rate: döviz kuru (frankfurter.dev, Avrupa Merkez Bankası verisi, iş günü sonu)

Not: Maç skoru, son dakika haber gibi ANLIK bilgiler için bir arama servisi anahtarı gerekir
(ör. Brave Search API). Arama sitelerini otomatik taramak kurallara aykırı olduğu için yapılmıyor.
"""

import json
import logging
import re
import urllib.parse
import urllib.request

from . import STR, ToolResult, tool

log = logging.getLogger(__name__)
UA = {"User-Agent": "jarvis-asistan/1.0 (kisisel sesli asistan)"}
WIKI = "https://tr.wikipedia.org"


def _get(url: str, timeout: float = 6.0):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def wiki_extracts(query: str, n: int = 2) -> list[tuple[str, str]]:
    """Wikipedia'da arar; ilk n sayfanın (başlık, özet) çiftleri."""
    res = _get(f"{WIKI}/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "list": "search", "srsearch": query, "srlimit": n, "format": "json", "utf8": 1}))
    out = []
    for hit in res.get("query", {}).get("search", [])[:n]:
        title = hit["title"]
        try:
            s = _get(f"{WIKI}/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'))}")
            if s.get("extract"):
                out.append((title, s["extract"][:1200]))
        except Exception:
            continue
    return out


ANSWER_PROMPT = """Aşağıdaki kaynaklara dayanarak soruyu Türkçe, en fazla iki kısa cümleyle, "efendim" diyerek cevapla.
Kaynaklarda cevap yoksa sadece BILMIYORUM yaz. Uydurma, tahmin etme. Emoji ve madde işareti kullanma.

Soru: {question}

Kaynaklar:
{sources}"""


@tool("ask_web",
      "Bilgi sorusunu internetten (Wikipedia) bakıp DOĞRUDAN cevaplar, tarayıcı açmaz. Kişi, yer, takım, tarih, "
      "kavram gibi bilgi soruları ve kendinden emin olmadığın konular için kullan. Kullanıcı açıkça "
      "'Google'da ara' ya da 'tarayıcıda aç' demediyse web_search yerine bunu kullan.",
      {"question": STR | {"description": "Kullanıcının sorusu"},
       "search_terms": STR | {"description": "Wikipedia'da aranacak kısa terim, ör. 'Bursaspor'"}},
      ["question"], readonly=True)
def ask_web(ctx, question: str, search_terms: str = ""):
    terms = (search_terms or question).strip()
    try:
        found = wiki_extracts(terms)
    except Exception as e:
        log.warning("Wikipedia'ya ulaşılamadı: %s", e)
        return ToolResult("Şu an internete ulaşamıyorum efendim.", ok=False)
    if not found:
        return ToolResult("Bu konuda güvenilir bir bilgi bulamadım efendim.", ok=False)
    ask = getattr(ctx, "ask_llm", None)
    if ask is None:                                    # beyin yoksa (testler): ilk özetin ilk cümlesi
        first = re.split(r"(?<=[.!?])\s", found[0][1])[0]
        return ToolResult(first, data={"sources": [t for t, _ in found]})
    sources = "\n\n".join(f"[{t}] {x}" for t, x in found)
    answer = ask(ANSWER_PROMPT.format(question=question, sources=sources)).strip()
    if not answer or "BILMIYORUM" in answer.upper().replace("İ", "I"):
        return ToolResult("Bu sorunun cevabını kaynaklarda bulamadım efendim.", ok=False,
                          data={"sources": [t for t, _ in found]})
    return ToolResult(answer, data={"sources": [t for t, _ in found]})


CURRENCIES = {"dolar": "USD", "usd": "USD", "euro": "EUR", "avro": "EUR", "eur": "EUR", "sterlin": "GBP",
              "pound": "GBP", "gbp": "GBP", "frank": "CHF", "yen": "JPY", "ruble": "RUB"}
NAMES = {"USD": "Dolar", "EUR": "Euro", "GBP": "Sterlin", "CHF": "İsviçre frangı", "JPY": "Yen", "RUB": "Ruble"}


def _money(x: float) -> str:
    lira, kurus = int(x), round((x - int(x)) * 100)
    if kurus == 100:
        lira, kurus = lira + 1, 0
    return f"{lira} lira" + (f" {kurus} kuruş" if kurus else "")


@tool("exchange_rate", "Döviz kurunu söyler: dolar, euro, sterlin kaç lira.",
      {"currency": STR | {"description": "dolar, euro, sterlin..."}}, ["currency"], readonly=True)
def exchange_rate(ctx, currency: str):
    code = CURRENCIES.get(currency.strip().lower().replace("ı", "i"), currency.strip().upper()[:3])
    try:
        d = _get(f"https://api.frankfurter.dev/v1/latest?from={code}&to=TRY")
        rate = d["rates"]["TRY"]
    except Exception as e:
        log.warning("kur alınamadı: %s", e)
        return ToolResult("Şu an döviz kuruna ulaşamıyorum efendim.", ok=False)
    return ToolResult(f"1 {NAMES.get(code, code)} {_money(rate)} efendim. Bu, Avrupa Merkez Bankası'nın "
                      f"son iş günü kuru.", data={"rate": rate, "date": d.get("date")})
