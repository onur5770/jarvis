"""Ses efektleri: yumuşak giriş ve hafif robot tınısı."""

import numpy as np
from scipy.signal import lfilter


def fade_in(a: np.ndarray, sr: int, ms: float = 20) -> np.ndarray:
    n = min(len(a), int(sr * ms / 1000))
    a = a.copy()
    a[:n] *= np.linspace(0, 1, n, dtype=a.dtype)
    return a


def metallic(a, sr, ms=4.0, feedback=0.35, mix=0.35):
    """Geri beslemeli tarak filtresi → metalik rezonans."""
    d = max(1, int(sr * ms / 1000))
    den = np.zeros(d + 1)
    den[0], den[d] = 1.0, -feedback
    wet = lfilter([1.0], den, a)
    peak_a, peak_w = np.abs(a).max(initial=0), np.abs(wet).max(initial=0)
    if peak_w > 0:
        wet *= peak_a / peak_w
    return ((1 - mix) * a + mix * wet).astype(np.float32)


def ring_mod(a, sr, freq=30.0, depth=0.15):
    """Düşük frekanslı sinüsle çarpım → hafif titreşimli robot tınısı."""
    t = np.arange(len(a)) / sr
    return (a * (1 - depth + depth * np.sin(2 * np.pi * freq * t))).astype(np.float32)


def robot_light(a, sr):
    """Kullanıcının seçtiği 'robot_1_hafif' ayarı."""
    return ring_mod(metallic(a, sr), sr)
