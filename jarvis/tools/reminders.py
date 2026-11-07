"""Hatırlatıcılar: "10 dakika sonra çayı hatırlat", "saat 17:00'de toplantıyı hatırlat".

Hatırlatıcılar data/hatirlaticilar.json'a kaydedilir (Jarvis kapanıp açılsa da kaybolmaz).
Zamanı gelince masaüstü bildirimi gösterilir ve Jarvis sesli söyler.
"""

import datetime as dt
import json
import logging
import re
import subprocess
import threading
import time
import uuid

from . import INT, STR, ToolResult, tool

log = logging.getLogger(__name__)


def parse_at(at: str, now: dt.datetime | None = None) -> dt.datetime | None:
    """'17:30', '17.30', '17' → bugün o saat (geçtiyse yarın)."""
    now = now or dt.datetime.now()
    m = re.match(r"^\s*(\d{1,2})(?:[:.](\d{2}))?\s*$", str(at))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if not (0 <= h < 24 and 0 <= mi < 60):
        return None
    t = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    return t if t > now else t + dt.timedelta(days=1)


def when_text(due: dt.datetime, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    mins = round((due - now).total_seconds() / 60)
    if mins < 60:
        return f"{max(mins, 1)} dakika sonra"
    day = "" if due.date() == now.date() else "yarın "
    return f"{day}saat {due:%H:%M}'de"


class Reminders:
    def __init__(self, ctx):
        self.ctx = ctx
        self.path = ctx.data_dir / "hatirlaticilar.json"
        self.items: list[dict] = []
        self._lock = threading.Lock()
        if self.path.exists():
            try:
                self.items = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                log.warning("hatırlatıcı dosyası okunamadı, sıfırdan başlanıyor")
        threading.Thread(target=self._loop, name="reminders", daemon=True).start()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")

    def add(self, due: dt.datetime, text: str) -> dict:
        item = {"id": uuid.uuid4().hex[:8], "due": due.timestamp(), "text": text}
        with self._lock:
            self.items.append(item)
            self.items.sort(key=lambda x: x["due"])
            if not self.ctx.dry_run:
                self._save()
        return item

    def pending(self) -> list[dict]:
        with self._lock:
            return list(self.items)

    def clear(self) -> int:
        with self._lock:
            n = len(self.items)
            self.items = []
            if not self.ctx.dry_run:
                self._save()
        return n

    def _loop(self):
        while True:
            time.sleep(1)
            now = time.time()
            with self._lock:
                due = [x for x in self.items if x["due"] <= now]
                if not due:
                    continue
                self.items = [x for x in self.items if x["due"] > now]
                if not self.ctx.dry_run:
                    self._save()
            for x in due:
                late = now - x["due"] > 120
                text = f"Efendim, {'kaçırdığınız bir ' if late else ''}hatırlatma: {x['text']}."
                log.info("⏰ %s", text)
                try:
                    subprocess.Popen(["notify-send", "-a", "Jarvis", "-i", "alarm", "Jarvis hatırlatma", x["text"]])
                except Exception:
                    pass
                self.ctx.announce(text)


def _mgr(ctx) -> Reminders:
    if getattr(ctx, "reminders", None) is None:
        ctx.reminders = Reminders(ctx)
    return ctx.reminders


def _due(a, now):
    if a.get("minutes"):
        return now + dt.timedelta(minutes=int(a["minutes"]))
    return parse_at(a["at"], now) if a.get("at") else None


def _q_reminder(ctx, a):
    now = dt.datetime.now()
    due = _due(a, now)
    if not due:
        return None
    return f"{when_text(due, now)} {a.get('text', '').strip().rstrip('.')} için hatırlatma kurayım mı efendim?"


@tool("set_reminder", "Hatırlatma kurar: belirli dakika sonra (minutes) ya da belirli bir saatte (at, ör. '17:30').",
      {"text": STR | {"description": "Neyin hatırlatılacağı, ör. 'çayı demle'"},
       "minutes": INT | {"description": "Kaç dakika sonra"},
       "at": STR | {"description": "Saat, 'SS:DD' biçiminde, ör. '17:30'"}}, ["text"], confirm_text=_q_reminder)
def set_reminder(ctx, text: str, minutes: int | None = None, at: str | None = None):
    now = dt.datetime.now()
    if minutes:
        due = now + dt.timedelta(minutes=int(minutes))
    elif at:
        due = parse_at(at, now)
        if not due:
            return ToolResult("Saati anlayamadım efendim, tekrar söyler misiniz?", ok=False)
    else:
        return ToolResult("Ne zaman hatırlatayım efendim?", ok=False)
    _mgr(ctx).add(due, text.strip().rstrip("."))
    return ToolResult(f"Tamam efendim, {when_text(due, now)} hatırlatacağım.", data={"due": due.isoformat()})


@tool("list_reminders", "Kurulu hatırlatmaları söyler.", readonly=True)
def list_reminders(ctx):
    items = _mgr(ctx).pending()
    if not items:
        return ToolResult("Kurulu bir hatırlatmanız yok efendim.")
    parts = [f"{when_text(dt.datetime.fromtimestamp(x['due']))} {x['text']}" for x in items[:5]]
    return ToolResult(f"{len(items)} hatırlatmanız var efendim: " + ", ".join(parts) + ".")


@tool("cancel_reminders", "Kurulu bütün hatırlatmaları iptal eder.", confirm=True,
      confirm_text=lambda c, a: "Bütün hatırlatmalarınız silinecek efendim. Onaylıyor musunuz?")
def cancel_reminders(ctx):
    n = _mgr(ctx).clear()
    return ToolResult(f"{n} hatırlatma iptal edildi efendim." if n else "Zaten kurulu hatırlatma yoktu efendim.")
