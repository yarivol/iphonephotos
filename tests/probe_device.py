"""Живая проверка фонового воркера: печатает состояния и события устройства.

Запуск: .venv\\Scripts\\python.exe tests\\probe_device.py [секунд]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.device import DeviceService  # noqa: E402


def main() -> None:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 8
    app = QApplication(sys.argv)
    svc = DeviceService()
    svc.stateChanged.connect(lambda s, p: print("STATE", s, p, flush=True))
    svc.scanProgress.connect(lambda c, b: print("SCAN", c, b, flush=True))
    svc.scanFinished.connect(lambda c, b: print("SCAN DONE", c, b, flush=True))
    svc.galleryReady.connect(lambda items: (print("GALLERY", len(items), [i.name for i in items[:5]], flush=True),
                                            svc.request_thumbnails(items[:6])))
    svc.thumbnailReady.connect(lambda p, img: print("THUMB", p, img.width(), img.height(), flush=True))
    svc.start()
    QTimer.singleShot(int(seconds * 1000), app.quit)
    app.exec()
    svc.stop()
    print("stopped cleanly", flush=True)


if __name__ == "__main__":
    main()
