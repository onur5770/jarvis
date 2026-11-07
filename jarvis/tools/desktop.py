"""Masaüstü: uygulama, klasör, Claude Code ile proje açma, ekran işlemleri, uygulama kapatma."""

import configparser
import difflib
import logging
import os
import re
import subprocess
import time
from pathlib import Path

from . import STR, ToolResult, tool

log = logging.getLogger(__name__)
HOME = Path.home()

# ---------------------------------------------------------------- yardımcılar

def _norm(s: str) -> str:
    s = s.replace("İ", "i").replace("I", "ı").lower()
    s = re.sub(r"['’].*$", "", s.strip())                  # "Spotify'ı" → "spotify"
    return re.sub(r"[^\wçğıöşü ]", " ", s).strip()


def _xdg(name: str) -> Path | None:
    try:
        p = subprocess.run(["xdg-user-dir", name], capture_output=True, text=True, timeout=2).stdout.strip()
        return Path(p) if p else None
    except Exception:
        return None


def _best(query: str, names: dict[str, object], cutoff: float = 0.72):
    """İsimler arasında en iyi eşleşme: tam → başlangıç → içerme → benzerlik."""
    q = _norm(query)
    if not q:
        return None
    if q in names:
        return names[q]
    starts = [k for k in names if k.startswith(q) or q.startswith(k)]
    if starts:
        return names[min(starts, key=len)]
    contains = [k for k in names if q in k]
    if contains:
        return names[min(contains, key=len)]
    m = difflib.get_close_matches(q, list(names), n=1, cutoff=cutoff)
    return names[m[0]] if m else None


# ------------------------------------------------------------ uygulamalar

_APP_DIRS = [Path("/usr/share/applications"), HOME / ".local/share/applications",
             Path("/var/lib/snapd/desktop/applications"), Path("/var/lib/flatpak/exports/share/applications"),
             HOME / ".local/share/flatpak/exports/share/applications"]
_apps_cache: tuple[float, dict] = (0.0, {})


def installed_apps() -> dict[str, dict]:
    """Görünür .desktop uygulamaları: normalize ad → {id, name, exec}."""
    global _apps_cache
    if time.time() - _apps_cache[0] < 600:
        return _apps_cache[1]
    apps = {}
    for d in _APP_DIRS:
        if not d.is_dir():
            continue
        for f in d.glob("*.desktop"):
            cp = configparser.RawConfigParser(strict=False, interpolation=None)
            try:
                cp.read(f, encoding="utf-8")
                e = cp["Desktop Entry"]
            except Exception:
                continue
            if e.get("NoDisplay", "false").lower() == "true" or e.get("Type") != "Application":
                continue
            info = {"id": f.stem, "name": e.get("Name[tr]") or e.get("Name", f.stem), "exec": e.get("Exec", "")}
            for key in {e.get("Name", ""), e.get("Name[tr]", ""), f.stem.split("_")[0], e.get("GenericName[tr]", "")}:
                if key:
                    apps.setdefault(_norm(key), info)
    _apps_cache = (time.time(), apps)
    return apps


APP_ALIASES = {"tarayıcı": "google chrome", "chrome": "google chrome", "terminal": "terminal", "uçbirim": "terminal",
               "dosyalar": "files", "dosya yöneticisi": "files", "vs code": "visual studio code", "vscode": "visual studio code",
               "hesap makinesi": "calculator", "ayarlar": "settings"}


def _q_open_app(ctx, a):
    app = a.get("app", "")
    info = _best(APP_ALIASES.get(_norm(app), app), installed_apps())
    if info:
        return f"{info['name']} uygulamasını açayım mı efendim?"
    from .web import SITES
    if _norm(app) in SITES:
        return f"{app} sitesini açayım mı efendim?"
    return None   # bulunamayacak → sormaya gerek yok, araç "bulamadım" der


@tool("open_app", "Bilgisayarda bir uygulamayı başlatır (ör. Spotify, Chrome, Discord, terminal).",
      {"app": STR | {"description": "Uygulamanın adı"}}, ["app"], confirm_text=_q_open_app)
def open_app(ctx, app: str):
    apps = installed_apps()
    q = APP_ALIASES.get(_norm(app), app)
    info = _best(q, apps)
    if not info:
        from .web import SITES, open_url
        if _norm(app) in SITES:                   # "YouTube'u aç" → uygulama değil, site
            return open_url(ctx, _norm(app))
        return ToolResult(f"{app} adında bir uygulama bulamadım efendim.", ok=False)
    ctx.run(["gtk-launch", info["id"]])
    return ToolResult(f"{info['name']} açılıyor efendim.", data={"app": info["name"]})


def _exec_binary(info: dict) -> str:
    cmd = [w for w in info["exec"].split() if not w.startswith("%") and "=" not in w]
    if not cmd:
        return ""
    if Path(cmd[0]).name in ("env", "flatpak") and len(cmd) > 1:
        cmd = cmd[1:]
    return Path(cmd[0]).name


def _close_question(ctx, args):
    info = _best(APP_ALIASES.get(_norm(args.get("app", "")), args.get("app", "")), installed_apps())
    return f"{info['name'] if info else args.get('app', 'Uygulama')} kapatılacak efendim, kaydedilmemiş işler kaybolabilir. Onaylıyor musunuz?"


@tool("close_app", "Açık bir uygulamayı kapatır.", {"app": STR}, ["app"], confirm=True, confirm_text=_close_question)
def close_app(ctx, app: str):
    info = _best(APP_ALIASES.get(_norm(app), app), installed_apps())
    binary = _exec_binary(info) if info else _norm(app).split()[0]
    if not binary:
        return ToolResult(f"{app} uygulamasını bulamadım efendim.", ok=False)
    if not ctx.dry_run and subprocess.run(["pgrep", "-x", binary], capture_output=True).returncode != 0:
        return ToolResult(f"{info['name'] if info else app} zaten açık değil efendim.", ok=False)
    ctx.run(["pkill", "-TERM", "-x", binary], detach=False)
    return ToolResult(f"{info['name'] if info else app} kapatıldı efendim.")


# --------------------------------------------------------------- klasörler

def folder_aliases(cfg: dict) -> dict[str, Path]:
    aliases = {
        "ev": HOME, "ana klasör": HOME, "home": HOME,
        "indirilenler": _xdg("DOWNLOAD"), "indirmeler": _xdg("DOWNLOAD"), "downloads": _xdg("DOWNLOAD"),
        "masaüstü": _xdg("DESKTOP"), "belgeler": _xdg("DOCUMENTS"), "resimler": _xdg("PICTURES"),
        "müzik": _xdg("MUSIC"), "videolar": _xdg("VIDEOS"),
    }
    for k, v in cfg.get("tools", {}).get("folders", {}).items():   # config.toml [tools.folders]
        aliases[_norm(k)] = Path(os.path.expanduser(v))
    return {k: v for k, v in aliases.items() if v}


_SKIP = {"node_modules", "__pycache__", "venv", "site-packages", "snap", "go", "proc"}
_dirs_cache: tuple[float, dict] = (0.0, {})


def scan_dirs(max_depth: int = 3) -> dict[str, Path]:
    """Ev klasöründeki klasör adları (gizli ve gereksizler hariç, 10 dk önbellek)."""
    global _dirs_cache
    if time.time() - _dirs_cache[0] < 600:
        return _dirs_cache[1]
    found: dict[str, Path] = {}
    def walk(p: Path, depth: int):
        try:
            for c in p.iterdir():
                if c.name.startswith(".") or c.name in _SKIP or not c.is_dir() or c.is_symlink():
                    continue
                key = _norm(c.name.replace("_", " ").replace("-", " "))
                if key not in found or len(c.parts) < len(found[key].parts):   # sığ olan öncelikli
                    found[key] = c
                if depth < max_depth:
                    walk(c, depth + 1)
        except (PermissionError, OSError):
            pass
    walk(HOME, 1)
    _dirs_cache = (time.time(), found)
    return found


def resolve_folder(cfg: dict, name: str) -> Path | None:
    q = _norm(re.sub(r"\b(klasörü|klasörünü|klasör|projesi|projesini|proje|dizini)\b", "", name, flags=re.I))
    aliases = folder_aliases(cfg)
    if q in aliases:
        return aliases[q]
    return _best(q, scan_dirs()) or _best(q, aliases)


def _where(p: Path) -> str:
    """Klasörü konumuyla söyle ki yanlış eşleşme fark edilsin: 'Masaüstü içindeki alyanak'."""
    return p.name if p.parent == HOME or p == HOME else f"{p.parent.name} içindeki {p.name}"


def _q_open_folder(ctx, a):
    p = resolve_folder(ctx.cfg, a.get("folder", ""))
    return f"{_where(p)} klasörünü açayım mı efendim?" if p else None


def _q_claude(ctx, a):
    p = resolve_folder(ctx.cfg, a.get("project", ""))
    return f"{_where(p)} klasöründe Claude Code'u başlatayım mı efendim?" if p else None


@tool("open_folder", "Dosya yöneticisinde bir klasörü açar (ör. İndirilenler, Masaüstü, bir proje klasörü).",
      {"folder": STR}, ["folder"], confirm_text=_q_open_folder)
def open_folder(ctx, folder: str):
    p = resolve_folder(ctx.cfg, folder)
    if not p:
        return ToolResult(f"{folder} adında bir klasör bulamadım efendim.", ok=False)
    ctx.run(["gio", "open", str(p)])
    return ToolResult(f"{p.name} klasörünü açıyorum efendim.", data={"path": str(p)})


@tool("open_project_with_claude",
      "Bir proje klasörünü terminalde açar ve içinde Claude Code başlatır.",
      {"project": STR | {"description": "Projenin/klasörün adı, ör. 'jarvis'"}}, ["project"], confirm_text=_q_claude)
def open_project_with_claude(ctx, project: str):
    p = resolve_folder(ctx.cfg, project)
    if not p:
        return ToolResult(f"{project} adında bir proje klasörü bulamadım efendim.", ok=False)
    ctx.run(["gnome-terminal", f"--working-directory={p}", "--", "bash", "-lc", "claude; exec bash"])
    return ToolResult(f"{p.name} projesinde Claude Code başlatılıyor efendim.", data={"path": str(p)})


# ------------------------------------------------------------------- ekran

@tool("screen", "SADECE ekran görüntüsü (screenshot, ss) alır ya da ekranı KİLİTLER. Parlaklık için set_brightness kullan.",
      {"action": {"type": "string", "enum": ["screenshot", "lock"]}}, ["action"],
      confirm_text=lambda c, a: "Ekranı kilitleyeyim mi efendim?" if a.get("action") == "lock"
      else "Ekran görüntüsü alayım mı efendim?")
def screen(ctx, action: str):
    if action == "lock":
        ctx.run(["loginctl", "lock-session"])
        return ToolResult("Ekranı kilitliyorum efendim.")
    # Wayland'de GNOME, ekran görüntüsünü xdg-desktop-portal üzerinden izin veriyor
    ctx.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop",
             "--object-path", "/org/freedesktop/portal/desktop",
             "--method", "org.freedesktop.portal.Screenshot.Screenshot", "", "{'interactive': <false>}"],
            detach=False)
    return ToolResult("Ekran görüntüsü alındı efendim, Resimler klasörüne kaydedildi.")
