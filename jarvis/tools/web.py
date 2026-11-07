"""Web: site açma ve arama (varsayılan tarayıcıda)."""

import re
import urllib.parse

from . import STR, ToolResult, tool

# Sık kullanılan sitelerin kısa adları → adres
SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com", "github": "https://github.com",
    "gmail": "https://mail.google.com", "twitter": "https://x.com", "x": "https://x.com",
    "instagram": "https://www.instagram.com", "chatgpt": "https://chatgpt.com", "claude": "https://claude.ai",
    "whatsapp": "https://web.whatsapp.com", "netflix": "https://www.netflix.com", "spotify": "https://open.spotify.com",
    "hugging face": "https://huggingface.co", "huggingface": "https://huggingface.co", "reddit": "https://www.reddit.com",
    "linkedin": "https://www.linkedin.com", "wikipedia": "https://tr.wikipedia.org", "haritalar": "https://maps.google.com",
}


def _display(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.removeprefix("www.")
    for name, u in SITES.items():
        if urllib.parse.urlparse(u).netloc.removeprefix("www.") == host:
            return {"youtube": "YouTube", "github": "GitHub", "gmail": "Gmail", "chatgpt": "ChatGPT"}.get(name, name.title())
    return host


def normalize_url(url: str) -> str:
    u = url.strip().strip("'\"").rstrip("/")
    key = u.lower().removeprefix("https://").removeprefix("http://").removeprefix("www.")
    key = re.sub(r"\.(com|org|net|ai|co)(\.tr)?$", "", key)
    if key in SITES:
        return SITES[key]
    if not re.match(r"^https?://", u):
        if " " in u or "." not in u:          # adres değil, isim → arama yap
            return "https://www.google.com/search?q=" + urllib.parse.quote_plus(url)
        u = "https://" + u
    return u


def _q_open_url(ctx, a):
    u = normalize_url(a.get("url", ""))
    if "google.com/search?q=" in u:
        return f"{a.get('url')} için Google'da arama yapayım mı efendim?"
    return f"{_display(u)} sitesini açayım mı efendim?"


def _q_search(ctx, a):
    where = "YouTube'da" if a.get("site") == "youtube" else "Google'da"
    return f"{where} {a.get('query', '')} araması yapayım mı efendim?"


@tool("open_url", "Tarayıcıda bir web sitesini açar (ör. YouTube, GitHub, Gmail, bir adres). "
      "YouTube, Gmail gibi siteler için open_app değil bunu kullan.",
      {"url": STR | {"description": "Sitenin adı ya da adresi, ör. 'youtube' veya 'github.com'"}}, ["url"],
      confirm_text=_q_open_url)
def open_url(ctx, url: str):
    u = normalize_url(url)
    ctx.run(["xdg-open", u])
    return ToolResult(f"{_display(u)} açılıyor efendim.", data={"url": u})


@tool("web_search", "Google'da veya YouTube'da arama yapar. Kullanıcı YouTube derse şarkı/video açmak için "
      "de bunu kullan (site='youtube'). YouTube denmeyen şarkı/playlist istekleri spotify_play'e gider.",
      {"query": STR, "site": {"type": "string", "enum": ["google", "youtube"]}}, ["query"], confirm_text=_q_search)
def web_search(ctx, query: str, site: str = "google"):
    q = urllib.parse.quote_plus(query.strip())
    if site == "youtube":
        u, where = f"https://www.youtube.com/results?search_query={q}", "YouTube'da"
    else:
        u, where = f"https://www.google.com/search?q={q}", "Google'da"
    ctx.run(["xdg-open", u])
    return ToolResult(f"{where} {query} için arama yapıyorum efendim.", data={"url": u})
