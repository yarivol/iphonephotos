# PyInstaller: один .exe для Windows, папка для Linux (из неё собираются AppImage и tar.gz).
# Запуск из корня репозитория: pyinstaller packaging/app.spec
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
WINDOWS = sys.platform == "win32"
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "app/__init__.py").read_text(encoding="utf-8")).group(1)

a = Analysis(
    [str(ROOT / "main.pyw")],
    pathex=[str(ROOT)],
    excludes=["tkinter", "IPython", "jedi", "matplotlib", "numpy", "pytest"],
)
if not WINDOWS:
    # Эти библиотеки есть в любом настольном Linux, а их старые копии конфликтуют с системными
    # настройками шрифтов и видеодрайверами на новых дистрибутивах.
    SYSTEM_LIBS = ("libfontconfig.so", "libfreetype.so", "libstdc++.so", "libgcc_s.so")
    a.binaries = [b for b in a.binaries if not Path(b[0]).name.startswith(SYSTEM_LIBS)]
pyz = PYZ(a.pure)

if WINDOWS:
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
    )
    numbers = tuple(int(x) for x in VERSION.split(".")) + (0,)
    version = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable("041904B0", [
                StringStruct("FileDescription", "iPhone to Windows"),
                StringStruct("ProductName", "iPhone to Windows"),
                StringStruct("FileVersion", VERSION),
                StringStruct("ProductVersion", VERSION),
                StringStruct("OriginalFilename", "iPhoneToWindows.exe"),
                StringStruct("LegalCopyright", "yarivol, GPL-3.0"),
            ])]),
            VarFileInfo([VarStruct("Translation", [0x0419, 0x04B0])]),
        ],
    )
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="iPhoneToWindows", console=False, upx=False,
              icon=str(ROOT / "assets/icon.ico"), version=version)
else:
    exe = EXE(pyz, a.scripts, exclude_binaries=True, name="iphone-to-linux", console=False, upx=False)
    COLLECT(exe, a.binaries, a.datas, name="iphone-to-linux", upx=False)
