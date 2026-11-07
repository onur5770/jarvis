"""Ses (TTS) modülü.

Jarvis'in geri kalanı sadece şu arayüzü kullanır:
    tts = create(cfg)          → motor
    tts.sample_rate            → örnekleme hızı (Hz)
    tts.synth(cümle)           → np.float32 ses (-1..1), sonunda cümle arası sessizlik dahil

Yeni bir ses motoru eklemek için aynı iki şeyi sağlayan bir sınıf yazıp
create() içine eklemek yeterli; Jarvis'in başka hiçbir yerine dokunmak gerekmez.
"""


def create(cfg: dict):
    engine = cfg["tts"].get("engine", "piper")
    if engine == "piper":
        from .piper_tts import PiperTTS
        return PiperTTS(cfg["tts"])
    raise ValueError(f"Bilinmeyen TTS motoru: {engine}")
