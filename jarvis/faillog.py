"""Hata defteri: Jarvis'in yapamadığı / yanlış yaptığı işler sonradan düzeltilmek üzere kaydedilir.

Ne zaman yazılır:
  - Kullanıcı şikâyet ederse ("yapamadın", "olmadı", "yanlış açtın", "hata defterine yaz"...): bir önceki
    istek + Jarvis'in ne yaptığı + kullanıcının sözü
  - Bir araç başarısız olursa (kullanıcının "hayır" deyip iptal ettikleri hariç)
  - Jarvis araç çağırmadan "yapamıyorum / maalesef / erişimim yok" gibi bir cevap verirse

Nereye: Obsidian → Jarvis Notları/Hata Defteri.md (sadece sona ekleme yapılır, hiçbir şey silinmez).
Her kaydın sonunda "- [ ] düzeltildi" kutusu var; düzeltince işaretlenir.
"""

import datetime as dt
import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

# Jarvis'in "yapamadım" anlamına gelen cevapları (araç çağrılmadıysa)
_CANT = re.compile(r"\b(yapamıyorum|yapamam|yapamadım|maalesef|bunun için bir aracım|aracım yok|erişimim yok|"
                   r"elimde .{0,20}yok|desteklemiyorum|mümkün değil)\b", re.IGNORECASE)


@dataclass
class TurnRecord:
    """Bir isteğin özeti: kullanıcı ne dedi, Jarvis hangi araçları çağırdı, ne söyledi."""
    user: str
    tools: list[dict] = field(default_factory=list)    # {name, args, ok, say, cancelled}
    said: list[str] = field(default_factory=list)

    def failed_tools(self) -> list[dict]:
        return [t for t in self.tools if not t["ok"] and not t["cancelled"]]

    def said_cant(self) -> bool:
        return not self.tools and bool(_CANT.search(" ".join(self.said)))


def _fmt_args(args: dict) -> str:
    return ", ".join(f"{k}={v!r}" for k, v in args.items())


class FailLog:
    def __init__(self, notes_dir: str, dry_run: bool = False):
        self.path = Path(os.path.expanduser(notes_dir)) / "Hata Defteri.md"
        self.dry_run = dry_run

    def add(self, kind: str, rec: TurnRecord | None, note: str = "") -> Path | None:
        now = dt.datetime.now()
        lines = [f"## {now:%Y-%m-%d %H:%M} · {kind}"]
        if rec:
            lines.append(f"- **İstek:** {rec.user}")
            for t in rec.tools:
                mark = "iptal" if t["cancelled"] else ("✓" if t["ok"] else "✗")
                lines.append(f"- **Araç:** `{t['name']}({_fmt_args(t['args'])})` → {mark} {t['say']}")
            if not rec.tools:
                lines.append("- **Araç:** (çağrılmadı)")
            if rec.said:
                lines.append(f"- **Jarvis dedi:** {' '.join(rec.said)}")
        else:
            lines.append("- **İstek:** (önceki istek yok)")
        if note:
            lines.append(f"- **Kullanıcı:** {note}")
        lines.append("- [ ] düzeltildi")
        entry = "\n".join(lines) + "\n\n"
        if self.dry_run:
            log.info("🧪 [kuru] hata defterine yazılacaktı:\n%s", entry)
            return None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.path.exists()
        with open(self.path, "a", encoding="utf-8") as fh:        # sadece sona ekler
            if new:
                fh.write("---\ntags: [jarvis, hata]\n---\n# Jarvis Hata Defteri\n"
                         "Jarvis'in yapamadığı ya da yanlış yaptığı işler. Düzeltilince kutu işaretlenir.\n\n")
            fh.write(entry)
        log.info("📓 hata defterine yazıldı: %s", kind)
        return self.path
