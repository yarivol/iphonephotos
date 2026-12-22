"""Модель медиафайла на iPhone и вспомогательное форматирование."""

from __future__ import annotations

import posixpath
from dataclasses import dataclass
from datetime import datetime

DCIM_ROOT = "/DCIM"

ORIGINAL_EXT = {".mov", ".mp4", ".jpg", ".jpeg", ".png", ".gif"}
VIDEO_EXT = {".mov", ".mp4"}
HEIC_EXT = {".heic", ".heif"}
SKIP_EXT = {".aae"}


def media_ext(name: str) -> str | None:
    """Возвращает расширение в нижнем регистре, если файл нужно экспортировать."""
    ext = posixpath.splitext(name)[1].lower()
    if ext in ORIGINAL_EXT or ext in HEIC_EXT:
        return ext
    return None


@dataclass(frozen=True, slots=True)
class MediaItem:
    path: str        # полный путь в AFC, например /DCIM/100APPLE/IMG_0001.HEIC
    rel_dir: str     # путь папки относительно /DCIM, например 100APPLE
    name: str        # IMG_0001.HEIC
    ext: str         # .heic
    size: int        # байты
    mtime: float     # unix-время изменения (из afc.stat)
    birthtime: float  # unix-время создания (из afc.stat)

    @property
    def is_video(self) -> bool:
        return self.ext in VIDEO_EXT

    @property
    def is_heic(self) -> bool:
        return self.ext in HEIC_EXT

    @property
    def format_label(self) -> str:
        return self.ext[1:].upper()

    @property
    def output_name(self) -> str:
        if self.is_heic:
            return posixpath.splitext(self.name)[0] + ".jpg"
        return self.name

    @property
    def capture_time(self) -> float:
        return self.birthtime or self.mtime


def newest_first(items: list[MediaItem], limit: int | None = None) -> list[MediaItem]:
    ordered = sorted(items, key=lambda i: (i.capture_time, i.path), reverse=True)
    return ordered[:limit] if limit else ordered


# ---------------------------------------------------------------- форматирование

NBSP = " "


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", NBSP)


def fmt_gb(size: int) -> str:
    gb = size / 1024 ** 3
    digits = 2 if gb < 10 else 1
    return f"{gb:.{digits}f}".replace(".", ",") + f"{NBSP}ГБ"


def fmt_size(size: int) -> str:
    if size >= 1024 ** 3:
        return fmt_gb(size)
    if size >= 1024 ** 2:
        mb = size / 1024 ** 2
        return (f"{mb:.0f}" if mb >= 100 else f"{mb:.1f}").replace(".", ",") + f"{NBSP}МБ"
    kb = max(1, round(size / 1024))
    return f"{kb}{NBSP}КБ"


def fmt_speed(bps: float) -> str:
    mbs = bps / 1024 ** 2
    return f"{mbs:.1f}".replace(".", ",") + f"{NBSP}МБ/с"


def fmt_duration(seconds: float) -> str:
    s = int(round(seconds))
    if s < 60:
        return f"{max(s, 1)}{NBSP}с"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m}{NBSP}мин {s:02d}{NBSP}с"
    h, m = divmod(m, 60)
    return f"{h}{NBSP}ч {m:02d}{NBSP}мин"


def fmt_date(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%d.%m.%Y, %H:%M")
    except (OSError, OverflowError, ValueError):
        return ""


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n) % 100
    if 11 <= n <= 14:
        return many
    n %= 10
    if n == 1:
        return one
    if 2 <= n <= 4:
        return few
    return many


def files_word(n: int) -> str:
    return plural(n, "файл", "файла", "файлов")
