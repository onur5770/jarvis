"""Kalıcı hafıza: "şunu hatırla: ..." → data/hafiza.json. Bilgiler her konuşmada LLM'e verilir.

Dosya insan tarafından okunabilir; elle de düzenlenebilir.
"""

import datetime as dt
import difflib
import json
import logging
import re
from pathlib import Path

from . import STR, ToolResult, tool

log = logging.getLogger(__name__)


class Memory:
    def __init__(self, path: Path, dry_run: bool = False):
        self.path, self.dry_run = path, dry_run
        self.facts: list[dict] = []
        if path.exists():
            try:
                self.facts = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                log.warning("hafıza dosyası okunamadı")

    def _save(self):
        if self.dry_run:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.facts, ensure_ascii=False, indent=1), encoding="utf-8")

    def add(self, fact: str):
        fact = fact.strip().rstrip(".")
        if any(difflib.SequenceMatcher(None, fact.lower(), f["fact"].lower()).ratio() > 0.9 for f in self.facts):
            return False
        self.facts.append({"fact": fact, "tarih": f"{dt.date.today()}"})
        self._save()
        return True

    def remove(self, query: str) -> str | None:
        if not self.facts:
            return None
        q = query.lower()
        scored = [(difflib.SequenceMatcher(None, q, f["fact"].lower()).ratio() + (0.5 if q in f["fact"].lower() else 0), i)
                  for i, f in enumerate(self.facts)]
        score, i = max(scored)
        if score < 0.45:
            return None
        removed = self.facts.pop(i)["fact"]
        self._save()
        return removed

    def remove_exact(self, fact: str) -> bool:
        """Arayüzden silme: sadece birebir aynı kayıt silinir (tahmin yok)."""
        for i, f in enumerate(self.facts):
            if f["fact"] == fact:
                self.facts.pop(i)
                self._save()
                return True
        return False

    def prompt_block(self) -> str:
        if not self.facts:
            return "Henüz kayıtlı bir bilgi yok."
        return "\n".join(f"- {f['fact']}" for f in self.facts[-40:])


def _mem(ctx) -> Memory:
    if ctx.memory is None:
        ctx.memory = Memory(ctx.data_dir / "hafiza.json", ctx.dry_run)
    return ctx.memory


def _plain(fact: str) -> str:
    return re.sub(r"^Kullanıcı şunu söyledi:\s*", "", fact or "").strip().rstrip(".")


@tool("remember", "Kullanıcı hakkında bir bilgiyi kalıcı hafızaya kaydeder. 'Şunu hatırla', 'aklında tut' ve "
      "'UNUTMA' (= hatırla) dendiğinde bunu kullan.",
      {"fact": STR | {"description": "Kullanıcının söylediği bilgi; 'Kullanıcı' diye başlayan, "
                                     "'benim/-im' yerine 'onun/-i' kullanılan üçüncü şahıs cümlesi"}},
      ["fact"], confirm_text=lambda c, a: f"Şunu aklımda tutayım mı efendim: {_plain(a.get('fact', ''))}")
def remember(ctx, fact: str):
    added = _mem(ctx).add(fact)
    return ToolResult("Aklımda tutacağım efendim." if added else "Bunu zaten biliyordum efendim.")


@tool("forget", "Kalıcı hafızadan bir bilgiyi SİLER. Sadece kullanıcı açıkça 'unut', 'sil', 'hafızandan çıkar' "
      "derse kullan. DİKKAT: 'unutma' silme değil hatırla demektir, onun için remember kullan.",
      {"fact": STR}, ["fact"], confirm=True,
      confirm_text=lambda c, a: f"{_plain(a.get('fact', 'Bu bilgi'))} bilgisini hafızamdan sileceğim. Onaylıyor musunuz efendim?")
def forget(ctx, fact: str):
    removed = _mem(ctx).remove(fact)
    if not removed:
        return ToolResult("Hafızamda öyle bir bilgi bulamadım efendim.", ok=False)
    return ToolResult("Unuttum efendim.", data={"silinen": removed})


@tool("list_memories", "Kalıcı hafızada kullanıcı hakkında neler bilindiğini söyler.", readonly=True)
def list_memories(ctx):
    facts = _mem(ctx).facts
    if not facts:
        return ToolResult("Henüz hakkınızda kaydettiğim bir bilgi yok efendim.")
    return ToolResult(f"{len(facts)} şey biliyorum efendim: " + ". ".join(f["fact"] for f in facts[-6:]) + ".")
