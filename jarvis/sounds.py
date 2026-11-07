"""Kısa bilgi sesleri (uyanma, uyku). Kod ile üretilir, dosya gerekmez."""

import numpy as np


def _tone(sr, freq, dur, vol=0.22):
    t = np.arange(int(sr * dur)) / sr
    env = np.minimum(1, np.minimum(t / 0.01, (dur - t) / 0.03))  # tık sesi olmasın
    return (np.sin(2 * np.pi * freq * t) * env * vol).astype(np.float32)


def _seq(sr, notes):
    gap = np.zeros(int(sr * 0.015), dtype=np.float32)
    parts = []
    for f, d in notes:
        parts += [_tone(sr, f, d), gap]
    return np.concatenate(parts)


def wake(sr):
    """Uyandım, dinliyorum: yükselen iki nota."""
    return _seq(sr, [(660, 0.07), (990, 0.09)])


def sleep(sr):
    """Uykuya geçtim: alçalan iki nota."""
    return _seq(sr, [(880, 0.07), (587, 0.10)])


def error(sr):
    return _seq(sr, [(330, 0.12), (330, 0.12)])
