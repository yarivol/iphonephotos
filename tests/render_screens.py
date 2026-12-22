"""Рендерит все экраны с тестовыми данными в PNG (для визуальной проверки без iPhone).

Запуск: .venv\\Scripts\\python.exe tests\\render_screens.py <папка_для_png>
"""

import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QObject, QPointF, Qt, QSettings, Signal  # noqa: E402
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.media import MediaItem  # noqa: E402
from app.ui import theme as T  # noqa: E402
from app.ui import window as window_module  # noqa: E402
from app.ui.window import MainWindow  # noqa: E402

# Отдельные настройки, чтобы не менять папку и размер окна настоящей программы.
window_module.APP_ID = "iPhoneToWindows-demo"


class FakeService(QObject):
    stateChanged = Signal(str, dict)
    deviceInfo = Signal(dict)
    scanProgress = Signal(int, object)
    scanFinished = Signal(int, object)
    galleryReady = Signal(list)
    thumbnailReady = Signal(str, QImage)
    exportProgress = Signal(dict)
    exportFinished = Signal(dict)

    def request_thumbnails(self, items): pass
    def start_export(self, o): pass
    def cancel_export(self): pass


PALETTES = [  # небо сверху, небо у горизонта, солнце, дальний план, ближний план
    ("#2B4C7E", "#F2B38A", "#FFE3B0", "#6D5C7A", "#231F2E"),
    ("#5B9BD5", "#DCEBF5", "#FFFFFF", "#7FA3A0", "#2F5233"),
    ("#1B2440", "#4A5C8C", "#F4F1DE", "#2C3A5E", "#0D1220"),
    ("#E08E5B", "#F7D9A8", "#FFF4D6", "#A9654A", "#4A2C2A"),
    ("#86B3C9", "#EDE6D6", "#FFFFFF", "#8FA58B", "#54704F"),
    ("#3D3A5C", "#D77A7A", "#FFD9A0", "#5E4663", "#1E1A2B"),
]


def fake_image(seed: int) -> QImage:
    """Нарисованный пейзаж вместо фотографии."""
    rnd = random.Random(seed * 7 + 3)
    top, low, sun, far, near = (QColor(c) for c in PALETTES[seed % len(PALETTES)])
    size = 384
    img = QImage(size, size, QImage.Format.Format_RGB888)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    sky = QLinearGradient(0, 0, 0, size * 0.7)
    sky.setColorAt(0, top)
    sky.setColorAt(1, low)
    p.fillRect(img.rect(), sky)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(sun)
    r = rnd.randint(16, 34)
    p.drawEllipse(QPointF(rnd.randint(70, size - 70), rnd.randint(80, 190)), r, r)
    layers = 4
    for n in range(layers):
        k = n / (layers - 1)
        p.setBrush(T.mix(far, near, k))
        level = size * (0.50 + 0.14 * n)
        amp = 42 - 8 * n
        ph1, ph2 = rnd.random() * 6.28, rnd.random() * 6.28
        f1, f2 = rnd.uniform(0.8, 1.6), rnd.uniform(2.2, 4.0)
        path = QPainterPath(QPointF(0, size))
        for x in range(0, size + 8, 8):
            u = x / size * 6.28
            path.lineTo(x, level - amp * math.sin(u * f1 + ph1) - amp * 0.35 * math.sin(u * f2 + ph2))
        path.lineTo(size, size)
        path.closeSubpath()
        p.drawPath(path)
    p.end()
    return img


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "shots")
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(T.dark_palette())
    app.setFont(T.font(13))
    app.setStyleSheet(T.STYLESHEET)

    demo = QSettings(window_module.APP_ID, window_module.APP_ID)
    demo.clear()
    demo.setValue("dest", r"D:\iPhone_Export" if sys.platform == "win32" else "/home/user/iPhone_Export")

    svc = FakeService()
    win = MainWindow(svc)
    win.resize(1240, 800)
    win.show()

    def pump(ms=350):
        end = time.monotonic() + ms / 1000
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)

    def shot(name):
        pump()
        win.grab().save(str(out / f"{name}.png"))
        print("saved", name)

    svc.stateChanged.emit("waiting", {"service": "running", "mux": True})
    shot("1_waiting")
    svc.stateChanged.emit("waiting", {"service": "stopped", "mux": False})
    shot("1b_waiting_service_stopped")
    svc.stateChanged.emit("trust", {})
    shot("2_trust")
    svc.stateChanged.emit("locked", {})
    shot("2b_locked")

    info = {"name": "Мой iPhone", "model": "iPhone 15 Pro", "ios": "18.1", "serial": "X",
            "battery": 82, "charging": False}
    svc.stateChanged.emit("ready", info)
    svc.scanProgress.emit(0, 0)
    shot("3a_workspace_loading")

    now = time.time()
    items = []
    rnd = random.Random(5)
    for i in range(36):
        ext = [".heic", ".heic", ".mov", ".jpg", ".heic", ".mp4"][i % 6]
        items.append(MediaItem(path=f"/DCIM/135APPLE/IMG_{9000 - i}{ext.upper()}", rel_dir="135APPLE",
                               name=f"IMG_{9000 - i}{ext.upper()}", ext=ext,
                               size=rnd.randint(12_000_000, 300_000_000) if ext in (".mov", ".mp4") else 2_800_000,
                               mtime=now - i * 3600, birthtime=now - i * 3600))
    svc.galleryReady.emit(items)
    svc.scanProgress.emit(312, 7 * 1024 ** 3)
    for i, it in enumerate(items[:14]):
        if not it.is_video or i % 4 == 2:
            svc.thumbnailReady.emit(it.path, fake_image(i))
    shot("3b_workspace_partial")
    for i, it in enumerate(items):
        if not it.is_video or i % 4 != 3:
            svc.thumbnailReady.emit(it.path, fake_image(i))
    svc.scanFinished.emit(850, 20 * 1024 ** 3)
    shot("3c_workspace_ready")

    ws = win.workspace
    ws._on_export()
    svc.exportProgress.emit({"done": 142, "total": 850, "current": "IMG_8842.HEIC", "bytes_done": 6 * 1024 ** 3,
                             "bytes_total": 20 * 1024 ** 3, "fraction": 0.3, "speed": 38.4 * 1024 ** 2, "eta": 252})
    shot("3d_exporting")
    svc.exportFinished.emit({"status": "done", "copied": 412, "converted": 380, "skipped": 58,
                             "errors": [], "bytes_transferred": 20 * 1024 ** 3, "elapsed": 545})
    shot("3e_summary")
    win.resize(1060, 700)
    shot("3f_min_size")
    win.close()


if __name__ == "__main__":
    main()
