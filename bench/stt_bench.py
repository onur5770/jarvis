"""Aşama 1 — faster-whisper Türkçe konuşma tanıma testi.

İki mod:
  sentetik : Piper ile Türkçe komutları seslendirip Whisper'a geri yazdırır
             (doğruluk + hız + VRAM ölçümü, mikrofon gerekmez)
  mikrofon : Ekranda çıkan cümleleri sesli okursun, gerçek sesinle test eder

Kullanım:
  .venv/bin/python bench/stt_bench.py sentetik [model]
  .venv/bin/python bench/stt_bench.py mikrofon [model]
  .venv/bin/python bench/stt_bench.py kayitli [model]   (mikrofon kayıtlarını tekrar dener)
"""

import re
import subprocess
import sys
import time
import wave
from pathlib import Path

import cuda_libs  # noqa: F401  (import sırası önemli: faster_whisper'dan önce)
import numpy as np
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "bench" / "out"

PHRASES = [
    "YouTube'u aç",
    "Google'da İstanbul hava durumunu ara",
    "Jarvis projesini aç ve Claude Code başlat",
    "İndirilenler klasörünü aç",
    "Sesi yüzde kırk yap",
    "On dakika sonra çayı hatırlat",
    "Pilim yüzde kaç",
    "Not al yarın market alışverişi yapılacak",
    "Bugün ne kadar Claude token kullandım",
    "Şunu hatırla en sevdiğim proje jarvis",
    "Jarvis kapan",
    "Jarvis tamamen kapan",
]


HOTWORDS = "Jarvis, Claude Code, YouTube, Google, Spotify, GitHub, token, kapan, tamamen kapan, hatırlat, pil"
NUM = {"%": "yüzde ", "10": "on", "40": "kırk"}


def norm(s):
    for k, v in NUM.items():
        s = s.replace(k, v)
    s = s.replace("İ", "i").replace("I", "ı").lower()
    s = re.sub(r"[^\wçğıöşü ]", " ", s)
    return s.split()


def wer(ref, hyp):
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / max(len(r), 1)


def vram_used():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True).stdout.strip()
    return int(out) if out.isdigit() else -1


def load_wav16k(path):
    with wave.open(str(path)) as wf:
        sr, data = wf.getframerate(), wf.readframes(wf.getnframes())
    a = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768
    if sr != 16000:  # basit yeniden örnekleme (test için yeterli)
        a = np.interp(np.linspace(0, len(a), int(len(a) * 16000 / sr), endpoint=False), np.arange(len(a)), a)
    return a.astype(np.float32)


def record_until_silence(max_s=10.0, silence_s=0.9, wait_s=4.0):
    """Konuşma başlayana kadar bekler, sustuktan silence_s saniye sonra durur (Silero VAD)."""
    from openwakeword.vad import VAD
    vad = VAD()
    frame = 480  # 30 ms
    p = subprocess.Popen(["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", "-"],
                         stdout=subprocess.PIPE)
    buf, started, quiet, t0 = [], False, 0.0, time.time()
    pre = []  # konuşma başlamadan önceki son 0.3 sn (ilk hece kesilmesin)
    try:
        while time.time() - t0 < max_s:
            raw = p.stdout.read(frame * 2)
            if not raw:
                break
            x = np.frombuffer(raw, dtype=np.int16)
            speech = vad.predict(x) > 0.5
            if not started:
                pre = (pre + [x])[-10:]
                if speech:
                    started, buf = True, pre[:]
                elif time.time() - t0 > wait_s:
                    break
                continue
            buf.append(x)
            quiet = 0.0 if speech else quiet + 0.03
            if quiet >= silence_s:
                break
    finally:
        p.terminate()
    a = np.concatenate(buf) if buf else np.zeros(1600, dtype=np.int16)
    return a


def save_wav(path, a16):
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(16000)
        wf.writeframes(a16.tobytes())


def transcribe(model, audio):
    t = time.perf_counter()
    segs, _ = model.transcribe(audio, language="tr", beam_size=1, vad_filter=False,
                               condition_on_previous_text=False, hotwords=HOTWORDS)
    text = " ".join(s.text.strip() for s in segs)
    return text, time.perf_counter() - t


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "sentetik"
    name = sys.argv[2] if len(sys.argv) > 2 else "large-v3-turbo"
    before = vram_used()
    t = time.perf_counter()
    model = WhisperModel(name, device="cuda", compute_type="int8_float16")
    print(f"model {name}: yükleme {time.perf_counter() - t:.1f}s | VRAM +{vram_used() - before} MiB")
    transcribe(model, np.zeros(16000, dtype=np.float32))  # ısınma
    OUT.mkdir(parents=True, exist_ok=True)

    total_wer, times = 0.0, []
    if mode == "sentetik":
        from piper import PiperVoice
        from tts_voices import download, synth
        OUT.mkdir(parents=True, exist_ok=True)
        for vname in ("eren",):
            voice = PiperVoice.load(str(download(vname)))
            print(f"\n--- ses: {vname} ---")
            for i, ph in enumerate(PHRASES):
                path = OUT / f"stt_{vname}_{i}.wav"
                synth(voice, ph, path)
                hyp, dt = transcribe(model, load_wav16k(path))
                w = wer(ph, hyp)
                total_wer += w
                times.append(dt)
                print(f"{'✓' if w == 0 else '✗'} {dt:.2f}s  {ph:42s} → {hyp}")
        n = len(PHRASES)
    elif mode == "kayitli":  # önceki mikrofon kayıtlarını tekrar yazıya çevir
        n = 0
        for i, ph in enumerate(PHRASES):
            path = OUT / f"mic_{i}.wav"
            if not path.exists():
                continue
            hyp, dt = transcribe(model, load_wav16k(path))
            w = wer(ph, hyp)
            total_wer += w; times.append(dt); n += 1
            print(f"{'✓' if w == 0 else '✗'} {dt:.2f}s  {ph:42s} → {hyp}")
    else:
        print("\nEnter'a bas, 'KONUŞ' yazısını görünce cümleyi oku. Sustuğunda kayıt kendiliğinden durur.")
        for i, ph in enumerate(PHRASES):
            input(f"\nHazır olunca Enter: «{ph}»")
            print("🎙  KONUŞ...")
            a16 = record_until_silence()
            save_wav(OUT / f"mic_{i}.wav", a16)
            audio = a16.astype(np.float32) / 32768
            print(f"   ({len(a16) / 16000:.1f} sn kaydedildi)")
            hyp, dt = transcribe(model, audio)
            w = wer(ph, hyp)
            total_wer += w
            times.append(dt)
            print(f"{'✓' if w == 0 else '✗'} {dt:.2f}s  duyulan: {hyp}")
        n = len(PHRASES)

    times.sort()
    print(f"\nSONUÇ {name}: ortalama kelime hatası %{100 * total_wer / n:.1f} | "
          f"medyan süre {times[len(times) // 2]:.2f}s | VRAM toplam {vram_used()} MiB")


if __name__ == "__main__":
    main()
