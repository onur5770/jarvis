"""Arayüz bağlantısı (D-Bus): Jarvis'in durumunu üst çubuğa ve pencereye bildirir, oradan komut alır.

Çekirdek (bu program) tek doğru kaynaktır; arayüzler (GNOME eklentisi, GTK penceresi) sadece
dinler ve komut gönderir. Arayüz hiç açık olmasa da Jarvis aynen çalışır.

  Ad / yol     : io.github.onur5770.Jarvis  /io/github/onur5770/Jarvis
  Özellikler   : State  (loading | sleep | listening | hearing | thinking | speaking | confirm)
                 Mode   (panel | window | hud)
                 Pending (bekleyen onay sorusu, yoksa "")
  Sinyaller    : Message(role, text)  role: user | jarvis | more (önceki Jarvis cevabının devamı) | confirm | system
                 Level(d)             mikrofon seviyesi 0..1 (dinlerken, ~12 kez/sn)
  Metotlar     : Wake() Sleep() Stop() Quit() SendText(s) Answer(b) SetMode(s) GetHistory() -> a(ss)
                 GetInfo(s) -> s (JSON)  SetSetting(s, s) -> s  ForgetMemory(s) -> b  ReloadTools() -> i

Komut satırından deneme:
  gdbus call --session -d io.github.onur5770.Jarvis -o /io/github/onur5770/Jarvis \
        -m io.github.onur5770.Jarvis.SendText "saat kaç"
"""

import asyncio
import collections
import json
import logging
import os
import queue
import signal
import threading
from pathlib import Path

from dbus_fast import BusType, RequestNameReply
from dbus_fast.aio import MessageBus
from dbus_fast.constants import NameFlag, PropertyAccess
from dbus_fast.service import ServiceInterface, dbus_property, method, signal

log = logging.getLogger(__name__)

NAME = "io.github.onur5770.Jarvis"
PATH = "/io/github/onur5770/Jarvis"
STATES = ("loading", "sleep", "listening", "hearing", "thinking", "speaking", "confirm")
MODES = ("panel", "window", "hud")
READY_MODES = ("panel", "window", "hud")


class AlreadyRunning(RuntimeError):
    pass


class _Iface(ServiceInterface):
    def __init__(self, hub: "Bus"):
        super().__init__(NAME)
        self.hub = hub

    # ---- özellikler
    @dbus_property(access=PropertyAccess.READ)
    def State(self) -> "s":
        return self.hub.state

    @dbus_property(access=PropertyAccess.READ)
    def Mode(self) -> "s":
        return self.hub.mode

    @dbus_property(access=PropertyAccess.READ)
    def Pending(self) -> "s":
        return self.hub.pending

    # ---- sinyaller
    @signal()
    def Message(self, role: str, text: str) -> "ss":
        return [role, text]

    @signal()
    def Level(self, level: float) -> "d":
        return level

    # ---- metotlar (arayüzden gelen komutlar → çekirdeğin kuyruğuna)
    @method()
    def Wake(self):
        self.hub.command("wake")

    @method()
    def Sleep(self):
        self.hub.command("sleep")

    @method()
    def Quit(self):
        self.hub.stop()
        if self.hub.state == "loading":         # yüklenirken takıldıysa beklemeden kapan
            log.warning("yüklenirken kapat dendi → hemen çıkılıyor")
            os.kill(os.getpid(), signal.SIGTERM)
        self.hub.command("quit")

    @method()
    def Stop(self):
        """Ne yapıyorsa hemen bırak (düşünme, konuşma, onay bekleme) ve uykuya geç."""
        self.hub.stop()
        self.hub.command("stop")

    @method()
    def SendText(self, text: "s"):
        if text.strip():
            self.hub.command("text", text.strip())

    @method()
    def Answer(self, yes: "b"):
        self.hub.answer(bool(yes))

    @method()
    def SetMode(self, mode: "s"):
        self.hub.set_mode(mode)

    @method()
    def GetHistory(self) -> "a(ss)":
        return [[r, t] for r, t in self.hub.history]

    # ---- pencere sekmeleri (Hafıza / Komutlar / Ayarlar). Veriler JSON metni olarak gider.
    @method()
    def GetInfo(self, what: "s") -> "s":
        """what: tools | memories | settings | paths"""
        return json.dumps(self.hub.provide("info", what), ensure_ascii=False)

    @method()
    def SetSetting(self, key: "s", value_json: "s") -> "s":
        """Ayarı değiştirir ve kaydeder. Dönen metin: boş = tamam, değilse hata açıklaması."""
        return self.hub.provide("set", key, json.loads(value_json)) or ""

    @method()
    def ForgetMemory(self, fact: "s") -> "b":
        return bool(self.hub.provide("forget", fact))

    @method()
    def ReloadTools(self) -> "i":
        return int(self.hub.provide("reload") or 0)


class Bus:
    """Çekirdek tarafı. Bütün metotlar her iş parçacığından güvenle çağrılabilir."""

    def __init__(self, data_dir: Path, history: int = 40):
        self.state, self.pending = "loading", ""        # modeller yüklenirken
        self._mode_file = data_dir / "arayuz.json"
        self.mode = self._load_mode()
        self.history: collections.deque[tuple[str, str]] = collections.deque(maxlen=history)
        self.commands: queue.Queue[tuple] = queue.Queue()
        self.answers: queue.Queue[bool] = queue.Queue()
        self.wakeup = threading.Event()     # bekleyen dinlemeyi (capture) yarıda kesmek için
        self.cancel = threading.Event()     # "Durdur": süren cevabı yarıda kes
        self.on_stop = None                 # çekirdek verir: sesi anında kesen fonksiyon
        self.provider = None                # çekirdek verir: pencere sekmeleri için bilgi/ayar fonksiyonu
        self._loop = asyncio.new_event_loop()
        self._iface = _Iface(self)
        self._ready, self._error = threading.Event(), None
        threading.Thread(target=self._run, name="dbus", daemon=True).start()
        self._ready.wait(5)
        if self._error:
            raise self._error

    # ------------------------------------------------------------ iç döngü
    def _run(self):
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._connect())
        except Exception as e:      # oturum veri yolu yoksa (ör. ssh) Jarvis arayüzsüz çalışır
            self._error = e if isinstance(e, AlreadyRunning) else None
            if not self._error:
                log.warning("arayüz bağlantısı kurulamadı: %s", e)
            self._bus = None
            self._ready.set()
            return
        self._ready.set()
        self._loop.run_forever()

    async def _connect(self):
        self._bus = await MessageBus(bus_type=BusType.SESSION).connect()
        self._bus.export(PATH, self._iface)
        reply = await self._bus.request_name(NAME, NameFlag.DO_NOT_QUEUE)
        if reply not in (RequestNameReply.PRIMARY_OWNER, RequestNameReply.ALREADY_OWNER):
            self._bus.disconnect()
            raise AlreadyRunning("Jarvis zaten çalışıyor")
        log.info("arayüz bağlantısı hazır (%s)", NAME)

    def _call(self, name: str, *args):
        """Arayüz nesnesinin bir metodunu D-Bus döngüsünde çalıştır (bağlantı yoksa hiçbir şey yapma)."""
        if getattr(self, "_bus", None) is not None:
            self._loop.call_soon_threadsafe(getattr(self._iface, name), *args)

    def _props(self, **changed):
        self._call("emit_properties_changed", changed)

    # ------------------------------------------------------- çekirdek → arayüz
    def set_state(self, state: str, pending: str = ""):
        assert state in STATES, state
        if state == self.state and pending == self.pending:
            return
        self.state, self.pending = state, pending
        self._props(State=state, Pending=pending)

    def message(self, role: str, text: str):
        text = text.strip()
        if not text:
            return
        if role == "more":            # aynı cevabın devam cümlesi → geçmişte önceki balona eklenir
            if self.history and self.history[-1][0] == "jarvis":
                self.history[-1] = ("jarvis", f"{self.history[-1][1]} {text}")
            else:
                role = "jarvis"
                self.history.append((role, text))
        else:
            self.history.append((role, text))
        self._call("Message", role, text)

    def level(self, value: float):
        self._call("Level", float(value))

    # ------------------------------------------------------- arayüz → çekirdek
    def command(self, kind: str, arg: str = ""):
        self.commands.put((kind, arg))
        self.wakeup.set()

    def provide(self, kind: str, *args):
        if self.provider is None:
            return None
        try:
            return self.provider(kind, *args)
        except Exception as e:
            log.warning("arayüz isteği (%s) başarısız: %s", kind, e)
            return str(e) if kind == "set" else None

    def stop(self):
        self.cancel.set()
        self.wakeup.set()
        if self.state != "loading":
            self.set_state("sleep")          # arayüz hemen tepki versin; çekirdek birazdan kendisi de uyur
        if self.on_stop:
            try:
                self.on_stop()
            except Exception as e:
                log.warning("durdurma: %s", e)

    def answer(self, yes: bool):
        if self.state == "confirm":
            self.answers.put(yes)
            self.wakeup.set()

    def next_command(self) -> tuple | None:
        try:
            return self.commands.get_nowait()
        except queue.Empty:
            return None

    def set_mode(self, mode: str):
        if mode not in READY_MODES or mode == self.mode:
            return
        self.mode = mode
        self._props(Mode=mode)
        try:
            self._mode_file.parent.mkdir(parents=True, exist_ok=True)
            self._mode_file.write_text(json.dumps({"mode": mode}), encoding="utf-8")
        except OSError:
            pass
        log.info("🖥  görünüm: %s", mode)

    def _load_mode(self) -> str:
        try:
            m = json.loads(self._mode_file.read_text(encoding="utf-8")).get("mode")
            return m if m in READY_MODES else "panel"
        except (OSError, ValueError):
            return "panel"

    def close(self):
        if getattr(self, "_bus", None) is not None:
            self._loop.call_soon_threadsafe(self._bus.disconnect)
            self._loop.call_soon_threadsafe(self._loop.stop)


class NullBus(Bus):
    """Arayüzsüz (testler, --yazi): hiçbir şey göndermez, sadece komut kuyruğu çalışır."""

    def __init__(self, data_dir: Path | None = None):
        self.state, self.pending, self.mode = "sleep", "", "panel"
        self.history = collections.deque(maxlen=40)
        self.commands, self.answers = queue.Queue(), queue.Queue()
        self.wakeup, self.cancel = threading.Event(), threading.Event()
        self.on_stop = self.provider = None
        self._bus = None

    def set_mode(self, mode: str):
        if mode in MODES:
            self.mode = mode

    def close(self):
        pass
