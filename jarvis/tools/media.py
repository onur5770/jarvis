"""Medya ve ses: müzik kontrolü (playerctl / MPRIS) ve ses seviyesi (wpctl)."""

import re
import subprocess

from . import INT, ToolResult, tool

_ACTIONS = {
    "play": ("play", "Müziği devam ettiriyorum efendim."),
    "pause": ("pause", "Müziği durdurdum efendim."),
    "toggle": ("play-pause", "Tamam efendim."),
    "next": ("next", "Sıradaki şarkıya geçiyorum efendim."),
    "previous": ("previous", "Önceki şarkıya dönüyorum efendim."),
}


def _now_playing() -> str:
    try:
        out = subprocess.run(["playerctl", "metadata", "--format", "{{artist}} - {{title}}"],
                             capture_output=True, text=True, timeout=2).stdout.strip()
        return out if out and out != "-" else ""
    except Exception:
        return ""


_Q_MEDIA = {"play": "Müziği devam ettireyim mi efendim?", "pause": "Müziği durdurayım mı efendim?",
            "toggle": "Müziği durdurup başlatayım mı efendim?", "next": "Sıradaki şarkıya geçeyim mi efendim?",
            "previous": "Önceki şarkıya döneyim mi efendim?"}
_Q_VOL = {"up": "Sesi biraz açayım mı efendim?", "down": "Sesi biraz kısayım mı efendim?",
          "mute": "Sesi tamamen kapatayım mı efendim?", "unmute": "Sesi geri açayım mı efendim?"}


@tool("media_control", "ZATEN AÇIK olan müzik/video oynatıcıyı kontrol eder: devam et, durdur, sonraki, önceki. "
      "Yeni bir şarkı, liste ya da video açmak ya da bir listenin içinden şarkı seçmek için KULLANMA "
      "(onlar için spotify_play ya da web_search).",
      {"action": {"type": "string", "enum": list(_ACTIONS)}}, ["action"],
      confirm_text=lambda c, a: _Q_MEDIA.get(a.get("action"), "Bunu yapayım mı efendim?"))
def media_control(ctx, action: str):
    if action not in _ACTIONS:
        return ToolResult("Bunu anlayamadım efendim.", ok=False)
    cmd, say = _ACTIONS[action]
    if not ctx.dry_run and not subprocess.run(["playerctl", "-l"], capture_output=True, text=True).stdout.strip():
        return ToolResult("Şu an açık bir müzik ya da video oynatıcı yok efendim.", ok=False)
    ctx.run(["playerctl", cmd], detach=False)
    return ToolResult(say)


@tool("now_playing", "Şu an çalan şarkının adını söyler.", readonly=True)
def now_playing(ctx):
    np = _now_playing()
    return ToolResult(f"Şu an {np} çalıyor efendim." if np else "Şu an çalan bir şey yok efendim.")


def current_volume() -> int | None:
    try:
        out = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], capture_output=True, text=True,
                             timeout=2).stdout
        m = re.search(r"([\d.]+)", out)
        return round(float(m.group(1)) * 100) if m else None
    except Exception:
        return None


@tool("set_volume", "BİLGİSAYARIN genel ses seviyesini ayarlar: yüzde olarak, ya da biraz aç / biraz kıs / "
      "sessize al. Spotify'ın kendi sesi için player_volume kullan.",
      {"percent": INT | {"minimum": 0, "maximum": 100, "description": "Hedef yüzde (ör. 40)"},
       "change": {"type": "string", "enum": ["up", "down", "mute", "unmute"],
                  "description": "Yüzde verilmediyse: aç, kıs, sessize al, sesi geri aç"}},
      confirm_text=lambda c, a: f"Sesi yüzde {max(0, min(100, int(a['percent'])))} yapayım mı efendim?"
      if a.get("percent") is not None else _Q_VOL.get(a.get("change"), "Sesi ayarlayayım mı efendim?"))
def set_volume(ctx, percent: int | None = None, change: str | None = None):
    sink = "@DEFAULT_AUDIO_SINK@"
    if change in ("mute", "unmute"):
        ctx.run(["wpctl", "set-mute", sink, "1" if change == "mute" else "0"], detach=False)
        return ToolResult("Sesi kapattım efendim." if change == "mute" else "Sesi geri açtım efendim.")
    if percent is None:
        cur = current_volume() or 50
        percent = cur + 10 if change == "up" else cur - 10 if change == "down" else None
        if percent is None:
            return ToolResult("Sesi ne kadar yapayım efendim?", ok=False)
    percent = max(0, min(100, int(percent)))
    ctx.run(["wpctl", "set-mute", sink, "0"], detach=False)
    ctx.run(["wpctl", "set-volume", sink, f"{percent / 100:.2f}"], detach=False)
    return ToolResult(f"Ses yüzde {percent} oldu efendim.", data={"percent": percent})
