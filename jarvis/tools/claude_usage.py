"""Claude Code token kullanımı: ~/.claude/projects/*/*.jsonl kayıtlarını SADECE OKUR.

Her asistan mesajında usage (input, output, cache) bilgisi var. Aynı mesaj birden
fazla satırda tekrarlanabildiği için mesaj kimliğine göre tekilleştirilir.
Not: Abonelikteki kalan limit yüzdesi bu kayıtlarda yok; sadece kullanılan token söylenir.
"""

import datetime as dt
import json
from pathlib import Path

from . import ToolResult, tool

PERIODS = {"today": "Bugün", "week": "Son yedi günde", "month": "Son otuz günde"}


def _since(period: str, now: dt.datetime) -> dt.datetime:
    if period == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    return now - dt.timedelta(days=7 if period == "week" else 30)


def collect(root: Path, since: dt.datetime) -> dict:
    seen, tot = set(), {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "sessions": set()}
    since_ts = since.timestamp()
    for f in root.glob("*/*.jsonl"):
        if f.stat().st_mtime < since_ts:
            continue
        with open(f, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if '"usage"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if d.get("type") != "assistant":
                    continue
                msg = d.get("message") or {}
                key = msg.get("id") or d.get("requestId")
                ts = d.get("timestamp")
                if not key or key in seen or not ts:
                    continue
                t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
                if t < since:
                    continue
                seen.add(key)
                u = msg.get("usage") or {}
                tot["input"] += u.get("input_tokens", 0)
                tot["output"] += u.get("output_tokens", 0)
                tot["cache_read"] += u.get("cache_read_input_tokens", 0)
                tot["cache_write"] += u.get("cache_creation_input_tokens", 0)
                tot["sessions"].add(d.get("sessionId"))
    tot["messages"] = len(seen)
    tot["sessions"] = len(tot["sessions"] - {None})
    tot["total"] = tot["input"] + tot["output"] + tot["cache_read"] + tot["cache_write"]
    return tot


def human(n: int) -> str:
    """1234567 → '1,2 milyon', 45300 → '45 bin' (Türkçe okunuşa uygun)."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".replace(".", ",").replace(",0", "") + " milyon"
    if n >= 1000:
        return f"{round(n / 1000)} bin"
    return str(n)


@tool("claude_usage", "Kullanıcının Claude Code token kullanımını söyler (bugün, son hafta, son ay).",
      {"period": {"type": "string", "enum": list(PERIODS)}}, readonly=True)
def claude_usage(ctx, period: str = "today"):
    period = period if period in PERIODS else "today"
    root = Path.home() / ".claude" / "projects"
    if not root.is_dir():
        return ToolResult("Claude Code kayıtlarını bulamadım efendim.", ok=False)
    t = collect(root, _since(period, dt.datetime.now()))
    if not t["messages"]:
        return ToolResult(f"{PERIODS[period]} Claude Code'u hiç kullanmamışsınız efendim.")
    return ToolResult(
        f"{PERIODS[period]} {t['sessions']} oturumda toplam {human(t['total'])} token kullandınız efendim, "
        f"bunun {human(t['output'])} kadarı Claude'un yazdığı çıktı.",
        data={k: v for k, v in t.items()})
