"""Фоновая работа с iPhone через usbmuxd (в Windows это Apple Mobile Device Service) и AFC.

Вся сетевая часть pymobiledevice3 асинхронная, поэтому DeviceService держит собственный
asyncio-цикл в отдельном потоке. Интерфейс получает события только через Qt-сигналы
(доставляются в GUI-поток очередью), а команды отправляет через run_coroutine_threadsafe.
"""

from __future__ import annotations

import asyncio
import logging
import os
import posixpath
import shutil
import sqlite3
import tempfile
import threading
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from pymobiledevice3 import usbmux
from pymobiledevice3.exceptions import (
    AfcException,
    ConnectionFailedToUsbmuxdError,
    PasswordRequiredError,
    PyMobileDevice3Exception,
    UserDeniedPairingError,
)
from pymobiledevice3.lockdown import LockdownClient, create_using_usbmux
from pymobiledevice3.services.afc import AfcService

from . import winsvc
from .converter import make_thumbnail
from .exporter import DeviceLost, ExportAborted, Exporter, ExportOptions
from .media import DCIM_ROOT, MediaItem, media_ext, newest_first

log = logging.getLogger("iphone2win.device")

GALLERY_SIZE = 36
THUMB_PX = 384
POLL_INTERVAL = 1.0
BATTERY_INTERVAL = 60.0
STAT_CONCURRENCY = 48
THUMB_CONCURRENCY = 3
PHOTOS_DB_DIR = "/PhotoData"
PHOTOS_DB_FILES = ("Photos.sqlite", "Photos.sqlite-wal", "Photos.sqlite-shm")


class State:
    WAITING = "waiting"        # устройства нет (payload: service, mux)
    CONNECTING = "connecting"  # устройство найдено, идёт подключение
    TRUST = "trust"            # ждём «Доверять» на телефоне
    LOCKED = "locked"          # телефон заблокирован
    DENIED = "denied"          # пользователь нажал «Не доверять»
    ERROR = "error"            # ошибка подключения, будет повтор (payload: message)
    READY = "ready"            # подключено (payload: информация об устройстве)


def friendly_error(e: BaseException) -> str:
    if isinstance(e, ConnectionFailedToUsbmuxdError):
        return f"Служба {winsvc.SERVICE_NAME} не отвечает."
    if isinstance(e, PasswordRequiredError):
        return "iPhone заблокирован. Разблокируйте экран."
    text = str(e).strip() or type(e).__name__
    return text if len(text) < 220 else text[:217] + "..."


@dataclass
class _Session:
    serial: str
    lockdown: LockdownClient | None = None
    afc: AfcService | None = None
    afc_thumb: AfcService | None = None
    items: list[MediaItem] = field(default_factory=list)
    scan_done: bool = False
    info: dict = field(default_factory=dict)
    main_task: asyncio.Task | None = None
    battery_task: asyncio.Task | None = None
    thumb_task: asyncio.Task | None = None
    export_task: asyncio.Task | None = None
    export_cancel_reason: str | None = None


class DeviceService(QObject):
    stateChanged = Signal(str, dict)
    deviceInfo = Signal(dict)
    scanProgress = Signal(int, object)      # количество, байты
    scanFinished = Signal(int, object)
    galleryReady = Signal(list)             # list[MediaItem], новые сверху
    thumbnailReady = Signal(str, QImage)    # путь на устройстве, миниатюра
    exportProgress = Signal(dict)
    exportFinished = Signal(dict)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._session: _Session | None = None
        self._monitor_task: asyncio.Task | None = None
        self._last_state: tuple | None = None

    # ================================================================ API для GUI-потока

    def start(self) -> None:
        if self._thread:
            return
        self._thread = threading.Thread(target=self._thread_main, name="device-loop", daemon=True)
        self._thread.start()
        self._ready.wait(5)

    def stop(self) -> None:
        loop = self._loop
        if not loop or not loop.is_running():
            return
        fut = asyncio.run_coroutine_threadsafe(self._shutdown(), loop)
        try:
            fut.result(timeout=5)
        except Exception:
            pass
        loop.call_soon_threadsafe(loop.stop)
        if self._thread:
            self._thread.join(timeout=5)

    def request_thumbnails(self, items: list[MediaItem]) -> None:
        self._submit(self._request_thumbnails(list(items)))

    def start_export(self, options: ExportOptions) -> None:
        self._submit(self._start_export(options))

    def cancel_export(self) -> None:
        self._submit(self._cancel_export())

    def _submit(self, coro) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(coro, self._loop)
        else:
            coro.close()

    # ================================================================ цикл в фоне

    def _thread_main(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.set_exception_handler(self._loop_exception)
        self._loop = loop
        self._monitor_task = loop.create_task(self._monitor())
        self._ready.set()
        try:
            loop.run_forever()
        finally:
            pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
            for t in pending:
                t.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.close()

    @staticmethod
    def _loop_exception(loop, context) -> None:
        exc = context.get("exception")
        if isinstance(exc, (ConnectionError, PyMobileDevice3Exception, asyncio.CancelledError)):
            log.debug("background: %s", context.get("message"))
            return
        log.error("asyncio: %s", context.get("message"), exc_info=exc)

    async def _shutdown(self) -> None:
        if self._monitor_task:
            self._monitor_task.cancel()
        await self._end_session("shutdown")

    def _emit_state(self, state: str, payload: dict | None = None) -> None:
        payload = payload or {}
        key = (state, tuple(sorted((k, str(v)) for k, v in payload.items())))
        if key == self._last_state:
            return
        self._last_state = key
        self.stateChanged.emit(state, payload)

    # ---------------------------------------------------------------- мониторинг USB

    async def _monitor(self) -> None:
        while True:
            mux_ok = True
            device = None
            try:
                devices = await asyncio.wait_for(usbmux.list_devices(), timeout=5)
                usb = [d for d in devices if getattr(d, "connection_type", "") == "USB"]
                device = usb[0] if usb else None
            except asyncio.CancelledError:
                raise
            except Exception as e:
                mux_ok = False
                log.debug("usbmux unavailable: %s", e)

            s = self._session
            if s and (device is None or device.serial != s.serial):
                await self._end_session("disconnected")
            if device and not self._session:
                self._begin_session(device.serial)
            if not self._session:
                service = await asyncio.to_thread(winsvc.apple_service_status)
                self._emit_state(State.WAITING, {"service": service, "mux": mux_ok})
            await asyncio.sleep(POLL_INTERVAL)

    def _begin_session(self, serial: str) -> None:
        log.info("device attached: %s", serial)
        s = _Session(serial=serial)
        self._session = s
        s.main_task = asyncio.create_task(self._session_main(s))

    async def _end_session(self, reason: str) -> None:
        s = self._session
        if not s:
            return
        self._session = None
        log.info("session end (%s): %s", reason, s.serial)
        if s.export_task and not s.export_task.done():
            s.export_cancel_reason = reason
        tasks = [t for t in (s.main_task, s.battery_task, s.thumb_task, s.export_task) if t and not t.done()]
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=10)
        for svc in (s.afc_thumb, s.afc):
            if svc is not None:
                try:
                    await asyncio.wait_for(svc.aclose(), timeout=3)
                except BaseException:
                    pass
        if s.lockdown is not None:
            try:
                await asyncio.wait_for(s.lockdown.close(), timeout=3)
            except BaseException:
                pass

    # ---------------------------------------------------------------- подключение / доверие

    async def _session_main(self, s: _Session) -> None:
        self._emit_state(State.CONNECTING)
        while self._session is s:
            try:
                connected = await self._establish(s)
                if not connected:
                    return
                s.info = await self._read_info(s.lockdown)
                self._emit_state(State.READY, s.info)
                s.battery_task = asyncio.create_task(self._battery_loop(s))
                await self._scan(s)
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("connection attempt failed: %r", e)
                await self._close_session_services(s)
                if self._session is not s:
                    return
                self._emit_state(State.ERROR, {"message": friendly_error(e)})
                await asyncio.sleep(3)

    async def _close_session_services(self, s: _Session) -> None:
        for name in ("afc_thumb", "afc"):
            svc = getattr(s, name)
            setattr(s, name, None)
            if svc is not None:
                try:
                    await svc.aclose()
                except BaseException:
                    pass
        if s.lockdown is not None:
            try:
                await s.lockdown.close()
            except BaseException:
                pass
            s.lockdown = None

    async def _establish(self, s: _Session) -> bool:
        """Создаёт lockdown-сессию, при необходимости проводит сопряжение и открывает AFC."""
        while self._session is s:
            try:
                ld = await create_using_usbmux(serial=s.serial, autopair=False, connection_type="USB")
            except PasswordRequiredError:
                self._emit_state(State.LOCKED)
                await asyncio.sleep(1.5)
                continue
            s.lockdown = ld

            if not ld.paired:
                self._emit_state(State.TRUST)
                try:
                    await ld.pair(timeout=None)   # ждёт нажатия «Доверять» сколько потребуется
                except PasswordRequiredError:
                    await self._close_session_services(s)
                    self._emit_state(State.LOCKED)
                    await asyncio.sleep(1.5)
                    continue
                except UserDeniedPairingError:
                    await self._close_session_services(s)
                    self._emit_state(State.DENIED)
                    return False  # ждём, пока кабель переподключат
                if not await ld.validate_pairing():
                    await self._close_session_services(s)
                    await asyncio.sleep(1)
                    continue
                self._emit_state(State.CONNECTING)

            try:
                afc = AfcService(ld)
                await afc.__aenter__()
            except PasswordRequiredError:
                await self._close_session_services(s)
                self._emit_state(State.LOCKED)
                await asyncio.sleep(1.5)
                continue
            s.afc = afc
            return True
        return False

    async def _read_info(self, ld: LockdownClient) -> dict:
        values = ld.all_values or {}
        try:
            model = ld.display_name or values.get("ProductType") or "iPhone"
        except Exception:
            model = values.get("ProductType") or "iPhone"
        info = {
            "name": values.get("DeviceName") or model,
            "model": model,
            "ios": values.get("ProductVersion") or "",
            "serial": ld.udid or "",
            "battery": None,
            "charging": False,
        }
        info.update(await self._read_battery(ld))
        return info

    @staticmethod
    async def _read_battery(ld: LockdownClient) -> dict:
        try:
            b = await asyncio.wait_for(ld.get_value("com.apple.mobile.battery"), timeout=5) or {}
            return {"battery": b.get("BatteryCurrentCapacity"), "charging": bool(b.get("BatteryIsCharging"))}
        except asyncio.CancelledError:
            raise
        except Exception:
            return {}

    async def _battery_loop(self, s: _Session) -> None:
        while self._session is s:
            await asyncio.sleep(BATTERY_INTERVAL)
            if s.lockdown is None:
                return
            upd = await self._read_battery(s.lockdown)
            if upd:
                s.info.update(upd)
                self.deviceInfo.emit(dict(s.info))

    # ---------------------------------------------------------------- сканирование /DCIM

    async def _scan(self, s: _Session) -> None:
        afc = s.afc
        items: list[MediaItem] = []
        total_bytes = 0
        sem = asyncio.Semaphore(STAT_CONCURRENCY)
        last_emit = 0.0
        gallery_keys: tuple = ()

        async def stat_one(path: str):
            async with sem:
                try:
                    return path, await afc.stat(path)
                except AfcException:
                    return path, None

        def publish_gallery() -> None:
            nonlocal gallery_keys
            top = newest_first(items, GALLERY_SIZE)
            keys = tuple(i.path for i in top)
            if keys != gallery_keys:
                gallery_keys = keys
                self.galleryReady.emit(top)

        try:
            await afc.stat(DCIM_ROOT)
            stack = [DCIM_ROOT]
        except AfcException:
            stack = []

        # Снимки из «Недавно удалённых» физически лежат в DCIM ещё 30 дней:
        # отличить их можно только по медиатеке Photos.sqlite.
        trashed = await self._load_trashed_keys(afc)

        while stack:
            directory = stack.pop()
            try:
                names = await afc.listdir(directory)
            except AfcException as e:
                log.warning("cannot list %s: %s", directory, e)
                continue
            names = [n for n in names if n not in (".", "..", "")]
            results = await asyncio.gather(*(stat_one(posixpath.join(directory, n)) for n in names))
            subdirs: list[str] = []
            for path, st in results:
                if st is None:
                    continue
                if st.get("st_ifmt") == "S_IFDIR":
                    subdirs.append(path)
                    continue
                name = posixpath.basename(path)
                ext = media_ext(name)
                if not ext:
                    continue  # .AAE и прочие служебные файлы
                rel = posixpath.relpath(directory, DCIM_ROOT)
                if trashed and _asset_key("" if rel == "." else rel, name) in trashed:
                    continue
                item = MediaItem(
                    path=path,
                    rel_dir="" if rel == "." else rel,
                    name=name,
                    ext=ext,
                    size=int(st.get("st_size", 0)),
                    mtime=_ts(st.get("st_mtime")),
                    birthtime=_ts(st.get("st_birthtime")),
                )
                items.append(item)
                total_bytes += item.size
            # Папки сортируются так, чтобы первой обходилась самая новая (например, 135APPLE).
            stack.extend(sorted(subdirs, key=str.lower))

            now = time.monotonic()
            if now - last_emit > 0.25:
                last_emit = now
                self.scanProgress.emit(len(items), total_bytes)
            if not gallery_keys and len(items) >= GALLERY_SIZE:
                publish_gallery()

        s.items = items
        s.scan_done = True
        publish_gallery()
        self.scanFinished.emit(len(items), total_bytes)
        log.info("scan finished: %d files, %d bytes", len(items), total_bytes)

    @staticmethod
    async def _load_trashed_keys(afc: AfcService) -> set[tuple[str, str]]:
        """Ключи (папка, имя без расширения) ассетов из корзины «Фото». Пустое множество, если БД недоступна."""
        tmp = tempfile.mkdtemp(prefix="i2w_photos_")
        try:
            for name in PHOTOS_DB_FILES:
                try:
                    data = await afc.get_file_contents(f"{PHOTOS_DB_DIR}/{name}")
                except AfcException:
                    if name == PHOTOS_DB_FILES[0]:
                        return set()
                    continue
                with open(os.path.join(tmp, name), "wb") as f:
                    f.write(data)
            keys = await asyncio.to_thread(_query_trashed, os.path.join(tmp, PHOTOS_DB_FILES[0]))
            log.info("Photos.sqlite: %d trashed assets", len(keys))
            return keys
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("cannot read Photos.sqlite, trashed photos will not be filtered: %r", e)
            return set()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---------------------------------------------------------------- миниатюры

    async def _request_thumbnails(self, items: list[MediaItem]) -> None:
        s = self._session
        if not s or s.lockdown is None:
            return
        if s.thumb_task and not s.thumb_task.done():
            s.thumb_task.cancel()
        s.thumb_task = asyncio.create_task(self._load_thumbnails(s, items))

    async def _load_thumbnails(self, s: _Session, items: list[MediaItem]) -> None:
        if s.afc_thumb is None:
            # Отдельное AFC-соединение, чтобы превью не мешали сканированию и экспорту.
            afc = AfcService(s.lockdown)
            await afc.__aenter__()
            s.afc_thumb = afc
        sem = asyncio.Semaphore(THUMB_CONCURRENCY)

        async def one(item: MediaItem) -> None:
            async with sem:
                if self._session is not s:
                    return
                try:
                    img = await self._thumbnail_for(s.afc_thumb, item)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    log.debug("thumbnail failed for %s: %r", item.path, e)
                    return
                if img is not None and self._session is s:
                    self.thumbnailReady.emit(item.path, img)

        await asyncio.gather(*(one(i) for i in items))

    async def _thumbnail_for(self, afc: AfcService, item: MediaItem) -> QImage | None:
        if item.is_video:
            data = await self._video_poster(afc, item)
            if data is None:
                return None
        else:
            data = await afc.get_file_contents(item.path)
        rgb, w, h = await asyncio.to_thread(make_thumbnail, data, THUMB_PX)
        return QImage(rgb, w, h, w * 3, QImage.Format.Format_RGB888).copy()

    @staticmethod
    async def _video_poster(afc: AfcService, item: MediaItem) -> bytes | None:
        """Кадр-обложка видео из кэша миниатюр «Фото» на iPhone (если доступен через AFC)."""
        base = f"/PhotoData/Thumbnails/V2{item.path}"
        try:
            names = await asyncio.wait_for(afc.listdir(base), timeout=3)
        except Exception:
            return None
        jpgs = sorted((n for n in names if n.lower().endswith(".jpg")), reverse=True)
        for name in jpgs:
            try:
                return await asyncio.wait_for(afc.get_file_contents(posixpath.join(base, name)), timeout=5)
            except Exception:
                continue
        return None

    # ---------------------------------------------------------------- экспорт

    async def _start_export(self, options: ExportOptions) -> None:
        s = self._session
        if not s or not s.scan_done or s.afc is None:
            return
        if s.export_task and not s.export_task.done():
            return
        s.export_cancel_reason = None
        s.export_task = asyncio.create_task(self._export(s, options))

    async def _cancel_export(self) -> None:
        s = self._session
        if s and s.export_task and not s.export_task.done():
            s.export_cancel_reason = "cancelled"
            s.export_task.cancel()

    async def _export(self, s: _Session, options: ExportOptions) -> None:
        exporter = Exporter(s.afc, list(s.items), options, self.exportProgress.emit)
        status = "done"
        try:
            await exporter.run()
            if exporter.stats.errors:
                status = "done_with_errors"
        except asyncio.CancelledError:
            status = s.export_cancel_reason or "cancelled"
            if status == "shutdown":
                status = "cancelled"
        except DeviceLost:
            status = "disconnected"
        except ExportAborted as e:
            status = "error"
            exporter.stats.message = str(e)
        except Exception as e:
            log.exception("export failed")
            status = "error"
            exporter.stats.message = friendly_error(e)
        self.exportFinished.emit(exporter.summary(status))


def _asset_key(rel_dir: str, filename: str) -> tuple[str, str]:
    """Один ключ для всех файлов ассета: IMG_0001.HEIC, IMG_0001.MOV (Live Photo), IMG_E0001.JPG (правка)."""
    stem = posixpath.splitext(filename)[0].lower()
    if stem.startswith("img_e") and stem[5:].isdigit():
        stem = "img_" + stem[5:]
    return rel_dir.lower(), stem


def _query_trashed(db_path: str) -> set[tuple[str, str]]:
    con = sqlite3.connect(db_path)  # -wal и -shm лежат рядом: SQLite применит свежие изменения
    try:
        rows = con.execute("SELECT ZDIRECTORY, ZFILENAME, ZTRASHEDSTATE FROM ZASSET").fetchall()
    finally:
        con.close()
    trashed, live = set(), set()
    for directory, filename, state in rows:
        if not directory or not filename:
            continue
        directory = str(directory)
        if not directory.upper().startswith("DCIM/"):
            continue
        key = _asset_key(directory[5:], str(filename))
        (trashed if state else live).add(key)
    return trashed - live  # если ключ есть и среди живых ассетов, файл не трогаем


def _ts(value) -> float:
    """afc.stat() отдаёт datetime (локальное время) — переводим в unix-время."""
    if value is None:
        return 0.0
    try:
        return float(value.timestamp())
    except AttributeError:
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0
    except (OSError, OverflowError, ValueError):
        return 0.0
