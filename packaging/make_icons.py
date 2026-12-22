"""Рисует assets/icon.png и assets/icon.ico той же функцией, что и иконку окна.

Запуск: python packaging/make_icons.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.ui.window import app_icon  # noqa: E402

app = QApplication([])
png = ROOT / "assets" / "icon.png"
app_icon().pixmap(256, 256).save(str(png))
Image.open(png).save(ROOT / "assets" / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
print("ok")
