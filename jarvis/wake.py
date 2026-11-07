"""'Hey Jarvis' algılama (openWakeWord, ONNX, CPU)."""

import numpy as np
from openwakeword.model import Model


class WakeWord:
    def __init__(self, model: str = "hey_jarvis", threshold: float = 0.4):
        self.name = model
        self.threshold = threshold
        self._m = Model(wakeword_models=[model], inference_framework="onnx")
        self.last_score = 0.0

    def detect(self, frame: np.ndarray) -> bool:
        self.last_score = float(self._m.predict(frame)[self.name])
        return self.last_score >= self.threshold

    def reset(self):
        """Algılamadan veya Jarvis konuştuktan sonra iç tamponu temizle (çift tetiklenmesin)."""
        self._m.reset()
