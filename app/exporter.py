"""Экспорт медиафайлов с iPhone через AFC: потоковое копирование, конвертация HEIC, даты файлов."""

from __future__ import annotations

import asyncio
import errno
import logging
import os
import time
from contextlib import aclosing
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pymobiledevice3.exceptions import AfcException
from pymobiledevice3.services.afc import AfcService

from .converter import heic_to_jpeg
from .filetimes import apply_file_times
from .media import MediaItem

log = logging.getLogger("iphone2win.export")

CHUNK = 4 * 1024 * 1024          # максимальный размер одного AFC-чтения
EMIT_INTERVAL = 0.1               # секунд между обновлениями прогресса
SPEED_WINDOW = 4.0                # окно усреднения скорости, секунд
ERROR_DISK_FULL = 112             # ERROR_DISK_FULL в Windows


@dataclass
class ExportOptions:
    dest: str
    keep_structure: bool = True
    skip_existing: bool = True


class DeviceLost(Exception):
    """Связь с iPhone потеряна во время экспорта."""


class ExportAborted(Exception):
    """Экспорт невозможно продолжить (например, закончилось место на диске)."""


def plan_targets(items: list[MediaItem], base: Path, keep_structure: bool) -> list[tuple[MediaItem, Path]]:
    """Сопоставляет каждому файлу путь назначения. Результат детерминирован, чтобы пропуск работал между запусками."""
    ordered = sorted(items, key=lambda i: i.path.lower())
    flat_counts: dict[str, int] = {}
    if not keep_structure:
        for it in ordered:
            key = it.output_name.lower()
            flat_counts[key] = flat_counts.get(key, 0) + 1

    used: set[str] = set()
    plan: list[tuple[MediaItem, Path]] = []
    for it in ordered:
        name = it.output_name
        if keep_structure:
            rel = Path(*it.rel_dir.split("/")) / name if it.rel_dir else Path(name)
        else:
            if flat_counts.get(name.lower(), 0) > 1 and it.rel_dir:
                name = f"{it.rel_dir.replace('/', '_')}_{name}"
            rel = Path(name)
        candidate = rel
        n = 1
        while str(candidate).lower() in used:
            candidate = rel.with_name(f"{rel.stem}_{n}{rel.suffix}")
            n += 1
        used.add(str(candidate).lower())
        plan.append((it, base / candidate))
    return plan


def _is_disk_full(e: OSError) -> bool:
    return e.errno == errno.ENOSPC or getattr(e, "winerror", None) == ERROR_DISK_FULL


def _remove_quietly(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


@dataclass
class ExportStats:
    total: int = 0
    done: int = 0
    copied: int = 0
    converted: int = 0
    skipped: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)
    bytes_total: int = 0
    bytes_done: int = 0
    bytes_transferred: int = 0
    current: str = ""
    message: str = ""


class Exporter:
    def __init__(self, afc: AfcService, items: list[MediaItem], options: ExportOptions,
                 emit: Callable[[dict], None]):
        self.afc = afc
        self.items = items
        self.opts = options
        self._emit_cb = emit
        self.stats = ExportStats()
        self._started = 0.0
        self._last_emit = 0.0
        self._samples: deque[tuple[float, int]] = deque()
        workers = max(2, min(4, (os.cpu_count() or 2) // 2))
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="heic")
        self._conv_slots = asyncio.Semaphore(workers)
        self._pending: set[asyncio.Task] = set()

    # ------------------------------------------------------------------ прогресс

    def _speed(self, now: float) -> float:
        while len(self._samples) > 2 and now - self._samples[0][0] > SPEED_WINDOW:
            self._samples.popleft()
        if len(self._samples) < 2:
            return 0.0
        t0, b0 = self._samples[0]
        t1, b1 = self._samples[-1]
        return (b1 - b0) / (t1 - t0) if t1 > t0 else 0.0

    def _emit(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_emit < EMIT_INTERVAL:
            return
        self._last_emit = now
        s = self.stats
        speed = self._speed(now)
        remaining = max(0, s.bytes_total - s.bytes_done)
        eta = remaining / speed if speed > 1024 else None
        if s.bytes_total:
            fraction = s.bytes_done / s.bytes_total
        else:
            fraction = s.done / s.total if s.total else 1.0
        self._emit_cb({
            "done": s.done, "total": s.total, "current": s.current,
            "bytes_done": s.bytes_done, "bytes_total": s.bytes_total,
            "fraction": min(1.0, fraction), "speed": speed, "eta": eta,
        })

    def _account(self, n: int) -> None:
        self.stats.bytes_done += n
        self.stats.bytes_transferred += n
        self._samples.append((time.monotonic(), self.stats.bytes_transferred))
        self._emit()

    def summary(self, status: str) -> dict:
        s = self.stats
        return {
            "status": status, "dest": self.opts.dest, "total": s.total, "done": s.done,
            "copied": s.copied, "converted": s.converted, "skipped": s.skipped,
            "errors": list(s.errors), "bytes_transferred": s.bytes_transferred,
            "elapsed": time.monotonic() - self._started if self._started else 0.0,
            "message": s.message,
        }

    # ------------------------------------------------------------------ основной цикл

    async def run(self) -> None:
        self._started = time.monotonic()
        base = Path(self.opts.dest)
        try:
            base.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise ExportAborted(f"Не удалось создать папку «{base}»: {e.strerror or e}") from e

        plan = plan_targets(self.items, base, self.opts.keep_structure)
        s = self.stats
        s.total = len(plan)
        s.bytes_total = sum(it.size for it, _ in plan)
        self._samples.append((time.monotonic(), 0))
        self._emit(force=True)

        try:
            for item, target in plan:
                s.current = item.name
                if self.opts.skip_existing and self._already_exported(item, target):
                    s.skipped += 1
                    s.done += 1
                    s.bytes_done += item.size
                    self._emit()
                    continue
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if item.is_heic:
                        await self._export_heic(item, target)
                    else:
                        await self._export_original(item, target)
                except (DeviceLost, ExportAborted):
                    raise
                except AfcException as e:
                    log.warning("AFC error on %s: %s", item.path, e)
                    s.errors.append((item.name, "iPhone не отдал файл"))
                    s.done += 1
                except OSError as e:
                    if _is_disk_full(e):
                        raise ExportAborted("Недостаточно места на диске") from e
                    log.warning("Write error on %s: %s", target, e)
                    s.errors.append((item.name, e.strerror or str(e)))
                    s.done += 1
                self._emit()
            s.current = ""
        finally:
            if self._pending:
                await asyncio.gather(*self._pending, return_exceptions=True)
            self._pool.shutdown(wait=False)
            self._emit(force=True)

    def _already_exported(self, item: MediaItem, target: Path) -> bool:
        try:
            st = target.stat()
        except OSError:
            return False
        if item.is_heic:
            return st.st_size > 0
        return st.st_size == item.size

    # ------------------------------------------------------------------ чтение с устройства

    async def _read_chunks(self, item: MediaItem):
        try:
            handle = await self.afc.fopen(item.path, "r")
        except AfcException:
            raise
        except Exception as e:
            raise DeviceLost(str(e)) from e
        try:
            got = 0
            while True:
                try:
                    chunk = await self.afc.fread(handle, CHUNK)
                except AfcException:
                    raise
                except Exception as e:
                    raise DeviceLost(str(e)) from e
                if not chunk:
                    break
                got += len(chunk)
                yield chunk
                if len(chunk) < CHUNK and got >= item.size:
                    break
        finally:
            try:
                await asyncio.shield(self.afc.fclose(handle))
            except BaseException:
                pass

    async def _export_original(self, item: MediaItem, target: Path) -> None:
        part = target.with_name(target.name + ".part")
        ok = False
        try:
            with open(part, "wb") as f:
                async with aclosing(self._read_chunks(item)) as chunks:
                    async for chunk in chunks:
                        f.write(chunk)
                        self._account(len(chunk))
            os.replace(part, target)
            ok = True
        finally:
            if not ok:
                _remove_quietly(part)
        apply_file_times(target, item.birthtime, item.mtime)
        self.stats.copied += 1
        self.stats.done += 1

    async def _export_heic(self, item: MediaItem, target: Path) -> None:
        buf = bytearray()
        async with aclosing(self._read_chunks(item)) as chunks:
            async for chunk in chunks:
                buf += chunk
                self._account(len(chunk))
        data = bytes(buf)
        del buf
        await self._conv_slots.acquire()
        task = asyncio.create_task(self._convert(item, target, data))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def _convert(self, item: MediaItem, target: Path, data: bytes) -> None:
        loop = asyncio.get_running_loop()
        try:
            result = await asyncio.shield(loop.run_in_executor(self._pool, _convert_job, item, target, data))
        except Exception as e:  # pragma: no cover - защитная ветка
            log.exception("Conversion crashed for %s", item.path)
            result = ("error", str(e))
        finally:
            self._conv_slots.release()
        kind, msg = result
        s = self.stats
        if kind == "converted":
            s.converted += 1
        elif kind == "fallback":
            s.copied += 1
            s.errors.append((item.name, msg))
        else:
            s.errors.append((item.name, msg))
        s.done += 1
        self._emit()


def _convert_job(item: MediaItem, target: Path, data: bytes) -> tuple[str, str]:
    """Выполняется в пуле потоков. Пишет JPEG атомарно и выставляет даты."""
    part = target.with_name(target.name + ".part")
    try:
        heic_to_jpeg(data, part)
        os.replace(part, target)
        apply_file_times(target, item.birthtime, item.mtime)
        return "converted", ""
    except Exception as e:
        _remove_quietly(part)
        log.warning("HEIC conversion failed for %s: %s", item.path, e)
        # Чтобы снимок не потерялся, сохраняем оригинал HEIC рядом.
        original = target.with_name(item.name)
        try:
            with open(original, "wb") as f:
                f.write(data)
            apply_file_times(original, item.birthtime, item.mtime)
            return "fallback", "не удалось конвертировать, сохранён оригинал HEIC"
        except OSError as e2:
            return "error", e2.strerror or str(e2)
