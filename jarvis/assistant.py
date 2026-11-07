"""Ana döngü: uyku → (hey jarvis) → dinle → anla → konuş/araç → takip → ... → uyku.

Durumlar:
  uyku   : sadece "hey jarvis" dinlenir (ve zamanı gelen hatırlatmalar söylenir)
  dinle  : uyandıktan sonra komut beklenir (start_timeout)
  takip  : cevaptan sonra "hey jarvis" demeden devam edilebilir (followup_timeout)

Söz kesme: Jarvis konuşurken "Jarvis" denirse susar; ardından söylenen komut
doğrudan işlenir ("Jarvis, dur, saat kaç?"), komut yoksa dinlemeye geçer.

Araçlar: LLM araç çağırırsa çalıştırılır; onay gerektirenlerde Jarvis önce sorar,
"evet" denmezse (hayır, sessizlik, anlaşılmayan cevap) iptal eder.

Arayüz (bus.py): durum ve konuşmalar D-Bus ile üst çubuğa/pencereye gider; oradan yazılı
komut, uyandır/uyut, onay cevabı ve görünüm modu gelir. Arayüz yoksa her şey aynen çalışır.
"""

import logging
import queue
import re
import time
from dataclasses import dataclass

import numpy as np

from . import ROOT, sounds, tts
from .audio import Mic, Player, follow_default_sink, node_exists
from .bargein import BargeIn
from .bus import Bus, NullBus
from .commands import (RELOAD, SHUTDOWN, SLEEP, is_complaint, is_correction, is_smalltalk, is_yes, mode_command,
                       system_command)
from .faillog import FailLog, TurnRecord
from .listen import Listener
from .llm import Brain, ToolCall
from .stt import STT
from .tools import Context, Registry, ToolResult
from .tools.memory import Memory
from .wake import WakeWord

log = logging.getLogger("jarvis")

INTERRUPTED = "interrupted"

# "Şunu hatırla, ...", "Jarvis aklında tut: ...", "Unutma, ..." → hafızaya sözün kendisi yazılır
_MODE_SAY = {"panel": "Küçük panele geçiyorum efendim.", "window": "Normal pencereye geçiyorum efendim.",
             "hud": "Tam ekran moduna geçiyorum efendim."}

_REMEMBER_PREFIX = re.compile(
    r"^\s*(jarvis[,\s]*)?(şunu\s+|bunu\s+)?(hatırla|aklında\s+tut|aklında\s+bulunsun|unutma(y[ıi]n(?:[ıi]z)?)?|kaydet)"
    r"[\s,:;.-]+(?P<rest>.+)$", re.IGNORECASE)


@dataclass
class Outcome:
    status: str | None = None   # None (normal), SLEEP, SHUTDOWN, INTERRUPTED
    command: str = ""           # söz kesilirken söylenen komut ("Jarvis, saat kaç?" → "saat kaç")


class Assistant:
    def __init__(self, cfg: dict, use_mic: bool = True, silent: bool = False, dry_run: bool = False,
                 mode: str = "voice", ui: bool = False):
        self.cfg, self.mode = cfg, mode
        t = time.perf_counter()
        # Arayüz bağlantısı en başta: Jarvis zaten açıksa modeller boşuna yüklenmeden çıkılır (AlreadyRunning)
        self.bus = Bus(ROOT / "data") if ui else NullBus()
        self.typed_voice = bool(cfg.get("arayuz", {}).get("yazili_cevap_sesli", True))
        a = cfg["audio"]
        ec_ok = node_exists(a.get("input_target", "")) and node_exists(a.get("output_target", ""))
        if not ec_ok:
            log.warning("yankı engelleme cihazları bulunamadı → varsayılan mikrofon/hoparlör, söz kesme kapalı")
        in_target = a.get("input_target", "") if ec_ok else ""
        out_target = a.get("output_target", "") if ec_ok else ""
        self.bargein_on = bool(cfg.get("bargein", {}).get("enabled")) and ec_ok and use_mic
        self._route = (lambda: follow_default_sink()) if (out_target and not silent) else (lambda: None)

        # Araçlar
        dry_run = dry_run or bool(cfg.get("tools", {}).get("dry_run"))
        self.announcements: queue.Queue[str] = queue.Queue()
        data_dir = ROOT / "data"
        self.ctx = Context(cfg=cfg, root=ROOT, data_dir=data_dir, dry_run=dry_run,
                           announce=self._announce, memory=Memory(data_dir / "hafiza.json", dry_run))
        self.registry = Registry(self.ctx)
        self.faillog = FailLog(cfg.get("tools", {}).get("notes_dir", "~/Masaüstü/Notlar/Jarvis Notları"), dry_run)
        self._last_turn: TurnRecord | None = None
        from .tools.reminders import _mgr
        _mgr(self.ctx)   # hatırlatıcı zamanlayıcısını başlat (kayıtlı olanlar dahil)

        log.info("ses motoru yükleniyor...")
        self.tts = tts.create(cfg)
        self.player = Player(self.tts.sample_rate, silent=silent, target=out_target)
        self.bus.on_stop = self.player.stop        # arayüzdeki "Durdur": ses anında kesilir
        self.bus.provider = self._ui_provide
        log.info("konuşma tanıma (Whisper) yükleniyor...")
        self.stt = STT(cfg["stt"]) if use_mic else None
        log.info("beyin (%s) yükleniyor...", cfg["llm"]["model"])
        self.brain = Brain(cfg["llm"], tools=self.registry.schemas, memory=self.ctx.memory.prompt_block)
        self.brain.warmup()
        self.ctx.ask_llm = self.brain.ask           # ask_web gibi araçlar bulduklarını özetlemek için
        self.mic = self.wake = self.listener = None
        if use_mic:
            self.mic = Mic(in_target)
            self.wake = WakeWord(cfg["wake"]["model"], cfg["wake"]["threshold"])
            self.listener = Listener(self.mic, cfg["listen"])
        log.info("hazır (%.1f sn) | söz kesme: %s | araçlar: %d%s", time.perf_counter() - t,
                 "açık" if self.bargein_on else "kapalı", len(self.registry.tools),
                 " | 🧪 KURU ÇALIŞTIRMA (araçlar gerçekte bir şey yapmaz)" if dry_run else "")

    # ------------------------------------------------------------ duyurular
    def _announce(self, text: str):
        """Hatırlatıcı gibi arka plan olayları: sesli modda ana döngü uygun anda söyler."""
        self.bus.message("jarvis", text)
        if self.mode == "voice":
            self.announcements.put(text)
        else:
            print(f"\n⏰ {text}")
            self.player.play(self.tts.synth(text))

    def _flush_announcements(self) -> bool:
        said = False
        while True:
            try:
                text = self.announcements.get_nowait()
            except queue.Empty:
                return said
            self._beep_muted("wake")
            self._say_short(text, publish=False)       # mesaj zaten _announce'ta gönderildi
            said = True

    # ---------------------------------------------------------------- konuşma
    def _beep(self, kind):
        self.player.play(getattr(sounds, kind)(self.tts.sample_rate))

    def _play_muted(self, audio: np.ndarray, margin: float):
        """Kısa sabit sesler (selam, veda, bip, onay sorusu): bitene kadar mikrofon kapalı, söz kesme yok."""
        self._route()
        if self.mic:
            self.mic.mute()
        self.player.play(audio)
        self.player.wait(margin)
        if self.mic:
            self.mic.unmute()
            self.wake.reset()

    def _say_short(self, text: str, publish: bool = True, voice: bool = True):
        if publish:
            self.bus.message("jarvis", text)
        if voice:
            prev = (self.bus.state, self.bus.pending)
            self.bus.set_state("speaking")
            self._play_muted(self.tts.synth(text), self.cfg["audio"]["output_margin"])
            self.bus.set_state(*prev)

    def _beep_muted(self, kind: str):
        self._play_muted(getattr(sounds, kind)(self.tts.sample_rate), 0.05)

    def _start_barge(self):
        if not self.bargein_on:
            if self.mic:
                self.mic.mute()
            return None
        barge = BargeIn(self.mic, self.stt, self.cfg["bargein"])
        self.mic.flush()
        barge.start()
        return barge

    # ------------------------------------------------------------------ onay
    def ask_confirmation(self, question: str, voice: bool = True) -> bool:
        """Onay sorar. Cevap sesle ya da arayüzdeki Evet/Hayır düğmeleriyle verilebilir."""
        log.info("❓ onay: %s", question)
        self.bus.message("confirm", question)
        while not self.bus.answers.empty():           # eski, bayat cevaplar
            self.bus.answers.get_nowait()
        self.bus.set_state("confirm", question)
        try:
            ok = self._confirm(question, voice)
        finally:
            self.bus.set_state("thinking")
        return ok

    def _ui_answer(self) -> bool | None:
        try:
            ok = self.bus.answers.get_nowait()
        except queue.Empty:
            return None
        self.bus.message("user", "Evet." if ok else "Hayır.")
        log.info("   cevap (arayüz): %s", "ONAY" if ok else "İPTAL")
        return ok

    def _confirm(self, question: str, voice: bool) -> bool:
        if self.mode == "text":
            self._say_short(question)
            try:
                return is_yes(input(f"{question} (evet/hayır)> "))
            except EOFError:
                return False
        if self.mode != "voice":          # kayıtlı ses testi: kimse cevap veremez → güvenli taraf
            log.info("   (test modu → iptal)")
            return False
        if not voice or self.listener is None:
            # Yazarak verilen komut (ya da mikrofonsuz çalışma): cevap arayüzden beklenir
            if voice:
                self._say_short(question, publish=False)
            self.bus.wakeup.clear()
            deadline = time.monotonic() + self.cfg.get("arayuz", {}).get("onay_bekleme", 30.0)
            while time.monotonic() < deadline:
                ok = self._ui_answer()
                if ok is not None:
                    return ok
                self.bus.wakeup.wait(0.5)
                self.bus.wakeup.clear()
            log.info("   cevap yok → İPTAL")
            return False
        self._say_short(question, publish=False)
        self._beep_muted("wake")
        self.bus.wakeup.clear()
        audio = self.listener.capture(self.cfg["tools"].get("confirm_timeout", 6.0), abort=self.bus.wakeup,
                                      on_level=self.bus.level)
        ok = self._ui_answer()               # konuşurken düğmeye basıldıysa düğme geçerli
        if ok is not None:
            return ok
        answer = self.stt.transcribe(audio) if audio is not None else ""
        if answer:
            self.bus.message("user", answer)
        ok = is_yes(answer)
        log.info("   cevap: %r → %s", answer, "ONAY" if ok else "İPTAL")
        return ok

    # ------------------------------------------------------------------ cevap
    def respond(self, user_text: str, t_end: float | None = None, voice: bool = True) -> Outcome:
        """LLM cevabını cümle cümle seslendirir, araç çağrılarını yürütür; Jarvis konuşurken söz kesme dinlenir.

        voice=False: cevap sadece yazı olarak arayüze gider (ör. kütüphanede yazarak sorulduğunda).
        """
        self.bus.set_state("thinking")
        if voice:
            self._route()
        barge = self._start_barge() if voice else None
        t0 = time.monotonic()
        first, said = None, []
        rec = self._last_turn = TurnRecord(user_text, said=said)
        new_msg = True          # arayüzde yeni bir konuşma balonu mu, yoksa öncekinin devamı mı

        def speak(sentence: str):
            nonlocal first, new_msg
            if self.bus.cancel.is_set():
                return
            self.bus.message("jarvis" if new_msg else "more", sentence)
            new_msg = False
            if not voice:
                said.append(sentence)
                return
            audio = self.tts.synth(sentence)
            if not len(audio):
                return
            if barge:
                barge.spoken.append(sentence)
            self.player.play(audio)
            said.append(sentence)
            if first is None:
                first = time.monotonic()
                self.bus.set_state("speaking")
                log.info("⏱  ilk ses: %.2f sn (sen sustuktan sonra)", first - (t_end or t0))

        turn = self.brain.turn(user_text, allow_tools=not is_smalltalk(user_text))
        try:
            for kind, payload in turn:
                if (barge and barge.triggered.is_set()) or self.bus.cancel.is_set():
                    break
                if kind == "say":
                    speak(payload)
                    continue
                # ---- araç çağrıları
                results = []
                payload = self._dedupe_calls(payload)
                for call in payload:
                    if (barge and barge.triggered.is_set()) or self.bus.cancel.is_set():
                        break
                    call = self._guard(call, user_text)
                    call, blocked = self._check_intent(call, user_text)
                    if blocked:
                        log.warning("🛡  araç engellendi: %s", blocked)
                        res = ToolResult("Bunu tam anlayamadım efendim, biraz daha açık söyler misiniz?", ok=False,
                                         data={"engellendi": blocked})
                        results.append((call, res))
                        rec.tools.append({"name": call.name, "args": call.args, "ok": False,
                                          "say": f"ENGELLENDİ ({blocked})", "cancelled": False})
                        speak(res.say)
                        continue
                    question = (self.registry.confirm_question(call.name, call.args)
                                if self.registry.needs_confirm(call.name) else None)
                    if question:
                        # Onay sorusu için önce mevcut konuşma bitsin, söz kesme dinleyicisi dursun
                        self.player.wait(self.cfg["audio"]["output_margin"])
                        if barge:
                            barge.halt()
                            barge.join(timeout=2)
                        if not self.ask_confirmation(question, voice) or self.bus.cancel.is_set():
                            res = ToolResult("İptal ettim efendim.", ok=False, data={"iptal": True})
                            results.append((call, res))
                            rec.tools.append({"name": call.name, "args": call.args, "ok": False,
                                              "say": res.say, "cancelled": True})
                            barge = self._start_barge() if voice else None
                            new_msg = True                # onaydan sonraki cümle yeni bir balon
                            speak(res.say)
                            continue
                        barge = self._start_barge() if voice else None
                        new_msg = True
                    t = time.perf_counter()
                    res = self.registry.run(call.name, call.args)
                    log.info("🔧 %s → %s (%.2f sn)", call.name, "✓" if res.ok else "✗", time.perf_counter() - t)
                    results.append((call, res))
                    rec.tools.append({"name": call.name, "args": call.args, "ok": res.ok, "say": res.say,
                                      "cancelled": False})
                    speak(res.say)
                self.brain.add_tool_results(results)
        finally:
            turn.close()

        completed = self.player.wait(self.cfg["audio"]["output_margin"],
                                     interrupt=barge.triggered if barge else None) if voice else True
        log.info("🤖 Jarvis: %s%s", " ".join(said), "" if completed else "  [SÖZÜ KESİLDİ]")
        if self.bus.cancel.is_set():           # arayüzden "Durdur": söz kesme dinleyicisini kapat, döngü uyutur
            log.info("⏹  durduruldu")
            if barge:
                barge.halt()
            if self.mic:
                self.mic.unmute()
                self.mic.flush()
            return Outcome()
        self._review(rec)

        if barge is None:
            if self.mic and voice:
                self.mic.unmute()
                self.wake.reset()
            return Outcome()

        if not completed or barge.triggered.is_set():
            self.player.stop()
            self.bus.message("system", "Sözü kesildi")
            self.bus.set_state("listening")
            self._beep("wake")
            barge.done.wait(timeout=self.cfg["bargein"]["max_command"] + 3)
            barge.halt()
            return Outcome(INTERRUPTED, barge.remainder)

        barge.halt()
        barge.join(timeout=2)
        self.mic.flush()
        self.wake.reset()
        return Outcome()

    def _review(self, rec: TurnRecord):
        """Başarısız araç ya da "yapamıyorum" cevabı → hata defterine (sessizce, sadece panelde küçük not)."""
        kind = "Araç başarısız" if rec.failed_tools() else ("Yapamadı" if rec.said_cant() else None)
        if kind:
            self.faillog.add(kind, rec)
            self.bus.message("system", "Hata defterine not edildi")

    # Modelin araç seçimi cümleyle uyuşuyor mu? Uyuşmuyorsa yanlış iş yapmak yerine sorulur.
    _INTENT = {
        "set_volume": r"\bses|volume|kıs|yükselt|sessiz|sustur",
        "player_volume": r"\bses|volume|kıs|yükselt",
        "set_brightness": r"parlak|karart|aydınlat|ışığ|ekran",
        "close_app": r"kapat|kapa\b|sonlandır|öldür",
        "forget": r"unut|sil|çıkar",
        "cancel_reminders": r"iptal|sil|kaldır",
        "whatsapp_message": r"whatsapp|mesaj|yaz|gönder|at\b",
    }
    _SCREEN = {"screenshot": r"görüntü|\bss\b|screenshot|ekran resmi|fotoğraf|kaydet", "lock": r"kilit"}

    def _check_intent(self, call: ToolCall, user_text: str) -> tuple[ToolCall, str | None]:
        """(çağrı, engel nedeni). Parlaklık isteğinde ses/ekran görüntüsü seçilirse parlaklığa çevrilir."""
        t = user_text.replace("İ", "i").replace("I", "ı").lower()
        if re.search(r"parlak", t) and call.name in ("set_volume", "player_volume", "screen"):
            args: dict = {}
            m = re.search(r"(?:yüzde|%)\s*(\d{1,3})|(\d{1,3})\s*%", t)
            if m:
                args["percent"] = int(m.group(1) or m.group(2))
            elif re.search(r"full|fulle|sonuna|maks|en yüksek|tam", t):
                args["percent"] = 100
            elif re.search(r"kıs|azalt|düşür|karart|en düşük", t):
                args["change"] = "down"
            elif re.search(r"artır|aç|yükselt|aydınlat", t):
                args["change"] = "up"
            log.warning("🛡  parlaklık istendi ama %s seçildi → set_brightness%s", call.name, args)
            return ToolCall("set_brightness", args), None
        prev = {x["name"] for x in (self._last_turn.tools if self._last_turn else [])}
        pat = self._INTENT.get(call.name)
        if call.name == "screen":
            pat = self._SCREEN.get(call.args.get("action"), pat)
        if pat and not re.search(pat, t) and call.name not in prev:     # "biraz daha" gibi devamlar serbest
            return call, f"{call.name} seçildi ama cümlede ilgili söz yok"
        return call, None

    @staticmethod
    def _dedupe_calls(calls: list[ToolCall]) -> list[ToolCall]:
        """Aynı istek için gereksiz ikinci araç: "Google'da web WhatsApp'tan X'e yaz" → arama yapılmaz, sadece mesaj."""
        names = {c.name for c in calls}
        if names & {"whatsapp_message", "spotify_play"}:
            dropped = [c for c in calls if c.name in ("web_search", "open_url", "open_app")]
            if dropped:
                log.info("🛡  gereksiz araç atlandı: %s", ", ".join(c.name for c in dropped))
            calls = [c for c in calls if c.name not in ("web_search", "open_url", "open_app")]
        return calls

    @staticmethod
    def _guard(call: ToolCall, user_text: str) -> ToolCall:
        """Küçük modelin bilinen yanlış anlamalarına karşı kesin kurallar."""
        t = user_text.replace("İ", "i").lower()
        # Hafızaya modelin yorumu değil kullanıcının kendi sözü yazılsın (model anlamı bozabiliyor:
        # "en sevdiğim proje Jarvis" → "en sevdiği proje bilinmiyor").
        m = _REMEMBER_PREFIX.match(user_text)
        if call.name in ("remember", "forget") and m and m.group("rest").strip():
            if call.name == "forget":
                log.warning("🛡  'unutma' dendi ama forget çağrıldı → remember")
            return ToolCall("remember", {"fact": f"Kullanıcı şunu söyledi: {m.group('rest').strip().rstrip('.')}"})
        # "orta düzeyde / kısık / yüksek" → model bunu yüzdeye çeviremeyip "biraz aç" yapabiliyor
        if call.name in ("set_volume", "player_volume") and call.args.get("percent") is None:
            for pat, pct in ((r"\borta (düzey|seviye|ses)", 50), (r"\bkısık\b", 30), (r"\b(yüksek|sonuna kadar)\b", 80)):
                if re.search(pat, t):
                    return ToolCall(call.name, {"percent": pct})
        # "Unutma, ..." = hatırla. Model kökteki "unut"a takılıp silmesin.
        if call.name == "forget" and re.search(r"\bunutma(y[ıi]n(?:[ıi]z)?)?\b", t):
            log.warning("🛡  'unutma' dendi ama forget çağrıldı → remember")
            return ToolCall("remember", call.args)
        return call

    # ------------------------------------------------- tek bir kullanıcı cümlesi
    def handle(self, text: str, t_end: float | None = None, voice: bool = True) -> Outcome:
        self.bus.message("user", text)
        if is_complaint(text):
            self.faillog.add("Kullanıcı: yapamadın", self._last_turn, note=text)
            self._say_short("Kusura bakmayın efendim, hata defterine not ettim, sonra düzelteceğiz.", voice=voice)
            return Outcome()
        if self._last_turn and self._last_turn.tools and is_correction(text):
            # Düzeltme: deftere yaz ama isteği yine de işle ("hayır, adı sadece 23 olan listeyi")
            self.faillog.add("Kullanıcı düzeltti", self._last_turn, note=text)
        cmd = system_command(text)
        if cmd == SHUTDOWN:
            self._say_short("Görüşmek üzere efendim.", voice=voice)
            return Outcome(SHUTDOWN)
        if cmd == SLEEP:
            self._say_short("Emredersiniz efendim.", voice=voice)
            if voice:
                self._beep_muted("sleep")
            return Outcome(SLEEP)
        if cmd == RELOAD:
            n = self.registry.reload()
            self._say_short(f"Araçlar yenilendi efendim, {n} aracım hazır.", voice=voice)
            return Outcome()
        m = mode_command(text)
        if m:
            from .bus import READY_MODES
            if m not in READY_MODES:
                self._say_short("Bu görünüm henüz hazır değil efendim, şimdilik küçük paneldeyiz.", voice=voice)
                return Outcome()
            self.bus.set_mode(m)
            self._say_short(_MODE_SAY[m], voice=voice)
            return Outcome()
        return self.respond(text, t_end, voice)

    # ------------------------------------------------------- pencere sekmeleri
    def _ui_provide(self, kind: str, *args):
        """D-Bus iş parçacığından çağrılır: Hafıza / Komutlar / Ayarlar sekmelerinin verisi."""
        from . import config, settings
        if kind == "info":
            what = args[0]
            if what == "tools":
                from .tools.labels import label
                return [{"name": t.name, "title": label(t.name, t.description)[0],
                         "description": label(t.name, t.description)[1], "source": t.source,
                         "confirm": self.registry.needs_confirm(t.name)} for t in self.registry.tools.values()]
            if what == "memories":
                return [{"fact": f["fact"], "date": f.get("tarih", "")} for f in self.ctx.memory.facts]
            if what == "settings":
                out = []
                for s in settings.SETTINGS:
                    sec, key = s["key"].split(".")
                    out.append(s | {"value": self.cfg.get(sec, {}).get(key)})
                return out
            if what == "paths":
                return {"komutlar": str(ROOT / "komutlar.yaml"), "config": str(ROOT / "config.toml"),
                        "hata_defteri": str(self.faillog.path), "log": str(ROOT / "logs" / "jarvis.log"),
                        "notlar": str(self.faillog.path.parent)}
            return None
        if kind == "set":
            key, value = args
            value = settings.coerce(key, value)
            sec, k = key.split(".")
            config.set_value(sec, k, value)
            self.cfg.setdefault(sec, {})[k] = value
            if key == "wake.threshold" and self.wake:
                self.wake.threshold = value
            if key == "arayuz.yazili_cevap_sesli":
                self.typed_voice = value
            log.info("⚙  ayar: %s = %r", key, value)
            return ""
        if kind == "forget":
            ok = self.ctx.memory.remove_exact(args[0])
            if ok:
                log.info("🗑  hafızadan silindi (arayüz): %s", args[0])
            return ok
        if kind == "reload":
            return self.registry.reload()
        return None

    # ------------------------------------------------------------ sesli döngü
    def _go_sleep(self, beep: bool = True):
        self.brain.reset()
        self.bus.set_state("sleep")
        if beep and self.mic:
            self._beep_muted("sleep")
        log.info("💤 uyku modu")

    def _after(self, out: Outcome) -> tuple[str | None, str]:
        """Bir cümle işlendikten sonraki durum: (durum, söz keserken söylenen komut). None → kapan."""
        if out.status == SHUTDOWN:
            return None, ""
        if out.status == SLEEP:
            self._go_sleep(beep=False)
            return "uyku", ""
        if out.status == INTERRUPTED:
            return "dinle", out.command
        return "takip", ""

    def _ui_command(self, state: str) -> tuple[str | None, str] | None:
        """Arayüzden gelen komutu işler. Komut yoksa None; varsa yeni (durum, bekleyen komut)."""
        self.bus.wakeup.clear()
        cmd = self.bus.next_command()
        if cmd is None:
            return None
        kind, arg = cmd
        log.info("🖱  arayüz: %s %s", kind, arg)
        if kind == "quit":
            self._say_short("Görüşmek üzere efendim.")
            return None, ""
        if kind in ("sleep", "stop"):
            self.bus.cancel.clear()
            if kind == "stop":
                self.player.stop()
                self.bus.message("system", "Durduruldu")
            if state != "uyku":
                self._go_sleep()
            return "uyku", ""
        if kind == "wake":
            if state == "uyku":
                self._beep_muted("wake")
            return "dinle", ""
        if kind == "text":
            self.bus.cancel.clear()
            return self._after(self.handle(arg, voice=self.typed_voice))
        return state, ""

    def run(self):
        if self.mic:
            self.mic.start()
        greeting = self.cfg["assistant"].get("greeting", "")
        if greeting:
            self._say_short(greeting)
        log.info("💤 uyku modu — 'Hey Jarvis' de" if self.mic else "💤 mikrofonsuz: sadece arayüzden yazılı komut")
        state, pending = "uyku", ""
        lc = self.cfg["listen"]
        try:
            while True:
                ui = self._ui_command(state)
                if ui is not None:
                    state, p = ui
                    if state is None:
                        return
                    pending = pending or p
                    continue

                if state == "uyku":
                    self.bus.set_state("sleep")
                    if self._flush_announcements():
                        state = "takip"           # hatırlatmadan sonra cevap verebilsin
                        continue
                    if not self.mic:
                        self.bus.wakeup.wait(1.0)
                        continue
                    frame = self.mic.read(timeout=0.3)
                    if frame is None:
                        if not self.mic.alive:
                            log.error("mikrofon kapandı, çıkılıyor")
                            return
                        continue
                    if self.wake.detect(frame):
                        log.info("👂 uyandı (skor %.2f)", self.wake.last_score)
                        self.wake.reset()
                        self._beep_muted("wake")
                        state = "dinle"
                    continue

                if pending:                       # söz keserken söylenen komut
                    text, pending, t_end = pending, "", time.monotonic()
                    log.info("🗣  sen (söz keserek): %r", text)
                else:
                    self._flush_announcements()
                    timeout = lc["start_timeout"] if state == "dinle" else lc["followup_timeout"]
                    self.bus.set_state("listening")
                    if not self.mic:              # mikrofonsuz: sadece yazılı komut beklenir
                        if not self.bus.wakeup.wait(timeout):
                            self._go_sleep(beep=False)
                            state = "uyku"
                        continue
                    audio = self.listener.capture(timeout, abort=self.bus.wakeup, on_level=self.bus.level,
                                                  on_start=lambda: self.bus.set_state("hearing"))
                    if audio is None:
                        if self.bus.wakeup.is_set():   # arayüzden komut geldi → döngü başında işlenir
                            continue
                        log.info("💤 konuşma yok → uyku")
                        self._go_sleep()
                        state = "uyku"
                        continue
                    t_end = time.monotonic()
                    self.bus.set_state("thinking")
                    t = time.perf_counter()
                    text = self.stt.transcribe(audio)
                    log.info("🗣  sen: %r  (%.1f sn ses, yazıya çevirme %.2f sn)",
                             text, len(audio) / 16000, time.perf_counter() - t)
                    if not text:
                        continue

                state, pending = self._after(self.handle(text, t_end))
                if state is None:
                    return
        finally:
            self.close()

    # ------------------------------------------------------ yazılı test modu
    def run_text(self):
        print("Yazı modu: mesajını yaz, Jarvis sesli cevap verir. Çıkmak için Ctrl+D.\n")
        try:
            while True:
                try:
                    text = input("sen> ").strip()
                except EOFError:
                    break
                if text and self.handle(text).status == SHUTDOWN:
                    break
        finally:
            self.close()

    # ---------------------------------------------- kayıtlı ses dosyasıyla test
    def run_wav(self, paths: list[str]):
        import wave
        stt = self.stt or STT(self.cfg["stt"])
        try:
            for p in paths:
                with wave.open(p) as w:
                    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
                t_end = time.monotonic()
                t = time.perf_counter()
                text = stt.transcribe(a)
                log.info("🗣  %s: %r  (yazıya çevirme %.2f sn)", p, text, time.perf_counter() - t)
                if text and self.handle(text, t_end).status == SHUTDOWN:
                    break
        finally:
            self.close()

    def close(self):
        self.bus.close()
        if self.mic:
            self.mic.stop()
        self.player.close()
        self.brain.unload()
        log.info("kapandı, VRAM boşaltıldı")
