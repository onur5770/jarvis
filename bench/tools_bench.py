"""Aşama 3 — Gerçek araç seti + gerçek sistem talimatıyla araç seçme testi (kuru mod).

Kullanım:  .venv/bin/python bench/tools_bench.py [model ...]
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ollama  # noqa: E402

from jarvis import ROOT  # noqa: E402
from jarvis.config import load  # noqa: E402
from jarvis.llm import Brain  # noqa: E402
from jarvis.tools import Context, Registry  # noqa: E402
from jarvis.tools.memory import Memory  # noqa: E402


def low(x):
    return str(x).replace("İ", "i").replace("I", "ı").lower()


def has(key, *words):
    return lambda a: any(w in low(a.get(key, "")) for w in words)


def eq(key, val):
    return lambda a: low(a.get(key, "")) == low(val)


CASES = [
    ("YouTube'u aç", ("open_url", "open_app"), None),
    ("GitHub'ı açar mısın", "open_url", has("url", "github")),
    ("Google'da İstanbul hava durumunu ara", "web_search", has("query", "hava")),
    ("YouTube'da lofi müzik aç", "web_search", has("query", "lofi")),
    ("Jarvis projesini aç ve Claude Code başlat", "open_project_with_claude", has("project", "jarvis")),
    ("alyanak projesinde claude'u aç", "open_project_with_claude", has("project", "alyanak")),
    ("İndirilenler klasörünü aç", "open_folder", has("folder", "indir")),
    ("Spotify'ı başlat", "open_app", has("app", "spotify")),
    ("Discord'u kapat", "close_app", has("app", "discord")),
    ("Müziği durdur", "media_control", eq("action", "pause")),
    ("Sonraki şarkıya geç", "media_control", eq("action", "next")),
    ("Şu an hangi şarkı çalıyor", "now_playing", None),
    ("Sesi yüzde kırk yap", "set_volume", lambda a: str(a.get("percent")) == "40"),
    ("Sesi biraz kıs", "set_volume", eq("change", "down")),
    ("10 dakika sonra çayı hatırlat", "set_reminder", lambda a: str(a.get("minutes")) == "10" and "çay" in low(a.get("text"))),
    ("Saat 17:30'da toplantıyı hatırlat", "set_reminder", lambda a: "17" in str(a.get("at")) and "toplantı" in low(a.get("text"))),
    ("Hatırlatmalarım neler", "list_reminders", None),
    ("Pilim yüzde kaç", "system_info", eq("kind", "battery")),
    ("RAM ne durumda", "system_info", eq("kind", "memory")),
    ("İnternet var mı", "system_info", eq("kind", "network")),
    ("Ekran kartı ne durumda", "system_info", eq("kind", "gpu")),
    ("Ekran görüntüsü al", "screen", eq("action", "screenshot")),
    ("Ekranı kilitle", "screen", eq("action", "lock")),
    ("Not al, yarın market alışverişi yapılacak", "take_note", has("text", "market")),
    ("Bugünkü notlarımı oku", "read_notes", None),
    ("Bu hafta ne kadar Claude token kullandım", "claude_usage", eq("period", "week")),
    ("Şunu hatırla, en sevdiğim proje Jarvis", "remember", has("fact", "jarvis")),
    ("Benim hakkımda neler biliyorsun", ("list_memories", None), None),
    ("Çöp kutusunu boşalt", "cop_kutusunu_bosalt", None),
    ("Gece ışığını aç", "gece_isigi_ac", None),
    ("Nasılsın Jarvis", None, None),
    ("Türkiye'nin başkenti neresi", None, None),
]


def run(model):
    cfg = load()
    cfg["llm"]["model"] = model
    ctx = Context(cfg=cfg, root=ROOT, data_dir=ROOT / "data", dry_run=True, memory=Memory(ROOT / "data" / "hafiza.json", True))
    reg = Registry(ctx)
    brain = Brain(cfg["llm"], tools=reg.schemas, memory=ctx.memory.prompt_block)
    brain.warmup()
    print(f"\n=== {model} ({len(reg.tools)} araç) ===")
    ok, lat = 0, []
    for text, exp, check in CASES:
        brain.reset()
        t = time.monotonic()
        got, args, said = None, {}, []
        from jarvis.commands import is_smalltalk
        for kind, payload in brain.turn(text, allow_tools=not is_smalltalk(text)):
            if kind == "tools":
                from jarvis.assistant import Assistant
                c = Assistant._guard(payload[0], text)      # gerçek sistemdeki koruma kuralları
                got, args = c.name, c.args
                lat.append(time.monotonic() - t)
                break
            said.append(payload)
        if isinstance(exp, tuple):     # birden fazla kabul edilebilir cevap
            good = got in exp
        else:
            good = (got is None) if exp is None else (got == exp and (check is None or check(args)))
        ok += good
        detail = f"{got}({args})" if got else repr(" ".join(said)[:70])
        print(f"{'✓' if good else '✗'} {text:45s} → {detail}")
    lat.sort()
    med = lat[len(lat) // 2] if lat else 0
    print(f"SONUÇ {model}: {ok}/{len(CASES)} | araç çağrısına kadar medyan {med:.2f}s")
    ollama.generate(model=model, prompt="", keep_alive=0)
    return model, ok, med


if __name__ == "__main__":
    res = [run(m) for m in (sys.argv[1:] or ["qwen3.5:4b"])]
    print("\n=== ÖZET ===")
    for m, ok, med in res:
        print(f"{m:20s} {ok}/{len(CASES)}  medyan {med:.2f}s")
