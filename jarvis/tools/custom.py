"""komutlar.yaml: kod yazmadan araç ekleme.

Her girdi:
  ad          : aracın adı (harf, rakam, alt çizgi)
  açıklama    : ne yaptığı — Jarvis hangi cümlede bu aracı kullanacağına buna bakarak karar verir
  komut       : çalıştırılacak komut; {parametre} yer tutucuları cümleden doldurulur
  parametreler: (isteğe bağlı) yer tutucuların listesi, ör. [sorgu]
  onay        : (isteğe bağlı) yazılmazsa VARSAYILAN: onay ister. Zararsızsa: onay: false
  söyle       : (isteğe bağlı) işlem sonrası Jarvis'in söyleyeceği cümle
  kabuk       : (isteğe bağlı) true → komut bash ile çalışır (boru |, && vb. için). Parametreler güvenli tırnaklanır.
"""

import logging
import re
import shlex
from pathlib import Path

import yaml

from . import STR, Tool, ToolResult

log = logging.getLogger(__name__)
_NAME = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _make_fn(entry: dict):
    command, params, shell = entry["komut"], entry.get("parametreler") or [], bool(entry.get("kabuk"))
    say = entry.get("söyle") or "Tamam efendim."

    def fn(ctx, **kwargs):
        missing = [p for p in params if not str(kwargs.get(p, "")).strip()]
        if missing:
            return ToolResult("Bunun için biraz daha bilgi gerekiyor efendim.", ok=False)
        values = {p: str(kwargs[p]).strip() for p in params}
        if shell:
            cmd = ["bash", "-lc", command.format(**{k: shlex.quote(v) for k, v in values.items()})]
        else:
            # Önce böl, sonra doldur → parametre içindeki boşluk/özel karakter komutu bozamaz
            cmd = [tok.format(**values) for tok in shlex.split(command)]
        r = ctx.run(cmd, detach=False, timeout=30)
        if r is not None and r.returncode != 0:
            log.warning("özel komut %s hata: %s", entry["ad"], (r.stderr or "").strip()[:200])
            return ToolResult("Komut çalıştı ama bir hata verdi efendim.", ok=False)
        return ToolResult(say.format(**values))
    return fn


def load_custom(path: Path) -> list[Tool]:
    if not path.exists():
        return []
    try:
        entries = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    except yaml.YAMLError as e:
        log.error("komutlar.yaml okunamadı: %s", e)
        return []
    tools = []
    for e in entries:
        if not isinstance(e, dict) or not all(k in e for k in ("ad", "açıklama", "komut")):
            log.warning("komutlar.yaml: eksik alanlı girdi atlandı: %s", e)
            continue
        if not _NAME.match(str(e["ad"])):
            log.warning("komutlar.yaml: geçersiz ad: %s", e["ad"])
            continue
        params = e.get("parametreler") or []
        confirm = e.get("onay", True) is not False          # yazılmadıysa onay iste
        tools.append(Tool(
            name=e["ad"], description=e["açıklama"], params={p: STR for p in params}, required=list(params),
            confirm=confirm, fn=_make_fn(e), source="custom",
            confirm_text=(lambda c, a, d=e["açıklama"]: f"{d.rstrip('.')}. Onaylıyor musunuz efendim?")))
    return tools
