@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
title iPhone to Windows

set "VENV=%~dp0.venv"
set "MARKER=%VENV%\.deps_installed"

rem ---------- 1. Python
set "PY="
where py >nul 2>&1 && py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY (
    python -c "import sys" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo.
    echo  [Ошибка] Python не найден.
    echo  Установите Python 3.11 или новее с https://www.python.org/downloads/
    echo  и отметьте пункт "Add python.exe to PATH" при установке.
    echo.
    pause
    exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
    echo.
    echo  [Ошибка] Нужен Python 3.11 или новее. Сейчас установлен:
    %PY% --version
    echo.
    pause
    exit /b 1
)

rem ---------- 2. Виртуальное окружение и зависимости
if not exist "%VENV%\Scripts\python.exe" (
    echo.
    echo  [1/3] Создаю виртуальное окружение .venv ...
    %PY% -m venv "%VENV%"
    if errorlevel 1 (
        echo  [Ошибка] Не удалось создать виртуальное окружение.
        pause
        exit /b 1
    )
)

if not exist "%MARKER%" (
    echo  [2/3] Обновляю pip ...
    "%VENV%\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check -q
    echo  [3/3] Устанавливаю зависимости из requirements.txt, это займёт пару минут ...
    "%VENV%\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check
    if errorlevel 1 (
        echo.
        echo  [Ошибка] Не удалось установить зависимости. Проверьте подключение к интернету
        echo  и запустите start.bat ещё раз.
        echo.
        pause
        exit /b 1
    )
    echo ok> "%MARKER%"
    echo.
    echo  Готово. Запускаю приложение ...
)

rem ---------- 3. Запуск без консольного окна
if not exist "%VENV%\Scripts\pythonw.exe" (
    echo  [Ошибка] В .venv нет pythonw.exe. Удалите папку .venv и запустите start.bat снова.
    pause
    exit /b 1
)
start "" "%VENV%\Scripts\pythonw.exe" "%~dp0main.pyw"
exit /b 0