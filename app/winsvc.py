"""Состояние службы, через которую компьютер видит iPhone.

Windows: Apple Mobile Device Service, опрашивается через Service Control Manager.
Linux: демон usbmuxd. Его запускает udev при подключении телефона и он сам завершается после
отключения, поэтому неработающий usbmuxd без телефона считается нормой.
"""

from __future__ import annotations

import os
import shutil
import sys

RUNNING = "running"
STOPPED = "stopped"
MISSING = "missing"
UNKNOWN = "unknown"
IDLE = "idle"  # Linux: usbmuxd установлен и ждёт телефон

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    SERVICE_NAME = "Apple Mobile Device Service"

    SC_MANAGER_CONNECT = 0x0001
    SERVICE_QUERY_STATUS = 0x0004
    SERVICE_RUNNING = 0x00000004
    ERROR_SERVICE_DOES_NOT_EXIST = 1060

    class _ServiceStatus(ctypes.Structure):
        _fields_ = [
            ("dwServiceType", wintypes.DWORD),
            ("dwCurrentState", wintypes.DWORD),
            ("dwControlsAccepted", wintypes.DWORD),
            ("dwWin32ExitCode", wintypes.DWORD),
            ("dwServiceSpecificExitCode", wintypes.DWORD),
            ("dwCheckPoint", wintypes.DWORD),
            ("dwWaitHint", wintypes.DWORD),
        ]

    _advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    _OpenSCManagerW = _advapi.OpenSCManagerW
    _OpenSCManagerW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    _OpenSCManagerW.restype = wintypes.HANDLE
    _OpenServiceW = _advapi.OpenServiceW
    _OpenServiceW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD]
    _OpenServiceW.restype = wintypes.HANDLE
    _QueryServiceStatus = _advapi.QueryServiceStatus
    _QueryServiceStatus.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ServiceStatus)]
    _QueryServiceStatus.restype = wintypes.BOOL
    _CloseServiceHandle = _advapi.CloseServiceHandle
    _CloseServiceHandle.argtypes = [wintypes.HANDLE]
    _CloseServiceHandle.restype = wintypes.BOOL

    def apple_service_status() -> str:
        scm = _OpenSCManagerW(None, None, SC_MANAGER_CONNECT)
        if not scm:
            return UNKNOWN
        try:
            svc = _OpenServiceW(scm, SERVICE_NAME, SERVICE_QUERY_STATUS)
            if not svc:
                return MISSING if ctypes.get_last_error() == ERROR_SERVICE_DOES_NOT_EXIST else UNKNOWN
            try:
                status = _ServiceStatus()
                if not _QueryServiceStatus(svc, ctypes.byref(status)):
                    return UNKNOWN
                return RUNNING if status.dwCurrentState == SERVICE_RUNNING else STOPPED
            finally:
                _CloseServiceHandle(svc)
        finally:
            _CloseServiceHandle(scm)
else:
    SERVICE_NAME = "usbmuxd"
    _SOCKET = "/var/run/usbmuxd"
    _USB_DEVICES = "/sys/bus/usb/devices"
    _APPLE_VENDOR = "05ac"

    def _iphone_on_usb() -> bool:
        """Есть ли на шине телефон или планшет Apple (idProduct 12xx), даже если usbmuxd не работает."""
        try:
            names = os.listdir(_USB_DEVICES)
        except OSError:
            return False
        for name in names:
            try:
                with open(f"{_USB_DEVICES}/{name}/idVendor") as f:
                    vendor = f.read().strip()
                with open(f"{_USB_DEVICES}/{name}/idProduct") as f:
                    product = f.read().strip()
            except OSError:
                continue
            if vendor == _APPLE_VENDOR and product.startswith("12"):
                return True
        return False

    def apple_service_status() -> str:
        if os.path.exists(_SOCKET):
            return RUNNING
        if not shutil.which("usbmuxd", path=os.environ.get("PATH", "") + ":/usr/sbin:/sbin:/usr/local/sbin"):
            return MISSING
        return STOPPED if _iphone_on_usb() else IDLE
