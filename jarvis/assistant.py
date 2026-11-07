"""Ana döngü: uyku → (hey jarvis) → dinle → anla → konuş/araç → takip → ... → uyku.

Durumlar:
  uyku   : sadece "hey jarvis" dinlenir (ve zamanı gelen hatırlatmalar söylenir)
  dinle  : uyandıktan sonra komut beklenir (start_timeout)
  takip  : cevaptan sonra "hey jarvis" demeden devam edilebilir (followup_timeout)

Söz kesme: Jarvis konuşurken "Jarvis" denirse susar; ardından söylenen komut
doğrudan işlenir ("Jarvis, dur, saat kaç?"), komut yoksa dinlemeye geçer.

Araçlar: LLM araç çağırırsa çalıştırılır; onay gerektirenlerde Jarvis önce sorar,
"evet" denmezse (hayır, sessizlik, anlaşılmayan cevap) iptal eder.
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
from .commands import RELOAD, SHUTDOWN, SLEEP, is_smalltalk, is_yes, system_command
from .listen import Listener
from .llm import Brain, ToolCall
from .stt import STT
from .tools import Context, Registry, ToolResult
from .tools.memory import Memory
from .wake import WakeWord

log = logging.getLogger("jarvis")

INTERRUPTED = "interrupted"

# "Şunu hatırla, ...", "Jarvis aklında tut: ...", "Unutma, ..." → hafızaya sözün kendisi yazılır
_REMEMBER_PREFIX = re.compile(
    r"^\s*(jarvis[,\s]*)?(şunu\s+|bunu\s+)?(hatırla|aklında\s+tut|aklında\s+bulunsun|unutma(y[ıi]n(?:[ıi]z)?)?|kaydet)"
    r"[\s,:;.-]+(?P<rest>.+)$", re.IGNORECASE)


@dataclass
class Outcome:
    status: str | None = None   # None (normal), SLEEP, SHUTDOWN, INTERRUPTED
    command: str = ""           # söz kesilirken söylenen komut ("Jarvis, saat kaç?" → "saat kaç")


class Assistant:
    def __init__(self, cfg: dict, use_mic: bool = True, silent: bool = False, dry_run: bool = False,
                 mode: str = "voice"):
        self.cfg, self.mode = cfg, mode
        t = time.perf_counter()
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
        from .tools.reminders import _mgr
        _mgr(self.ctx)   # hatırlatıcı zamanlayıcısını başlat (kayıtlı olanlar dahil)

        log.info("ses motoru yükleniyor...")
        self.tts = tts.create(cfg)
        self.player = Player(self.tts.sample_rate, silent=silent, target=out_target)
        log.info("konuşma tanıma (Whisper) yükleniyor...")
        self.stt = STT(cfg["stt"]) if use_mic else None
        log.info("beyin (%s) yükleniyor...", cfg["llm"]["model"])
        self.brain = Brain(cfg["llm"], tools=self.registry.schemas, memory=self.ctx.memory.prompt_block)
        self.brain.warmup()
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
            self._say_short(text)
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

    def _say_short(self, text: str):
        self._play_muted(self.tts.synth(text), self.cfg["audio"]["output_margin"])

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
    def ask_confirmation(self, question: str) -> bool:
        log.info("❓ onay: %s", question)
        if self.mode == "text":
            self._say_short(question)
            try:
                return is_yes(input(f"{question} (evet/hayır)> "))
            except EOFError:
                return False
        if self.mode != "voice":          # kayıtlı ses testi: kimse cevap veremez → güvenli taraf
            log.info("   (test modu → iptal)")
            return False
        self._say_short(question)
        self._beep_muted("wake")
        audio = self.listener.capture(self.cfg["tools"].get("confirm_timeout", 6.0))
        answer = self.stt.transcribe(audio) if audio is not None else ""
        ok = is_yes(answer)
        log.info("   cevap: %r → %s", answer, "ONAY" if ok else "İPTAL")
        return ok

    # ------------------------------------------------------------------ cevap
    def respond(self, user_text: str, t_end: float | None = None) -> Outcome:
        """LLM cevabını cümle cümle seslendirir, araç çağrılarını yürütür; Jarvis konuşurken söz kesme dinlenir."""
        self._route()
        barge = self._start_barge()
        t0 = time.monotonic()
        first, said = None, []

        def speak(sentence: str):
            nonlocal first
            audio = self.tts.synth(sentence)
            if not len(audio):
                return
            if barge:
                barge.spoken.append(sentence)
            self.player.play(audio)
            said.append(sentence)
            if first is None:
                first = time.monotonic()
                log.info("⏱  ilk ses: %.2f sn (sen sustuktan sonra)", first - (t_end or t0))

        turn = self.brain.turn(user_text, allow_tools=not is_smalltalk(user_text))
        try:
            for kind, payload in turn:
                if barge and barge.triggered.is_set():
                    break
                if kind == "say":
                    speak(payload)
                    continue
                # ---- araç çağrıları
                results = []
                for call in payload:
                    if barge and barge.triggered.is_set():
                        break
                    call = self._guard(call, user_text)
                    question = (self.registry.confirm_question(call.name, call.args)
                                if self.registry.needs_confirm(call.name) else None)
                    if question:
                        # Onay sorusu için önce mevcut konuşma bitsin, söz kesme dinleyicisi dursun
                        self.player.wait(self.cfg["audio"]["output_margin"])
                        if barge:
                            barge.halt()
                            barge.join(timeout=2)
                        if not self.ask_confirmation(question):
                            res = ToolResult("İptal ettim efendim.", ok=False, data={"iptal": True})
                            results.append((call, res))
                            barge = self._start_barge()
                            speak(res.say)
                            continue
                        barge = self._start_barge()
                    t = time.perf_counter()
                    res = self.registry.run(call.name, call.args)
                    log.info("🔧 %s → %s (%.2f sn)", call.name, "✓" if res.ok else "✗", time.perf_counter() - t)
                    results.append((call, res))
                    speak(res.say)
                self.brain.add_tool_results(results)
        finally:
            turn.close()

        completed = self.player.wait(self.cfg["audio"]["output_margin"],
                                     interrupt=barge.triggered if barge else None)
        log.info("🤖 Jarvis: %s%s", " ".join(said), "" if completed else "  [SÖZÜ KESİLDİ]")

        if barge is None:
            if self.mic:
                self.mic.unmute()
                self.wake.reset()
            return Outcome()

        if not completed or barge.triggered.is_set():
            self.player.stop()
            self._beep("wake")
            barge.done.wait(timeout=self.cfg["bargein"]["max_command"] + 3)
            barge.halt()
            return Outcome(INTERRUPTED, barge.remainder)

        barge.halt()
        barge.join(timeout=2)
        self.mic.flush()
        self.wake.reset()
        return Outcome()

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
        # "Unutma, ..." = hatırla. Model kökteki "unut"a takılıp silmesin.
        if call.name == "forget" and re.search(r"\bunutma(y[ıi]n(?:[ıi]z)?)?\b", t):
            log.warning("🛡  'unutma' dendi ama forget çağrıldı → remember")
            return ToolCall("remember", call.args)
        return call

    # ------------------------------------------------- tek bir kullanıcı cümlesi
    def handle(self, text: str, t_end: float | None = None) -> Outcome:
        cmd = system_command(text)
        if cmd == SHUTDOWN:
            self._say_short("Görüşmek üzere efendim.")
            return Outcome(SHUTDOWN)
        if cmd == SLEEP:
            self._say_short("Emredersiniz efendim.")
            self._beep_muted("sleep")
            return Outcome(SLEEP)
        if cmd == RELOAD:
            n = self.registry.reload()
            self._say_short(f"Araçlar yenilendi efendim, {n} aracım hazır.")
            return Outcome()
        return self.respond(text, t_end)

    # ------------------------------------------------------------ sesli döngü
    def run(self):
        self.mic.start()
        greeting = self.cfg["assistant"].get("greeting", "")
        if greeting:
            self._say_short(greeting)
        log.info("💤 uyku modu — 'Hey Jarvis' de")
        state, pending = "uyku", ""
        lc = self.cfg["listen"]
        try:
            while True:
                if state == "uyku":
                    if self._flush_announcements():
                        state = "takip"           # hatırlatmadan sonra cevap verebilsin
                        continue
                    frame = self.mic.read(timeout=1.0)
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
                    audio = self.listener.capture(timeout)
                    if audio is None:
                        log.info("💤 konuşma yok → uyku")
                        self._beep_muted("sleep")
                        state = "uyku"
                        continue
                    t_end = time.monotonic()
                    t = time.perf_counter()
                    text = self.stt.transcribe(audio)
                    log.info("🗣  sen: %r  (%.1f sn ses, yazıya çevirme %.2f sn)",
                             text, len(audio) / 16000, time.perf_counter() - t)
                    if not text:
                        continue

                out = self.handle(text, t_end)
                if out.status == SHUTDOWN:
                    return
                if out.status == SLEEP:
                    self.brain.reset()
                    state = "uyku"
                    log.info("💤 uyku modu")
                    continue
                if out.status == INTERRUPTED:
                    pending = out.command
                    state = "dinle"
                    continue
                state = "takip"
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
        if self.mic:
            self.mic.stop()
        self.player.close()
        self.brain.unload()
        log.info("kapandı, VRAM boşaltıldı")
