"""Даты файла на компьютере.

Windows: дата изменения (os.utime) и дата создания (WinAPI SetFileTime).
Linux: только дата изменения. Дату создания файловые системы Linux менять не дают.
"""

from __future__ import annotations

import os
import sys

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _EPOCH_AS_FILETIME = 11644473600  # секунд между 1601-01-01 и 1970-01-01
    _HUNDREDS_OF_NS = 10_000_000

    FILE_WRITE_ATTRIBUTES = 0x0100
    FILE_SHARE_ALL = 0x1 | 0x2 | 0x4
    OPEN_EXISTING = 3
    FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    # Отдельный экземпляр kernel32, чтобы задать argtypes, не затрагивая ctypes.windll.kernel32 у других модулей.
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _CreateFileW = _kernel32.CreateFileW
    _CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    _CreateFileW.restype = wintypes.HANDLE

    _SetFileTime = _kernel32.SetFileTime
    _SetFileTime.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    _SetFileTime.restype = wintypes.BOOL

    _CloseHandle = _kernel32.CloseHandle
    _CloseHandle.argtypes = [wintypes.HANDLE]
    _CloseHandle.restype = wintypes.BOOL

    def _to_filetime(ts: float) -> wintypes.FILETIME:
        value = int(round((ts + _EPOCH_AS_FILETIME) * _HUNDREDS_OF_NS))
        value = max(value, 0)
        return wintypes.FILETIME(value & 0xFFFFFFFF, value >> 32)

    def _set_all_times(path: str, created: float, modified: float) -> None:
        handle = _CreateFileW(
            path, FILE_WRITE_ATTRIBUTES, FILE_SHARE_ALL, None,
            OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, None,
        )
        if handle is None or handle == INVALID_HANDLE_VALUE:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            c_time = _to_filetime(created)
            a_time = _to_filetime(modified)
            m_time = _to_filetime(modified)
            if not _SetFileTime(handle, ctypes.byref(c_time), ctypes.byref(a_time), ctypes.byref(m_time)):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _CloseHandle(handle)


def apply_file_times(path: str | os.PathLike, created: float, modified: float) -> None:
    """Прописывает дату изменения/доступа и дату создания файла."""
    path = os.fspath(path)
    if not modified:
        modified = created
    if not created:
        created = modified
    os.utime(path, (modified, modified))
    if sys.platform == "win32":
        _set_all_times(path, created, modified)
