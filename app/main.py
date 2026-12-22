"""Сборка приложения: QApplication, тема, журнал, обработка исключений."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import tempfile
import threading
import traceback
from datetime import datetime
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QLockFile, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from . import APP_ID, APP_NAME, DESKTOP_ID
from .platform_support import IS_WINDOWS, data_dir, message_box
from .ui import theme as T


def _setup_logging() -> None:
    handler = RotatingFileHandler(data_dir() / "app.log", maxBytes=1_000_000,
                                  backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.WARNING)
    logging.getLogger("iphone2win").setLevel(logging.INFO)


def _install_excepthooks(error_log: str) -> None:
    shown: set[str] = set()

    def write(text: str) -> None:
        try:
            with open(error_log, "a", encoding="utf-8") as f:
                f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}\n")
        except OSError:
            pass

    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            return
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        write(text)
        logging.getLogger("iphone2win").error("Unhandled exception:\n%s", text)
        key = f"{exc_type.__name__}:{exc}"
        if key not in shown:
            shown.add(key)
            message_box(f"Произошла непредвиденная ошибка:\n\n{exc_type.__name__}: {exc}\n\n"
                         f"Подробности записаны в {error_log}", APP_NAME, icon=0x30)

    def thread_hook(args):
        if args.exc_type is SystemExit:
            return
        text = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        write(f"(поток {args.thread.name if args.thread else '?'})\n{text}")

    sys.excepthook = hook
    threading.excepthook = thread_hook


def run(error_log: str) -> int:
    _setup_logging()
    _install_excepthooks(error_log)
    if IS_WINDOWS:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ID)
    app.setDesktopFileName(DESKTOP_ID)
    app.setStyle("Fusion")
    app.setPalette(T.dark_palette())
    app.setFont(T.font(13))
    app.setStyleSheet(T.STYLESHEET)

    lock = QLockFile(os.path.join(tempfile.gettempdir(), f"{APP_ID}.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(200):
        message_box("Программа уже запущена.", APP_NAME, icon=0x40)
        return 0

    # Импорт здесь, чтобы ошибки зависимостей попадали в общий обработчик запуска.
    from .device import DeviceService
    from .ui.window import MainWindow

    service = DeviceService()
    window = MainWindow(service)
    window.show()
    service.start()
    if "--smoke-test" in sys.argv:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(int(os.environ.get("SMOKE_MS", "4000")), app.quit)
    try:
        return app.exec()
    finally:
        service.stop()
        lock.unlock()
