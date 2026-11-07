"""Jarvis'i başlat.

  python -m jarvis                  sesli mod ("Hey Jarvis")
  python -m jarvis --yazi           yazarak konuş, Jarvis sesli cevap versin (test için)
  python -m jarvis --wav a.wav ...  kayıtlı ses dosyalarını komut gibi işle (test için)

  --kuru          araçlar ne yapacağını yazar ama gerçekte yapmaz (site açmaz, müziği durdurmaz...)
  --sessiz        hoparlöre ses gönderme
  --mikrofonsuz   mikrofonu hiç açma: sadece arayüzden yazılı komut (kütüphanede arayüz denemek için)
"""

import argparse
import logging
import warnings

from . import ROOT
from .config import load


def setup_logging(verbose: bool):
    (ROOT / "logs").mkdir(exist_ok=True)
    fmt = "%(asctime)s %(levelname)-5s %(name)s: %(message)s"
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format=fmt, datefmt="%H:%M:%S",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(ROOT / "logs" / "jarvis.log", encoding="utf-8")])
    for noisy in ("httpx", "faster_whisper", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    warnings.filterwarnings("ignore")


def main():
    ap = argparse.ArgumentParser(prog="jarvis")
    ap.add_argument("--yazi", action="store_true", help="yazı ile test modu")
    ap.add_argument("--wav", nargs="+", help="ses dosyalarıyla test")
    ap.add_argument("--config", help="farklı bir config.toml")
    ap.add_argument("--sessiz", action="store_true", help="hoparlöre ses gönderme (test)")
    ap.add_argument("--kuru", action="store_true", help="araçlar gerçekte bir şey yapmasın (test)")
    ap.add_argument("--mikrofonsuz", action="store_true", help="mikrofonu açma, sadece arayüzden yazı")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    setup_logging(args.verbose)

    cfg = load(args.config)
    from .assistant import Assistant  # ağır importlar loglama ayarlandıktan sonra
    from .bus import AlreadyRunning

    try:
        if args.yazi:
            Assistant(cfg, use_mic=False, silent=args.sessiz, dry_run=args.kuru, mode="text").run_text()
        elif args.wav:
            Assistant(cfg, use_mic=False, silent=args.sessiz, dry_run=args.kuru, mode="wav").run_wav(args.wav)
        else:
            Assistant(cfg, use_mic=not args.mikrofonsuz, silent=args.sessiz, dry_run=args.kuru, ui=True).run()
    except AlreadyRunning:
        logging.getLogger("jarvis").warning("Jarvis zaten çalışıyor, ikinci kez açılmadı")
    except KeyboardInterrupt:
        logging.getLogger("jarvis").info("kapatıldı (Ctrl+C)")


if __name__ == "__main__":
    main()
