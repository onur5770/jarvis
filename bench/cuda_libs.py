"""pip ile kurulan NVIDIA kütüphanelerini (cuBLAS, cuDNN) önceden yükler.

ctranslate2 (faster-whisper) bunları sistemde arar; pip paketleri sistem yolunda
olmadığı için import'tan önce elle yüklüyoruz.
"""

import ctypes
import glob
import os
import site


def preload():
    for sp in site.getsitepackages():
        for pattern in ("nvidia/cublas/lib/libcublas*.so*", "nvidia/cudnn/lib/libcudnn*.so*"):
            for lib in sorted(glob.glob(os.path.join(sp, pattern))):
                try:
                    ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass


preload()
