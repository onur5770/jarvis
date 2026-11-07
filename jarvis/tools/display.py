"""Ekran parlaklığı: GNOME'un kendi parlaklık ayarı (D-Bus, sudo gerekmez)."""

import re
import subprocess

from . import INT, ToolResult, tool

_GSD = ["gdbus", "call", "--session", "--dest", "org.gnome.SettingsDaemon.Power",
        "--object-path", "/org/gnome/SettingsDaemon/Power"]


def get_brightness() -> int | None:
    try:
        out = subprocess.run(_GSD + ["--method", "org.freedesktop.DBus.Properties.Get",
                                     "org.gnome.SettingsDaemon.Power.Screen", "Brightness"],
                             capture_output=True, text=True, timeout=3).stdout
        m = re.search(r"(-?\d+)", out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def _q(ctx, a):
    if a.get("percent") is not None:
        return f"Ekran parlaklığını yüzde {a['percent']} yapayım mı efendim?"
    return "Ekranı biraz aydınlatayım mı efendim?" if a.get("change") == "up" else "Ekranı biraz karartayım mı efendim?"


@tool("set_brightness",
      "EKRAN PARLAKLIĞINI ayarlar (ses değil!). 'Parlaklığı artır/azalt/fulle/yüzde 50 yap', 'ekranı karart/aydınlat'. "
      "fulle/sonuna kadar/maksimum → percent=100.",
      {"percent": INT | {"minimum": 1, "maximum": 100}, "change": {"type": "string", "enum": ["up", "down"]}},
      [], confirm_text=_q)
def set_brightness(ctx, percent: int | None = None, change: str | None = None):
    cur = get_brightness()
    if cur is None or cur < 0:
        return ToolResult("Bu ekranın parlaklığını ayarlayamıyorum efendim.", ok=False)
    if percent is not None:
        target = max(1, min(100, int(percent)))
    elif change in ("up", "down"):
        target = max(1, min(100, cur + (15 if change == "up" else -15)))
    else:
        return ToolResult(f"Parlaklık şu an yüzde {cur} efendim. Kaç yapayım?", ok=False)
    ctx.run(_GSD + ["--method", "org.freedesktop.DBus.Properties.Set", "org.gnome.SettingsDaemon.Power.Screen",
                    "Brightness", f"<int32 {target}>"], detach=False, timeout=3)
    return ToolResult(f"Ekran parlaklığı yüzde {target} oldu efendim.")
