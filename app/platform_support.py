"""Всё, что различается в Windows и Linux: папка журналов, открытие папок, системные сообщения."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
IS_FROZEN = bool(getattr(sys, "frozen", False))
_APP_DIR = "iPhoneToWindows" if IS_WINDOWS else "iphone-to-linux"


def data_dir() -> Path:
    """Куда писать app.log и error.log.

    При запуске из исходников это папка программы. Собранный файл распаковывается во временную
    папку, которая удаляется при выходе, поэтому для него берётся папка в профиле пользователя.
    """
    if not IS_FROZEN:
        return Path(__file__).resolve().parents[1]
    if IS_WINDOWS:
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    else:
        root = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    path = Path(root) / _APP_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def _system_env() -> dict[str, str]:
    """Окружение без путей к библиотекам из сборки: иначе системные программы загрузят чужие .so."""
    env = dict(os.environ)
    if IS_FROZEN:
        for key in ("LD_LIBRARY_PATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
            original = env.pop(key + "_ORIG", None)
            env.pop(key, None)
            if original:
                env[key] = original
    return env


def open_path(path: str) -> None:
    if IS_WINDOWS:
        os.startfile(path)
    else:
        subprocess.Popen(["xdg-open", path], env=_system_env(), start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def message_box(text: str, title: str, icon: int = 0x10) -> None:
    """Системное окно с сообщением. icon: 0x10 ошибка, 0x30 предупреждение, 0x40 информация."""
    if IS_WINDOWS:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, icon | 0x00010000)  # MB_SETFOREGROUND
        except Exception:
            pass
        return
    print(f"{title}: {text}", file=sys.__stderr__ or sys.stderr)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        app = QApplication.instance() or QApplication(sys.argv[:1])  # noqa: F841  (держим ссылку)
        kind = {0x10: QMessageBox.Icon.Critical, 0x30: QMessageBox.Icon.Warning}
        QMessageBox(kind.get(icon, QMessageBox.Icon.Information), title, text).exec()
    except Exception:
        pass
