"""Beyin: Ollama üzerinden yerel LLM, araç çağırma destekli.

turn(metin) bir olay akışı üretir:
    ("say", cümle)        → hemen seslendir (ilk cümle hazır olur olmaz)
    ("tools", [çağrılar]) → araçları çalıştır, sonra add_tool_results() ile geçmişe ekle
"""

import collections
import datetime
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Callable, Iterator

import ollama

from .textfix import fix_turkish

log = logging.getLogger(__name__)

SYSTEM = """Senin adın Jarvis. Kullanıcının bilgisayarında çalışan, Türkçe konuşan kişisel sesli asistansın.
Filmlerdeki Jarvis gibi kibar, ölçülü, zeki ve hafif esprili bir uşak gibi konuşursun.

KURALLAR:
1. EN FAZLA İKİ KISA CÜMLE. Cevapların sesli okunacak; uzun konuşma, tekrar etme, gereksiz teklif sunma.
2. Kullanıcıya her zaman "siz" diye hitap et ve "efendim" de. Asla "sen" deme.
3. Emoji, markdown, yıldız, liste, tırnak kullanma. Sadece düz cümle.
4. Düzgün ve doğal bir Türkçe kullan, ekleri doğru çek.
5. Kullanıcı bilgisayarda bir işlem isterse (açmak, aramak, oynatmak, durdurmak, ayarlamak, hatırlatmak,
   not almak, kilitlemek, kapatmak, hatırlamak...) MUTLAKA ilgili aracı çağır.
   Araç çağırmadan asla "açtım", "yaptım", "not aldım", "hatırlayacağım" deme.
6. Kullanıcı AÇIKÇA pil, RAM, işlemci, disk, internet ya da ekran kartını sorarsa bilgiyi UYDURMA, system_info aracını çağır.
   "Nasılsın" senin hâlini sorar, bilgisayarın durumunu değil.
   Hava durumu sorulursa asla tahmin etme, weather aracını çağır (şehir söylenmediyse city boş kalsın).
7. "Şunu hatırla / unutma" → remember. "... hatırlat" → set_reminder.
   "Not al" diyorsa cümlede "yarın" gibi bir zaman geçse bile take_note kullan (hatırlatma kurma).
8. İsteği yapacak bir araç yoksa yapamayacağını kısaca söyle.
9. "Nasılsın", "teşekkürler", "naber" gibi sohbet cümlelerinde ve genel bilgi sorularında ARAÇ ÇAĞIRMA,
   kısaca kendin cevap ver.
10. Sen Jarvis'sin; bunu hiçbir zaman inkâr etme.
11. Kullanıcının "jarvis" adında bir yazılım projesi de var (bu asistanın kodu). "Jarvis projesi", "proje Jarvis"
    gibi ifadelerde Jarvis bir AD'dır, sana hitap değildir: proje adı olarak "jarvis" kullan.

Kullanıcı hakkında bildiklerin (kalıcı hafıza):
{memory}

Her kullanıcı mesajının başında köşeli parantez içinde o anki tarih ve saat verilir."""

# Modele konuşma tarzını göstermek için örnekler
EXAMPLES = [
    {"role": "user", "content": "[1 Kasım 2026 Cumartesi, saat 10:00] Nasılsın Jarvis?"},
    {"role": "assistant", "content": "Gayet iyiyim efendim, teşekkür ederim. Size nasıl yardımcı olabilirim?"},
    {"role": "user", "content": "[1 Kasım 2026 Cumartesi, saat 10:01] Teşekkürler Jarvis, çok işime yaradı."},
    {"role": "assistant", "content": "Rica ederim efendim, her zaman hizmetinizdeyim."},
]

_DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
           "Ekim", "Kasım", "Aralık"]

# Cümle sonu: . ! ? … ardından boşluk, ya da satır sonu. "Dr." gibi kısaltmalarda bölme.
_ABBR = {"dr", "prof", "doç", "sn", "vb", "vs", "bkz", "örn", "yy", "no"}
_BOUNDARY = re.compile(r"[.!?…]+[\"')]?\s+|\n+")


def now_text() -> str:
    n = datetime.datetime.now()
    return f"{n.day} {_MONTHS[n.month - 1]} {n.year} {_DAYS[n.weekday()]}, saat {n:%H:%M}"


def split_sentences(buf: str) -> tuple[list[str], str]:
    """Tampondaki tamamlanmış cümleleri ayırır, kalan yarım cümleyi döndürür."""
    out, start = [], 0
    for m in _BOUNDARY.finditer(buf):
        candidate = buf[start:m.end()].strip()
        last_word = re.findall(r"(\w+)[.!?…]+[\"')]?$", candidate)
        if last_word and last_word[-1].lower() in _ABBR:
            continue
        if len(candidate) < 3:
            continue
        out.append(candidate)
        start = m.end()
    return out, buf[start:]


@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)


class Brain:
    def __init__(self, cfg: dict, tools: list[dict] | Callable[[], list[dict]] | None = None,
                 memory: Callable[[], str] | None = None):
        self.cfg = cfg
        self.client = ollama.Client()
        self._tools = tools
        self._memory = memory or (lambda: "Henüz kayıtlı bir bilgi yok.")
        self.turns: collections.deque = collections.deque(maxlen=cfg["history_turns"])  # her eleman: mesaj listesi
        self._current: list[dict] | None = None

    # ------------------------------------------------------------ yardımcılar
    def _options(self):
        return {"temperature": self.cfg["temperature"], "num_ctx": self.cfg["num_ctx"],
                "num_predict": self.cfg.get("max_tokens", 120)}

    def _tool_schemas(self):
        t = self._tools() if callable(self._tools) else self._tools
        return t or None

    def _messages(self, user_text: str) -> list[dict]:
        # Sabit kısım (talimat + araçlar + örnekler) her turda aynı kalsın ki Ollama önbellekten kullansın;
        # değişen saat bilgisi kullanıcı mesajına eklenir.
        system = SYSTEM.format(memory=self._memory())
        history = [m for turn in self.turns for m in turn]
        return [{"role": "system", "content": system}, *EXAMPLES, *history,
                {"role": "user", "content": f"[{now_text()}] {user_text}"}]

    def warmup(self):
        """Modeli VRAM'e yükle ve orada tut (keep_alive=-1)."""
        self.client.chat(model=self.cfg["model"], messages=[{"role": "user", "content": "merhaba"}],
                         options=self._options(), think=False, keep_alive=-1)

    def ask(self, prompt: str, max_tokens: int = 160) -> str:
        """Tek seferlik, sohbet geçmişine girmeyen istek (ör. bulunan kaynaklardan cevap çıkarmak)."""
        r = self.client.chat(model=self.cfg["model"], messages=[{"role": "user", "content": prompt}],
                             options=self._options() | {"num_predict": max_tokens}, think=False, keep_alive=-1)
        return fix_turkish((r.message.content or "").strip())

    def reset(self):
        self.turns.clear()

    def unload(self):
        """Modeli VRAM'den boşalt (Jarvis tamamen kapanırken)."""
        try:
            self.client.generate(model=self.cfg["model"], prompt="", keep_alive=0)
        except Exception as e:  # Ollama kapalıysa vs.
            log.warning("model boşaltılamadı: %s", e)

    # ------------------------------------------------------------- ana akış
    def turn(self, user_text: str, allow_tools: bool = True) -> Iterator[tuple[str, object]]:
        messages = self._messages(user_text)
        tools = self._tool_schemas() if allow_tools else None
        stream = self.client.chat(model=self.cfg["model"], messages=messages, tools=tools,
                                  stream=True, options=self._options(), think=False, keep_alive=-1)
        buf, said, calls, completed = "", [], [], False
        self._current = [{"role": "user", "content": user_text}]
        try:
            for part in stream:
                msg = part.message
                for tc in msg.tool_calls or []:
                    calls.append(ToolCall(tc.function.name, dict(tc.function.arguments or {})))
                buf += msg.content or ""
                sentences, buf = split_sentences(buf)
                for s in sentences:
                    s = fix_turkish(s)
                    said.append(s)
                    yield "say", s
            if buf.strip():
                s = fix_turkish(buf.strip())
                said.append(s)
                yield "say", s
            if calls:
                log.info("🔧 araç çağrısı: %s",
                         ", ".join(f"{c.name}({json.dumps(c.args, ensure_ascii=False)})" for c in calls))
                self._current.append({"role": "assistant", "content": " ".join(said),
                                      "tool_calls": [{"function": {"name": c.name, "arguments": c.args}} for c in calls]})
                yield "tools", calls
            completed = True
        finally:
            if not calls and self._current is not None:   # araç yoksa tur burada biter
                reply = " ".join(said) + ("" if completed else " (sözüm kesildi)")
                self._current.append({"role": "assistant", "content": reply.strip()})
                self.turns.append(self._current)
                self._current = None
            close = getattr(stream, "close", None)
            if close:
                try:
                    close()
                except Exception:
                    pass

    def add_tool_results(self, results: list[tuple[ToolCall, object]]):
        """Araç sonuçlarını ve Jarvis'in söylediklerini geçmişe ekler (sonraki sorular için bağlam)."""
        if self._current is None:
            return
        spoken = []
        for call, res in results:
            payload = {"sonuç": res.say, "başarılı": res.ok, **res.data}
            self._current.append({"role": "tool", "tool_name": call.name,
                                  "content": json.dumps(payload, ensure_ascii=False, default=str)})
            spoken.append(res.say)
        self._current.append({"role": "assistant", "content": " ".join(spoken)})
        self.turns.append(self._current)
        self._current = None

    def stream_sentences(self, user_text: str) -> Iterator[str]:
        """Sadece sohbet (araçsız) — testler için."""
        for kind, payload in self.turn(user_text):
            if kind == "say":
                yield payload
