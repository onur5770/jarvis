"""Spotify bağlantısını bir kez kurar:  .venv/bin/python -m jarvis.tools.spotify_auth

Tarayıcıda Spotify giriş/izin sayfası açılır; izin verince Jarvis'in jetonu data/spotify.json'a
(sadece sizin okuyabileceğiniz şekilde) kaydedilir. Şifreniz Jarvis'e hiç gelmez.
"""

import http.server
import secrets
import subprocess
import sys
import urllib.parse
from types import SimpleNamespace

from .. import ROOT
from ..config import load
from .spotify import REDIRECT, SpotifyAPI, auth_url, pkce_pair


def main():
    cfg = load()
    api = SpotifyAPI(SimpleNamespace(cfg=cfg, data_dir=ROOT / "data"))
    if not api.client_id:
        sys.exit("config.toml → [spotify] client_id boş. Önce Spotify geliştirici sayfasından bir uygulama oluşturun.")
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(16)
    result = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            ok = q.get("state", [""])[0] == state and "code" in q
            result["code"] = q["code"][0] if ok else None
            result["error"] = q.get("error", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "Jarvis Spotify'a bağlandı. Bu sekmeyi kapatabilirsiniz." if ok else "Bağlantı kurulamadı."
            self.wfile.write(f"<h2 style='font-family:sans-serif'>{msg}</h2>".encode())

        def log_message(self, *a):
            pass

    host, port = urllib.parse.urlparse(REDIRECT).hostname, urllib.parse.urlparse(REDIRECT).port
    server = http.server.HTTPServer((host, port), Handler)
    url = auth_url(api.client_id, challenge, state)
    print("Tarayıcıda Spotify izin sayfası açılıyor. Açılmazsa bu adresi kopyalayın:\n", url, "\n")
    subprocess.Popen(["gio", "open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    server.timeout = 300
    server.handle_request()
    server.server_close()
    if not result.get("code"):
        sys.exit(f"İzin alınamadı ({result.get('error') or 'zaman aşımı'}).")
    tok = api.exchange({"grant_type": "authorization_code", "code": result["code"], "redirect_uri": REDIRECT,
                        "client_id": api.client_id, "code_verifier": verifier})
    api._save(tok)
    me = api.get("/me")
    print(f"Tamam: Spotify hesabı '{me.get('display_name') or me.get('id')}' bağlandı. Jarvis artık doğrudan çalabilir.")


if __name__ == "__main__":
    main()
