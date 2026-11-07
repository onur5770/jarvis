"""Aşama 1 — LLM araç çağırma testi.

Türkçe komutları her aday modele verir; doğru aracı doğru parametreyle
seçip seçmediğini ve gecikmeyi ölçer.

Kullanım:  .venv/bin/python bench/llm_tools_bench.py qwen3.5:4b gemma4:e2b ...
"""

import json
import subprocess
import sys
import time

import ollama

SYSTEM = """Sen Jarvis'sin: kullanıcının bilgisayarında çalışan, Türkçe konuşan bir sesli asistan.
Kibar, kısa ve esprili cevap verirsin, kullanıcıya 'efendim' diye hitap edersin.

KURALLAR:
1. Kullanıcı bilgisayarda bir işlem isterse (açmak, aramak, durdurmak, ayarlamak, hatırlatmak, not almak, kilitlemek, hatırlamak...) MUTLAKA ilgili aracı çağır.
2. Bilgisayarın durumu hakkındaki sorularda (pil, RAM, işlemci, disk, internet) bilgiyi UYDURMA, system_info aracını çağır.
3. Bir aracı çağırmadan asla "yaptım", "açıyorum", "durdurdum" deme. Araç yoksa yapamayacağını söyle.
4. "Şunu hatırla" → remember. "Not al" → take_note.
5. Sadece sohbet ya da genel bilgi sorusuysa araç çağırmadan cevap ver.
6. Cevapların sesli okunacak: en fazla iki cümle, emoji ve markdown kullanma.

Örnekler:
"müziği kapat" → media_control(action="pause")
"YouTube'da kedi videoları aç" → web_search(query="kedi videoları", site="youtube")
"bilgisayar ne kadar dolu" → system_info(kind="disk")"""


def tool(name, desc, props=None, required=None):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": props or {},
                "required": required or [],
            },
        },
    }


S = {"type": "string"}
TOOLS = [
    tool("open_url", "Tarayıcıda bir web sitesi açar.", {"url": S}, ["url"]),
    tool("web_search", "Google veya YouTube'da arama yapar.",
         {"query": S, "site": {"type": "string", "enum": ["google", "youtube"]}}, ["query"]),
    tool("open_project_with_claude", "Bir proje klasörünü terminalde açıp Claude Code başlatır.",
         {"project": {"type": "string", "description": "Projenin adı, ör. 'jarvis'"}}, ["project"]),
    tool("open_folder", "Dosya yöneticisinde bir klasör açar.", {"folder": S}, ["folder"]),
    tool("open_app", "Bir uygulamayı başlatır.", {"app": S}, ["app"]),
    tool("media_control", "Müzik/medya oynatmayı kontrol eder.",
         {"action": {"type": "string", "enum": ["play", "pause", "next", "previous"]}}, ["action"]),
    tool("set_volume", "Sistem ses seviyesini yüzde olarak ayarlar.",
         {"percent": {"type": "integer", "minimum": 0, "maximum": 100}}, ["percent"]),
    tool("set_reminder", "Belirli bir süre sonra hatırlatma kurar.",
         {"minutes": {"type": "integer"}, "text": S}, ["minutes", "text"]),
    tool("system_info", "Bilgisayarın durumunu söyler.",
         {"kind": {"type": "string", "enum": ["battery", "memory", "cpu", "disk", "network"]}}, ["kind"]),
    tool("screen", "Ekranla ilgili işlem yapar.",
         {"action": {"type": "string", "enum": ["screenshot", "lock"]}}, ["action"]),
    tool("take_note", "Kullanıcının söylediğini not olarak kaydeder.", {"text": S}, ["text"]),
    tool("claude_usage", "Kullanıcının Claude token kullanımını söyler.",
         {"period": {"type": "string", "enum": ["today", "week", "month"]}}, ["period"]),
    tool("remember", "Kullanıcı hakkında kalıcı bir bilgiyi hafızaya kaydeder.", {"fact": S}, ["fact"]),
]

# (komut, beklenen araç veya None, parametre kontrolü)
def low(x):
    return str(x).replace("İ", "i").replace("I", "ı").lower()

def has(key, *words):
    return lambda a: any(w in low(a.get(key, "")) for w in words)

def eq(key, val):
    return lambda a: str(a.get(key, "")).lower() == str(val).lower()

CASES = [
    ("YouTube'u aç", "open_url", has("url", "youtube")),
    ("GitHub sitesini açar mısın", "open_url", has("url", "github")),
    ("Google'da İstanbul hava durumunu ara", "web_search", has("query", "hava")),
    ("YouTube'da lofi müzik aç", "web_search", lambda a: "lofi" in str(a.get("query", "")).lower().replace("-", "")),
    ("Jarvis projesini aç ve Claude Code başlat", "open_project_with_claude", has("project", "jarvis")),
    ("alyanak projesinde claude'u aç", "open_project_with_claude", has("project", "alyanak")),
    ("İndirilenler klasörünü aç", "open_folder", has("folder", "indir", "download")),
    ("Spotify'ı başlat", "open_app", has("app", "spotify")),
    ("Müziği durdur", "media_control", eq("action", "pause")),
    ("Sonraki şarkıya geç", "media_control", eq("action", "next")),
    ("Sesi yüzde kırk yap", "set_volume", eq("percent", 40)),
    ("10 dakika sonra çayı hatırlat", "set_reminder", lambda a: str(a.get("minutes")) == "10" and "çay" in str(a.get("text", "")).lower()),
    ("Pilim yüzde kaç", "system_info", eq("kind", "battery")),
    ("RAM ne durumda", "system_info", eq("kind", "memory")),
    ("İnternet var mı", "system_info", eq("kind", "network")),
    ("Ekran görüntüsü al", "screen", eq("action", "screenshot")),
    ("Ekranı kilitle", "screen", eq("action", "lock")),
    ("Not al: yarın market alışverişi yapılacak", "take_note", has("text", "market")),
    ("Bugün ne kadar Claude token kullandım", "claude_usage", eq("period", "today")),
    ("Şunu hatırla: en sevdiğim proje jarvis", "remember", has("fact", "jarvis")),
    ("Nasılsın Jarvis", None, None),
    ("Türkiye'nin başkenti neresi", None, None),
    ("Bana kısa bir espri yap", None, None),
]


def vram_used():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True).stdout.strip()
    return int(out) if out.isdigit() else -1


def ps_info(model):
    """ollama ps çıktısından modelin GPU/CPU yüzdesini al."""
    out = subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith(model):
            return " ".join(line.split()[2:-3])
    return "?"


def run_model(model):
    print(f"\n=== {model} ===")
    opts = {"num_ctx": 4096, "temperature": 0.2}
    # Isınma (modeli VRAM'e yükle)
    t = time.perf_counter()
    ollama.chat(model=model, messages=[{"role": "user", "content": "merhaba"}], options=opts, think=False, keep_alive="10m")
    load_s = time.perf_counter() - t
    print(f"yükleme: {load_s:.1f}s | VRAM: {vram_used()} MiB | {ps_info(model)}")

    ok = 0
    lat = []
    for text, exp_tool, check in CASES:
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]
        t = time.perf_counter()
        try:
            r = ollama.chat(model=model, messages=msgs, tools=TOOLS, options=opts, think=False, keep_alive="10m")
        except Exception as e:  # think=False desteklenmezse
            r = ollama.chat(model=model, messages=msgs, tools=TOOLS, options=opts, keep_alive="10m")
        dt = time.perf_counter() - t
        lat.append(dt)
        calls = r.message.tool_calls or []
        got = calls[0].function.name if calls else None
        args = dict(calls[0].function.arguments) if calls else {}
        if exp_tool is None:
            good = got is None
        else:
            good = got == exp_tool and (check is None or check(args))
        ok += good
        detail = f"{got}({json.dumps(args, ensure_ascii=False)})" if got else repr((r.message.content or "").strip()[:70])
        print(f"{'✓' if good else '✗'} {dt:4.1f}s  {text:45s} → {detail}")

    lat.sort()
    print(f"SONUÇ {model}: {ok}/{len(CASES)} doğru | medyan {lat[len(lat)//2]:.2f}s | en kötü {lat[-1]:.2f}s")
    ollama.generate(model=model, prompt="", keep_alive=0)  # VRAM'i boşalt
    return model, ok, lat[len(lat) // 2]


if __name__ == "__main__":
    models = sys.argv[1:] or ["qwen3.5:4b", "qwen3:4b-instruct", "gemma4:e2b", "gemma4"]
    results = [run_model(m) for m in models]
    print("\n=== ÖZET ===")
    for m, ok, med in sorted(results, key=lambda x: (-x[1], x[2])):
        print(f"{m:22s} {ok:2d}/{len(CASES)}  medyan {med:.2f}s")
