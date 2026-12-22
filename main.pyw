"""Точка входа. Запускается через pythonw.exe: любые критические ошибки старта
показываются системным окном и записываются в error.log."""

import os
import sys
import traceback
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import APP_NAME  # noqa: E402
from app import platform_support  # noqa: E402

ERROR_LOG = str(platform_support.data_dir() / "error.log")


def _write_log(text: str) -> None:
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}\n")
    except OSError:
        pass


def _fatal(headline: str) -> None:
    details = traceback.format_exc()
    _write_log(details)
    last = details.strip().splitlines()[-1] if details.strip() else "Неизвестная ошибка"
    text = f"{headline}\n\n{last}\n\nПолный текст ошибки записан в файл:\n{ERROR_LOG}"
    platform_support.message_box(text, APP_NAME)


def main() -> int:
    # У pythonw.exe нет консоли: stdout/stderr равны None, и запись в них уронила бы библиотеки.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    try:
        from app.main import run
    except BaseException:
        hint = "" if platform_support.IS_FROZEN else \
            "\nПопробуйте удалить папку .venv и установить зависимости заново."
        _fatal("Не удалось запустить приложение: ошибка при загрузке модулей." + hint)
        return 1

    try:
        return run(ERROR_LOG)
    except SystemExit:
        raise
    except BaseException:
        _fatal("Приложение завершилось из-за критической ошибки.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
