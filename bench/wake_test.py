"""Aşama 1 — "Hey Jarvis" canlı mikrofon testi.

Mikrofonu dinler, ses seviyesini ve wake word skorunu gösterir.
"hey jarvis" algılanınca bip sesi çalar. Çıkmak için Ctrl+C.

Kullanım:  .venv/bin/python bench/wake_test.py [eşik=0.5]
"""

import subprocess
import sys
import time

import numpy as np
from openwakeword.model import Model

THRESH = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
CHUNK = 1280  # 80 ms @ 16 kHz


def beep():
    t = np.linspace(0, 0.12, int(16000 * 0.12), endpoint=False)
    tone = (np.sin(2 * np.pi * 880 * t) * 0.3 * 32767).astype(np.int16)
    subprocess.Popen(["pw-play", "--rate", "16000", "--channels", "1", "--format", "s16", "-"],
                     stdin=subprocess.PIPE).communicate(tone.tobytes())


def main():
    model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    rec = subprocess.Popen(["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", "-"],
                           stdout=subprocess.PIPE)
    print(f"Dinliyorum (eşik {THRESH}). 'Hey Jarvis' de. Ctrl+C ile çık.\n")
    hits, last_hit, peak = 0, 0.0, 0.0
    try:
        while True:
            raw = rec.stdout.read(CHUNK * 2)
            if not raw:
                break
            audio = np.frombuffer(raw, dtype=np.int16)
            score = model.predict(audio)["hey_jarvis"]
            peak = max(peak, score)
            level = min(int(np.abs(audio).mean() / 300), 30)
            sys.stdout.write(f"\rses |{'█' * level:<30}| skor {score:.2f} (en yüksek {peak:.2f})  algılama: {hits}  ")
            sys.stdout.flush()
            if score >= THRESH and time.time() - last_hit > 1.5:
                hits += 1
                last_hit = time.time()
                print(f"\n✅ HEY JARVIS algılandı! (skor {score:.2f})")
                beep()
                model.reset()
                peak = 0.0
    except KeyboardInterrupt:
        pass
    finally:
        rec.terminate()
        print(f"\nToplam algılama: {hits}")


if __name__ == "__main__":
    main()
