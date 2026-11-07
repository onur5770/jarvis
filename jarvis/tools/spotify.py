"""Spotify: şarkı, çalma listesi, albüm, sanatçı, beğenilenler çalma; karışık çalma; Spotify'ın kendi sesi.

İki çalışma şekli:
  1. Bağlantı KURULMADAN: Spotify uygulamasında arama sayfası açılır (çalmayı kullanıcı seçer).
  2. Bağlantı KURULUNCA (Spotify Web API, Premium): bulur ve DOĞRUDAN çalar. Kendi listelerinizi adıyla bulur,
     beğenilenleri çalar, "bu listeden X'i çal" yapabilir, karışık çalmayı açar. Kurulum (bir kez):
         .venv/bin/python -m jarvis.tools.spotify_auth

Çalma, Web API'nin çalar komutlarıyla masaüstündeki Spotify uygulamasında başlatılır (uygulama kapalıysa açılır).
Çalar komutları kullanılamazsa eski yönteme (MPRIS OpenUri) düşer.
"""

import base64
import difflib
import hashlib
import json
import logging
import re
import secrets
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

from . import INT, STR, ToolResult, tool

log = logging.getLogger(__name__)

API = "https://api.spotify.com/v1"
TOKEN_URL = "https://accounts.spotify.com/api/token"
AUTH_URL = "https://accounts.spotify.com/authorize"
REDIRECT = "http://127.0.0.1:8888/callback"
SCOPES = ("playlist-read-private playlist-read-collaborative user-library-read "
          "user-read-playback-state user-modify-playback-state")
MPRIS = "org.mpris.MediaPlayer2.spotify"
KINDS = {"track": "şarkı", "playlist": "çalma listesi", "album": "albüm", "artist": "sanatçı", "liked": "beğenilenler"}
LIKED_WORDS = {"beğenilenler", "beğenilen", "beğendiklerim", "beğendiğim şarkılar", "beğenilen şarkılar",
               "liked", "liked songs", "favoriler", "favorilerim"}
CURRENT_WORDS = {"bu", "bu liste", "şu anki", "şimdiki", "çalan", "current", "mevcut"}


class SpotifyError(Exception):
    def __init__(self, status: int, msg: str = ""):
        super().__init__(f"{status} {msg}")
        self.status = status


# ------------------------------------------------------------------ masaüstü uygulaması
def spotify_running() -> bool:
    try:
        out = subprocess.run(["gdbus", "call", "--session", "-d", "org.freedesktop.DBus", "-o", "/org/freedesktop/DBus",
                              "-m", "org.freedesktop.DBus.NameHasOwner", MPRIS],
                             capture_output=True, text=True, timeout=3).stdout
        return "true" in out
    except Exception:
        return False


def open_uri(ctx, uri: str):
    """Eski yöntem: Spotify'a bir adres açtırır (arama sayfası için ya da çalar komutları yoksa)."""
    if spotify_running():
        ctx.run(["gdbus", "call", "--session", "-d", MPRIS, "-o", "/org/mpris/MediaPlayer2",
                 "-m", "org.mpris.MediaPlayer2.Player.OpenUri", uri], detach=False, timeout=5)
    else:
        ctx.run(["spotify", f"--uri={uri}"], detach=True)


# ------------------------------------------------------------------ Web API
class SpotifyAPI:
    def __init__(self, ctx):
        self.ctx = ctx
        self.client_id = ctx.cfg.get("spotify", {}).get("client_id", "").strip()
        self.path = ctx.data_dir / "spotify.json"
        self.market = ctx.cfg.get("spotify", {}).get("ulke", "TR")

    @property
    def ready(self) -> bool:
        return bool(self.client_id) and self.path.exists()

    def _tokens(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, tok: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(tok), encoding="utf-8")
        self.path.chmod(0o600)

    def has_scope(self, scope: str) -> bool:
        try:
            return scope in self._tokens().get("scope", "").split()
        except Exception:
            return False

    def exchange(self, form: dict) -> dict:
        req = urllib.request.Request(TOKEN_URL, data=urllib.parse.urlencode(form).encode(),
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=8) as r:
            tok = json.loads(r.read())
        tok["expires_at"] = time.time() + tok.get("expires_in", 3600) - 60
        return tok

    def access_token(self) -> str:
        tok = self._tokens()
        if time.time() >= tok.get("expires_at", 0):
            new = self.exchange({"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                 "client_id": self.client_id})
            new.setdefault("refresh_token", tok["refresh_token"])
            new.setdefault("scope", tok.get("scope", ""))
            if "user_id" in tok:
                new.setdefault("user_id", tok["user_id"])
            self._save(new)
            tok = new
        return tok["access_token"]

    def request(self, method: str, path: str, params: dict | None = None, body: dict | None = None):
        url = f"{API}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
        data = json.dumps(body).encode() if body is not None else (b"" if method in ("PUT", "POST") else None)
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.access_token()}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read()).get("error", {}).get("message", "")
            except Exception:
                msg = ""
            raise SpotifyError(e.code, msg) from None
        return json.loads(raw) if raw else None

    def get(self, path: str, **params):
        return self.request("GET", path, params)

    # ---- okuma
    def user_id(self) -> str:
        tok = self._tokens()
        if not tok.get("user_id"):
            tok["user_id"] = self.get("/me")["id"]
            self._save(tok)
        return tok["user_id"]

    def my_playlists(self) -> list[dict]:
        items, offset = [], 0
        while offset < 500:
            page = self.get("/me/playlists", limit=50, offset=offset)
            items += [p for p in page.get("items") or [] if p]
            if not page.get("next"):
                break
            offset += 50
        return items

    def search(self, query: str, kind: str) -> dict | None:
        # market=from_token ek izin istiyor; ülke ayardan (varsayılan TR) → sadece çalınabilen sonuçlar gelir
        res = self.get("/search", q=query, type=kind, limit=5, market=self.market)
        items = [x for x in (res.get(f"{kind}s") or {}).get("items") or [] if x]
        return items[0] if items else None

    def player(self) -> dict | None:
        return self.get("/me/player")

    # ---- çalma
    def device(self, launch: bool = True) -> str | None:
        """Bu bilgisayardaki Spotify'ın cihaz kimliği. Uygulama kapalıysa açar ve hazır olmasını bekler."""
        def find():
            devs = (self.get("/me/player/devices") or {}).get("devices") or []
            host = socket.gethostname().lower()
            for pick in (lambda d: d.get("is_active") and d.get("type") == "Computer",
                         lambda d: d.get("type") == "Computer" and host in d.get("name", "").lower(),
                         lambda d: d.get("type") == "Computer",
                         lambda d: d.get("is_active")):
                for d in devs:
                    if pick(d):
                        return d["id"]
            return None
        dev = find()
        if dev or not launch:
            return dev
        if not spotify_running():
            self.ctx.run(["spotify"], detach=True)
        for _ in range(24):              # ~12 sn
            time.sleep(0.5)
            dev = find()
            if dev:
                return dev
        return None

    def play(self, device: str, context_uri: str | None = None, uris: list[str] | None = None,
             offset_uri: str | None = None):
        body: dict = {}
        if context_uri:
            body["context_uri"] = context_uri
            if offset_uri:
                body["offset"] = {"uri": offset_uri}
        if uris:
            body["uris"] = uris
        self.request("PUT", "/me/player/play", {"device_id": device}, body)

    def shuffle(self, device: str, on: bool):
        self.request("PUT", "/me/player/shuffle", {"state": "true" if on else "false", "device_id": device})


# ------------------------------------------------------------------ eşleştirme
_FILLER = re.compile(r"\b(çalma listesi(ni|m|mi)?|playlist(i|im|imi)?|liste(si|sini|m|mi|yi)?|adlı|isimli|"
                     r"adında|olan|benim|spotify(da|'da)?|şarkı(sı|sını|yı)?)\b")


def clean_name(q: str) -> str:
    """'23 liste' → '23', 'spor playlistimi' → 'spor' (modelin eklediği dolgu sözcükleri atılır)."""
    t = q.replace("İ", "i").replace("I", "ı").lower()
    t = _FILLER.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip(" '\"") or q.strip().lower()


def best_playlist(name: str, playlists: list[dict]) -> dict | None:
    """Kullanıcının listeleri arasında ada en uygun olanı. Sıra: tam eşleşme → bütün kelime olarak geçen →
    içinde geçen (sayılar hariç: '23' asla '2023'e eşleşmez) → benzer yazım."""
    def norm(s):
        return re.sub(r"\s+", " ", s.replace("İ", "i").replace("I", "ı").lower()).strip()
    want = clean_name(name)
    names = [norm(p.get("name", "")) for p in playlists]
    for i, n in enumerate(names):
        if n == want:
            return playlists[i]
    word = re.compile(rf"(?<![\w]){re.escape(want)}(?![\w])")
    hits = [i for i, n in enumerate(names) if word.search(n)]
    if hits:
        return playlists[min(hits, key=lambda i: len(names[i]))]
    if not want.isdigit():
        hits = [i for i, n in enumerate(names) if want in n]
        if hits:
            return playlists[min(hits, key=lambda i: len(names[i]))]
        m = difflib.get_close_matches(want, names, n=1, cutoff=0.75)
        if m:
            return playlists[names.index(m[0])]
    return None


def _label(item: dict, kind: str) -> str:
    name = item.get("name", "")
    if kind in ("track", "album") and item.get("artists"):
        return f"{item['artists'][0]['name']}, {name}"
    return name


# ------------------------------------------------------------------ araç
def _q_spotify(ctx, a):
    kind = a.get("kind", "track")
    if kind == "liked":
        return "Spotify'da beğendiğiniz şarkıları açayım mı efendim?"
    return f"Spotify'da {a.get('query', '').strip()} {KINDS.get(kind, '')} açayım mı efendim?"


@tool("spotify_play",
      "Spotify'da şarkı, çalma listesi (playlist), albüm, sanatçı ya da beğenilen şarkıları ÇALAR. Kullanıcı YouTube "
      "demediyse şarkı/müzik/liste çalma isteklerinde bunu kullan. query'ye SADECE adı yaz (ör. '23 listesini aç' → "
      "query='23', kind='playlist'). Beğenilenler/liked songs → kind='liked'. Bir listenin İÇİNDEN belirli bir şarkı "
      "isteniyorsa ('beğenilenlerden X'i çal', 'bu listeden X'i çal'): kind='track', query=şarkı adı, "
      "in_list='beğenilenler' ya da 'bu' ya da liste adı. Karışık/rastgele sırayla → shuffle=true.",
      {"query": STR | {"description": "Sadece şarkı/liste/albüm/sanatçı adı. kind='liked' ise boş olabilir."},
       "kind": {"type": "string", "enum": list(KINDS)},
       "in_list": STR | {"description": "Şarkı bir listenin içinden çalınacaksa: 'beğenilenler', 'bu' ya da liste adı"},
       "shuffle": {"type": "boolean", "description": "Karışık çal"}},
      [], confirm_text=_q_spotify)
def spotify_play(ctx, query: str = "", kind: str = "track", in_list: str = "", shuffle: bool = False):
    kind = kind if kind in KINDS else "track"
    query, in_list = (query or "").strip(), (in_list or "").strip()
    if clean_name(query) in LIKED_WORDS and kind != "track":
        kind, query = "liked", ""
    if kind != "liked" and not query:
        return ToolResult("Ne çalayım efendim?", ok=False)

    api = SpotifyAPI(ctx)
    if not api.ready:
        if kind == "liked":
            open_uri(ctx, "spotify:collection:tracks")
            return ToolResult("Beğendiğiniz şarkıları açtım efendim, çalmayı başlatmanız gerekebilir.")
        open_uri(ctx, f"spotify:search:{urllib.parse.quote(query)}")
        return ToolResult(f"Spotify'da {query} için arama açtım efendim.", data={"mode": "search"})

    if ctx.dry_run:
        log.info("🧪 [kuru] spotify_play(%r, %s, in_list=%r, shuffle=%s)", query, kind, in_list, shuffle)
        return ToolResult(f"{query or 'Beğenilenler'} çalınıyor efendim.")

    try:
        return _play_with_api(ctx, api, query, kind, in_list, shuffle)
    except SpotifyError as e:
        log.warning("Spotify API hatası: %s", e)
        if e.status == 403 and not api.has_scope("user-modify-playback-state"):
            return ToolResult("Spotify'da çalmayı başlatma iznim yok efendim, bağlantıyı yenilememiz gerekiyor.",
                              ok=False)
        return ToolResult("Spotify bu isteği kabul etmedi efendim.", ok=False, data={"error": str(e)})
    except Exception as e:
        log.warning("Spotify'a ulaşılamadı: %s", e)
        return ToolResult("Spotify'a ulaşamadım efendim, internet bağlantısını kontrol eder misiniz?", ok=False)


def _play_with_api(ctx, api: SpotifyAPI, query: str, kind: str, in_list: str, shuffle: bool) -> ToolResult:
    liked_ctx = f"spotify:user:{api.user_id()}:collection"

    # 1) Neyi çalacağız: bağlam (liste/albüm/sanatçı/beğenilenler) ve/veya şarkı
    context, track, label = None, None, ""
    if kind == "liked":
        context, label = liked_ctx, "Beğendiğiniz şarkılar"
    elif kind == "playlist":
        item = best_playlist(query, api.my_playlists()) or api.search(clean_name(query), "playlist")
        if not item:
            return ToolResult(f"{clean_name(query)} adında bir çalma listesi bulamadım efendim.", ok=False)
        context, label = item["uri"], f"{item['name']} listesi"
    elif kind in ("album", "artist"):
        item = api.search(query, kind)
        if not item:
            return ToolResult(f"Spotify'da {query} diye bir {KINDS[kind]} bulamadım efendim.", ok=False)
        context, label = item["uri"], _label(item, kind)
    else:
        item = api.search(query, "track")
        if not item:
            return ToolResult(f"Spotify'da {query} diye bir şarkı bulamadım efendim.", ok=False)
        track, label = item["uri"], _label(item, "track")
        if in_list:                          # "beğenilenlerden / bu listeden X'i çal"
            il = clean_name(in_list)
            if il in LIKED_WORDS:
                context = liked_ctx
            elif il in CURRENT_WORDS:
                context = ((api.player() or {}).get("context") or {}).get("uri")
            else:
                pl = best_playlist(in_list, api.my_playlists())
                context = pl["uri"] if pl else None

    # 2) Cihaz (bu bilgisayardaki Spotify) ve çalma
    dev = api.device()
    if not dev:
        return ToolResult("Spotify uygulamasına bağlanamadım efendim, açık olduğundan emin misiniz?", ok=False)
    if shuffle:
        api.shuffle(dev, True)
    note = ""
    try:
        if track and context:
            api.play(dev, context_uri=context, offset_uri=track)
        elif track:
            api.play(dev, uris=[track])
        else:
            api.play(dev, context_uri=context)
    except SpotifyError as e:
        if not (track and context):
            raise
        log.info("şarkı listede yok (%s), tek başına çalınıyor", e)
        api.play(dev, uris=[track])
        note = " Listede bulamadım, tek başına çalıyorum."
    return ToolResult(f"{label} çalınıyor{', karışık sırayla' if shuffle else ''} efendim.{note}",
                      data={"context": context, "track": track})


# ------------------------------------------------------------------ Spotify'ın kendi sesi
def _spotify_sink_inputs() -> list[dict]:
    try:
        out = subprocess.run(["pactl", "-f", "json", "list", "sink-inputs"], capture_output=True, text=True,
                             timeout=3).stdout
        return [s for s in json.loads(out or "[]")
                if "spotify" in (s.get("properties", {}).get("application.name", "") +
                                 s.get("properties", {}).get("application.process.binary", "")).lower()]
    except Exception:
        return []


def _q_pvol(ctx, a):
    if a.get("percent") is not None:
        return f"Spotify'ın sesini yüzde {a['percent']} yapayım mı efendim?"
    return {"up": "Spotify'ın sesini biraz açayım mı efendim?", "down": "Spotify'ın sesini biraz kısayım mı efendim?"
            }.get(a.get("change"), "Spotify'ın sesini ayarlayayım mı efendim?")


@tool("player_volume",
      "SADECE Spotify'ın KENDİ ses seviyesini ayarlar. Yalnızca kullanıcı cümlede açıkça 'Spotify' ya da 'müziğin sesi' "
      "derse kullan; sadece 'sesi aç/kıs/yüzde 30 yap' denirse set_volume kullan. "
      "'orta düzey/orta seviye' → percent=50, 'kısık' → percent=30, 'yüksek' → percent=80.",
      {"percent": INT | {"minimum": 0, "maximum": 100}, "change": {"type": "string", "enum": ["up", "down"]}},
      [], confirm_text=_q_pvol)
def player_volume(ctx, percent: int | None = None, change: str | None = None):
    if percent is None and change not in ("up", "down"):
        return ToolResult("Spotify'ın sesini kaçta yapayım efendim?", ok=False)
    inputs = _spotify_sink_inputs()
    if not inputs:
        return ToolResult("Spotify şu an ses çalmıyor efendim.", ok=False)
    vol = f"{int(percent)}%" if percent is not None else ("+10%" if change == "up" else "-10%")
    for s in inputs:
        ctx.run(["pactl", "set-sink-input-volume", str(s["index"]), vol], detach=False, timeout=3)
    if percent is not None:
        return ToolResult(f"Spotify'ın sesi yüzde {int(percent)} oldu efendim.")
    return ToolResult("Spotify'ın sesini biraz açtım efendim." if change == "up" else "Spotify'ın sesini biraz kıstım efendim.")


# ------------------------------------------------------------------ bir kerelik giriş (PKCE)
def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def auth_url(client_id: str, challenge: str, state: str) -> str:
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code", "redirect_uri": REDIRECT, "scope": SCOPES,
        "code_challenge_method": "S256", "code_challenge": challenge, "state": state})
