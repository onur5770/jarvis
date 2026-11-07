"""Sistem bilgisi: pil, bellek, işlemci, disk, internet, ekran kartı. Hepsi sadece okuma yapar."""

import glob
import shutil
import socket
import subprocess
import time
from pathlib import Path

from . import ToolResult, tool


def _read(p: str) -> str:
    try:
        return Path(p).read_text().strip()
    except OSError:
        return ""


def battery() -> str:
    bats = glob.glob("/sys/class/power_supply/BAT*")
    if not bats:
        return "Bu bilgisayarda pil bulunamadı efendim."
    cap = _read(f"{bats[0]}/capacity")
    status = _read(f"{bats[0]}/status")
    durum = {"Charging": "şarj oluyor", "Discharging": "şarj takılı değil", "Full": "dolu",
             "Not charging": "şarja takılı ama şarj olmuyor"}.get(status, "")
    return f"Pil yüzde {cap}" + (f", {durum}" if durum else "") + " efendim."


def memory() -> str:
    info = {}
    for line in _read("/proc/meminfo").splitlines():
        k, v = line.split(":", 1)
        info[k] = int(v.split()[0])  # kB
    total, avail = info["MemTotal"] / 2**20, info["MemAvailable"] / 2**20
    used_pct = round(100 * (1 - avail / total))
    return f"Belleğin yüzde {used_pct} kadarı kullanımda, {avail:.1f} gigabayt boş efendim."


def _cpu_times():
    v = [int(x) for x in _read("/proc/stat").splitlines()[0].split()[1:]]
    return sum(v), v[3] + v[4]


def cpu() -> str:
    t1, i1 = _cpu_times()
    time.sleep(0.3)
    t2, i2 = _cpu_times()
    pct = round(100 * (1 - (i2 - i1) / max(t2 - t1, 1)))
    temps = [int(_read(p)) / 1000 for p in glob.glob("/sys/class/thermal/thermal_zone*/temp") if _read(p).isdigit()]
    t = f", sıcaklık {round(max(temps))} derece" if temps else ""
    return f"İşlemci kullanımı yüzde {pct}{t} efendim."


def disk() -> str:
    u = shutil.disk_usage(Path.home())
    return f"Diskin yüzde {round(100 * u.used / u.total)} kadarı dolu, {u.free / 2**30:.0f} gigabayt boş yer var efendim."


def network() -> str:
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=1.5).close()
        online = True
    except OSError:
        online = False
    name = ""
    try:
        out = subprocess.run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"],
                             capture_output=True, text=True, timeout=2).stdout
        for line in out.splitlines():
            n, typ = line.rsplit(":", 1)
            if "wireless" in typ or "ethernet" in typ:
                name = n
                break
    except Exception:
        pass
    if online:
        return f"İnternet bağlantınız var efendim" + (f", {name} ağına bağlısınız." if name else ".")
    return "İnternet bağlantısı yok efendim" + (f", {name} ağına bağlı ama dışarı çıkılamıyor." if name else ".")


def gpu() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout
        util, used, total, temp = [x.strip() for x in out.split(",")]
        return (f"Ekran kartı yüzde {util} kullanımda, belleğinin {int(used) / 1024:.1f} / "
                f"{int(total) / 1024:.0f} gigabaytı dolu, sıcaklık {temp} derece efendim.")
    except Exception:
        return "Ekran kartı bilgisine ulaşamadım efendim."


KINDS = {"battery": battery, "memory": memory, "cpu": cpu, "disk": disk, "network": network, "gpu": gpu}


@tool("system_info", "Bilgisayarın durumunu söyler: pil, bellek (RAM), işlemci, disk, internet, ekran kartı.",
      {"kind": {"type": "string", "enum": list(KINDS)}}, ["kind"], readonly=True)
def system_info(ctx, kind: str):
    fn = KINDS.get(kind)
    if not fn:
        return ToolResult("Bu bilgiyi göremiyorum efendim.", ok=False)
    return ToolResult(fn())      # sadece okuma → kuru modda da gerçekten çalışır
