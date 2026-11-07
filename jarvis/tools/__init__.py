"""Araç sistemi.

Her araç bir Python fonksiyonudur ve @tool ile kaydedilir:

    @tool("open_url", "Tarayıcıda bir web sitesi açar.", {"url": STR}, required=["url"], confirm=False)
    def open_url(ctx, url): ...
        return ToolResult(say="YouTube'u açtım efendim.")

- açıklama  → LLM hangi aracı seçeceğine buna bakarak karar verir
- confirm   → True ise Jarvis önce sesli onay ister (silme, kapatma gibi riskli işler)
- say       → kullanıcıya söylenecek hazır Türkçe cümle (LLM'e ikinci kez gidilmez → hızlı, uydurmasız)

Kod yazmadan araç eklemek için: proje kökündeki komutlar.yaml (bkz. custom.py).
Kuru çalıştırma (ctx.dry_run): araç ne yapacağını loglar ama gerçekte yapmaz.
"""

import importlib
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

STR = {"type": "string"}
INT = {"type": "integer"}


@dataclass
class ToolResult:
    say: str                    # Jarvis'in söyleyeceği cümle
    ok: bool = True
    data: dict = field(default_factory=dict)   # LLM geçmişine eklenecek ek bilgi


@dataclass
class Tool:
    name: str
    description: str
    params: dict
    required: list
    confirm: bool
    fn: Callable
    confirm_text: Callable | None = None   # onay sorusu üreten fonksiyon (ctx, args → cümle)
    source: str = "builtin"
    readonly: bool = False                 # sadece bilgi okur, hiçbir şeyi değiştirmez

    def schema(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description,
            "parameters": {"type": "object", "properties": self.params, "required": self.required}}}


@dataclass
class Context:
    cfg: dict
    root: Path
    data_dir: Path
    dry_run: bool = False
    announce: Callable[[str], None] = lambda text: None   # hatırlatıcılar için: Jarvis'e sesli duyuru yaptır
    memory: object = None
    reminders: object = None

    def run(self, cmd: list[str], detach: bool = True, timeout: float = 10) -> subprocess.CompletedProcess | None:
        """Komut çalıştırır (kuru modda sadece loglar). detach=True → arka planda başlat, bekleme."""
        if self.dry_run:
            log.info("🧪 [kuru] %s", " ".join(cmd))
            return None
        log.info("▶ %s", " ".join(cmd))
        if detach:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, start_new_session=True)
            return None
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


_BUILTINS: list[Tool] = []


def tool(name, description, params=None, required=None, confirm=False, confirm_text=None, readonly=False):
    def deco(fn):
        _BUILTINS.append(Tool(name, description, params or {}, required or [], confirm, fn, confirm_text,
                              readonly=readonly))
        return fn
    return deco


BUILTIN_MODULES = ["web", "desktop", "media", "system", "reminders", "notes", "memory", "claude_usage", "weather", "spotify", "messaging", "display", "knowledge"]


class Registry:
    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.tools: dict[str, Tool] = {}
        self.reload()

    def reload(self) -> int:
        """Yerleşik araçları ve komutlar.yaml'ı (yeniden) yükler. Araç sayısını döndürür."""
        for m in BUILTIN_MODULES:
            importlib.import_module(f"{__name__}.{m}")
        self.tools = {t.name: t for t in _BUILTINS}
        from .custom import load_custom
        for t in load_custom(self.ctx.root / "komutlar.yaml"):
            if t.name in self.tools:
                log.warning("komutlar.yaml: '%s' yerleşik bir araçla aynı adda, atlandı", t.name)
                continue
            self.tools[t.name] = t
        log.info("%d araç yüklendi (%d özel)", len(self.tools),
                 sum(t.source == "custom" for t in self.tools.values()))
        return len(self.tools)

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self.tools.values()]

    def needs_confirm(self, name: str) -> bool:
        """onay_modu = "hepsi" → bilgi okuma dışındaki HER işlem onaylı; "riskli" → sadece riskliler."""
        t = self.tools.get(name)
        if t is None:
            return False
        if self.ctx.cfg.get("tools", {}).get("onay_modu", "hepsi") == "hepsi":
            return not t.readonly
        return t.confirm

    def confirm_question(self, name: str, args: dict) -> str:
        """Jarvis'in NE ANLADIĞINI açıkça söyleyen onay sorusu."""
        t = self.tools[name]
        if t.confirm_text:
            try:
                return t.confirm_text(self.ctx, args or {})
            except Exception:
                log.exception("onay sorusu üretilemedi: %s", name)
        return f"{t.description.rstrip('.')}. Yapayım mı efendim?"

    def run(self, name: str, args: dict) -> ToolResult:
        t = self.tools.get(name)
        if t is None:
            return ToolResult("Bu işlemi yapacak bir aracım yok efendim.", ok=False)
        try:
            return t.fn(self.ctx, **(args or {}))
        except TypeError as e:
            log.warning("araç %s yanlış parametre: %s (%s)", name, args, e)
            return ToolResult("Komutu tam anlayamadım efendim, tekrar söyler misiniz?", ok=False)
        except Exception as e:
            log.exception("araç %s hata verdi", name)
            return ToolResult("Maalesef bunu yaparken bir sorun çıktı efendim.", ok=False, data={"hata": str(e)})
