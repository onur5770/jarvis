"""Mikrofon ve hoparlör — PipeWire araçları (pw-record / pw-play) üzerinden.

Mikrofon: arka planda sürekli okur, 80 ms'lik parçaları kuyruğa koyar.
Hoparlör: Jarvis açık kaldığı sürece TEK bir akış açık tutulur; böylece
her cümlede ses cihazı yeniden uyanmaz ve cümle başları kesilmez.
"""

import logging
import queue
import subprocess
import threading
import time

import numpy as np

log = logging.getLogger(__name__)

MIC_RATE = 16000
MIC_CHUNK = 1280  # 80 ms — openWakeWord'ün beklediği parça boyu


class Mic:
    def __init__(self, target: str = ""):
        self.target = target
        self.q: queue.Queue[np.ndarray] = queue.Queue(maxsize=250)  # ~20 sn
        self._muted = threading.Event()
        self._stop = threading.Event()
        self._proc = None
        self._thread = None

    def start(self):
        cmd = ["pw-record", "--rate", str(MIC_RATE), "--channels", "1", "--format", "s16"]
        if self.target:
            cmd += ["--target", self.target]
        cmd.append("-")
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._thread = threading.Thread(target=self._loop, name="mic", daemon=True)
        self._thread.start()
        log.info("mikrofon açıldı (%s)", self.target or "varsayılan")

    def _loop(self):
        n = MIC_CHUNK * 2
        while not self._stop.is_set():
            raw = self._proc.stdout.read(n)
            if not raw or len(raw) < n:
                if not self._stop.is_set():
                    log.error("mikrofon akışı kesildi")
                break
            if self._muted.is_set():
                continue
            frame = np.frombuffer(raw, dtype=np.int16)
            try:
                self.q.put_nowait(frame)
            except queue.Full:  # işlenemeyecek kadar birikirse en eskisini at
                try:
                    self.q.get_nowait()
                except queue.Empty:
                    pass
                self.q.put_nowait(frame)

    def read(self, timeout: float = 1.0) -> np.ndarray | None:
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def flush(self):
        while True:
            try:
                self.q.get_nowait()
            except queue.Empty:
                return

    def mute(self):
        """Jarvis konuşurken kendi sesini duymasın diye mikrofonu yok say."""
        self._muted.set()
        self.flush()

    def unmute(self):
        self.flush()
        self._muted.clear()

    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def stop(self):
        self._stop.set()
        if self._proc:
            self._proc.terminate()


class Player:
    """Tek, sürekli açık çıkış akışı. stop() ile anında susturulabilir (söz kesme)."""

    def __init__(self, rate: int, silent: bool = False, target: str = ""):
        self.rate = rate
        self.silent = silent
        self.target = target
        self._lock = threading.Lock()
        self._proc = self._spawn()
        self._q: queue.Queue[np.ndarray | None] = queue.Queue()
        self._end = 0.0  # tahmini çalma bitiş zamanı (monotonic)
        self._gen = 0    # stop() her çağrıldığında artar; eski kuyruk parçaları atılır
        self._thread = threading.Thread(target=self._loop, name="player", daemon=True)
        self._thread.start()

    def _spawn(self):
        if self.silent:  # test: ses üretilir, zamanlama hesaplanır ama hoparlöre gitmez
            cmd = ["cat"]
        else:
            cmd = ["pw-play", "--rate", str(self.rate), "--channels", "1", "--format", "s16"]
            if self.target:
                cmd += ["--target", self.target]
            cmd.append("-")
        return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _loop(self):
        while True:
            item = self._q.get()
            if item is None:
                self._q.task_done()
                return
            gen, a = item
            if gen != self._gen:      # stop() sonrası kuyrukta kalmış eski ses
                self._q.task_done()
                continue
            with self._lock:
                self._end = max(self._end, time.monotonic()) + len(a) / self.rate
                proc = self._proc
            try:
                proc.stdin.write((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())
                proc.stdin.flush()
            except (BrokenPipeError, ValueError, OSError):
                pass  # stop() akışı kapattı
            self._q.task_done()

    def play(self, a: np.ndarray):
        if len(a):
            self._q.put((self._gen, a.astype(np.float32)))

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._q.unfinished_tasks > 0 or time.monotonic() < self._end

    def wait(self, margin: float = 0.3, interrupt: threading.Event | None = None) -> bool:
        """Çalma bitene kadar bekle. interrupt kurulursa hemen döner (False)."""
        while True:
            if interrupt is not None and interrupt.is_set():
                return False
            with self._lock:
                pending = self._q.unfinished_tasks > 0
                remaining = self._end - time.monotonic()
            if not pending and remaining + margin <= 0:
                return True
            time.sleep(0.03)

    def stop(self):
        """Sesi ANINDA kes: kuyruğu at, ses kartı tamponundaki sesi de yok etmek için akışı yeniden aç."""
        with self._lock:
            self._gen += 1
            old = self._proc
            self._proc = self._spawn()
            self._end = time.monotonic()
        try:
            old.kill()
        except Exception:
            pass

    def close(self):
        self._q.put(None)
        with self._lock:
            try:
                self._proc.stdin.close()
            except Exception:
                pass
            self._proc.terminate()


def node_exists(name: str) -> bool:
    """PipeWire'da bu isimde bir ses cihazı (kaynak/hedef) var mı?"""
    if not name:
        return True
    try:
        out = subprocess.run(["pw-cli", "ls", "Node"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return False
    return f'node.name = "{name}"' in out


def follow_default_sink(playback_node: str = "jarvis_ec_playback"):
    """Yankı engelleme çıkışını o anki varsayılan hoparlöre/kulaklığa yönlendirir.

    PipeWire, yankı engelleme akışını oluşturulduğu andaki varsayılan çıkışa bağlar;
    sonradan kulaklık bağlanırsa kendiliğinden taşımaz. Her konuşmadan önce çağrılır.
    """
    import json
    try:
        r = subprocess.run(["pactl", "-f", "json", "list", "sink-inputs"], capture_output=True, text=True, timeout=3)
        default = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, timeout=3).stdout.strip()
        sinks = subprocess.run(["pactl", "-f", "json", "list", "sinks", "short"], capture_output=True, text=True, timeout=3)
        sink_names = {s["index"]: s["name"] for s in json.loads(sinks.stdout or "[]")}
        for si in json.loads(r.stdout or "[]"):
            if si.get("properties", {}).get("node.name") == playback_node:
                if sink_names.get(si.get("sink")) != default:
                    subprocess.run(["pactl", "move-sink-input", str(si["index"]), default], timeout=3)
                    log.info("ses çıkışı → %s", default)
                return
    except Exception as e:
        log.debug("çıkış yönlendirilemedi: %s", e)
