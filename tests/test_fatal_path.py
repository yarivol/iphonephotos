"""Проверка обработки критических ошибок запуска в main.pyw (окно подменяется, чтобы не блокировать)."""

import importlib.machinery
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
calls = []

loader = importlib.machinery.SourceFileLoader("entry", str(ROOT / "main.pyw"))
spec = importlib.util.spec_from_loader("entry", loader)
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)
entry.platform_support.message_box = lambda text, title, icon=0x10: calls.append((text, title, icon))

log = Path(entry.ERROR_LOG)
backup = log.read_text(encoding="utf-8") if log.exists() else None

# Ломаем импорт приложения: модуль app.main выбрасывает ошибку при загрузке.
sys.modules["app.main"] = None  # import -> ImportError
rc = entry.main()

assert rc == 1, rc
assert calls and "Не удалось запустить" in calls[0][0] and calls[0][2] & 0x10, calls
text = log.read_text(encoding="utf-8")
assert "ImportError" in text or "ModuleNotFoundError" in text, text
print("message box:", calls[0][0].splitlines()[0])
print("error.log written: OK")

if backup is None:
    os.remove(log)
else:
    log.write_text(backup, encoding="utf-8")
print("FATAL PATH TEST PASSED")
