"""Экран 3: рабочее пространство подключённого iPhone."""

from __future__ import annotations

import math
import os
from pathlib import Path

from PySide6.QtCore import QRectF, QSettings, QSize, QStandardPaths, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from ..exporter import ExportOptions
from ..media import (
    MediaItem, files_word, fmt_date, fmt_duration, fmt_gb, fmt_int, fmt_size, fmt_speed,
)
from ..platform_support import IS_WINDOWS, open_path
from . import theme as T
from .widgets import (
    BatteryGlyph, Button, Card, Divider, ElidedLabel, PhoneGlyph, ProgressBar, SkeletonBar,
    SkeletonClock, Spinner, ToggleRow, Tween,
)

SKELETON_TILES = 24


def default_export_dir() -> str:
    if IS_WINDOWS:
        pictures = Path(os.environ.get("USERPROFILE") or Path.home()) / "Pictures"
    else:  # папка может называться «Изображения», имя берётся из настроек системы
        pictures = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation))
    return str(pictures / "iPhone_Export")


def open_folder(path: str) -> None:
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        open_path(path)
    except OSError:
        pass


# ============================================================================ шапка

class StatBlock(QWidget):
    def __init__(self, caption: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.value = QLabel("")
        self.value.setObjectName("StatValue")
        self.skeleton = SkeletonBar(84, 22)
        self.caption = QLabel(caption)
        self.caption.setObjectName("Caption")
        self.icon_row = QHBoxLayout()
        self.icon_row.setSpacing(8)
        self.icon_row.setContentsMargins(0, 0, 0, 0)
        self.icon_row.addWidget(self.value)
        self.icon_row.addWidget(self.skeleton)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)
        lay.addLayout(self.icon_row)
        lay.addWidget(self.caption)
        self.set_loading(True)

    def set_loading(self, loading: bool) -> None:
        self.skeleton.setVisible(loading)
        self.value.setVisible(not loading)

    def set_value(self, text: str, caption: str | None = None) -> None:
        self.value.setText(text)
        if caption is not None:
            self.caption.setText(caption)
        self.set_loading(False)


class HeaderCard(Card):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(104)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 18, 28, 18)
        lay.setSpacing(18)

        lay.addWidget(PhoneGlyph(34, 64, mode="plain"), 0, Qt.AlignmentFlag.AlignVCenter)
        names = QVBoxLayout()
        names.setSpacing(2)
        self.name = ElidedLabel("", Qt.TextElideMode.ElideRight)
        self.name.setObjectName("Title")
        self.sub = QLabel("")
        self.sub.setObjectName("Muted")
        names.addStretch(1)
        names.addWidget(self.name)
        names.addWidget(self.sub)
        names.addStretch(1)
        lay.addLayout(names, 1)

        self.battery = StatBlock("Заряд")
        self.battery_icon = BatteryGlyph()
        self.battery.icon_row.insertWidget(0, self.battery_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self.files = StatBlock("Медиафайлов в DCIM")
        self.size_stat = StatBlock("Общий объём")
        for i, block in enumerate((self.battery, self.files, self.size_stat)):
            if i:
                lay.addWidget(Divider(vertical=True))
            block.setMinimumWidth(120)
            lay.addWidget(block, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_info(self, info: dict) -> None:
        self.name.setFullText(info.get("name") or "iPhone")
        parts = [info.get("model") or "iPhone"]
        if info.get("ios"):
            parts.append(f"iOS {info['ios']}")
        self.sub.setText("  ·  ".join(parts))
        level = info.get("battery")
        charging = bool(info.get("charging"))
        self.battery_icon.set_level(level, charging)
        if level is None:
            self.battery.set_value("н/д")
        else:
            self.battery.set_value(f"{level} %", "Заряжается" if charging else "Заряд")

    def set_scan(self, count: int, size: int, finished: bool) -> None:
        if not finished and count == 0:
            self.files.set_loading(True)
            self.size_stat.set_loading(True)
            self.files.caption.setText("Ищу файлы в DCIM")
            self.size_stat.caption.setText("Общий объём")
            return
        self.files.set_value(fmt_int(count), "Медиафайлов в DCIM" if finished else "Найдено, поиск идёт")
        self.size_stat.set_value(fmt_gb(size), "Общий объём" if finished else "Подсчёт объёма")


# ============================================================================ галерея

class GalleryTile(QWidget):
    RADIUS = 10

    def __init__(self, item: MediaItem | None, parent: QWidget | None = None):
        super().__init__(parent)
        self.item = item
        self._pix: QPixmap | None = None
        self._scaled: QPixmap | None = None
        self._hover = Tween(self, 170)
        self._fade = Tween(self, 260, 1.0)
        self._clock_connected = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        if item is not None:
            self.setToolTip(f"{item.name}\n{fmt_date(item.capture_time)}\n{fmt_size(item.size)}")
        if self._needs_skeleton():
            SkeletonClock.get().tick.connect(self.update)
            self._clock_connected = True

    def _needs_skeleton(self) -> bool:
        return self._pix is None and (self.item is None or not self.item.is_video)

    def set_pixmap(self, pix: QPixmap, animate: bool = True) -> None:
        self._pix = pix
        self._scaled = None
        if self._clock_connected:
            SkeletonClock.get().tick.disconnect(self.update)
            self._clock_connected = False
        if animate:
            self._fade.jump(0.0)
            self._fade.to(1.0)
        else:
            self.update()

    def deleteLater(self):
        if self._clock_connected:
            try:
                SkeletonClock.get().tick.disconnect(self.update)
            except (RuntimeError, TypeError):
                pass
            self._clock_connected = False
        super().deleteLater()

    def enterEvent(self, e):
        self._hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover.to(0.0)
        super().leaveEvent(e)

    def resizeEvent(self, e):
        self._scaled = None
        super().resizeEvent(e)

    def _scaled_pixmap(self) -> QPixmap | None:
        if self._pix is None:
            return None
        dpr = self.devicePixelRatioF()
        target = QSize(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
        if self._scaled is None or self._scaled.size() != target:
            pm = self._pix.scaled(target, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                  Qt.TransformationMode.SmoothTransformation)
            if pm.size() != target:
                x = (pm.width() - target.width()) // 2
                y = (pm.height() - target.height()) // 2
                pm = pm.copy(x, y, target.width(), target.height())
            pm.setDevicePixelRatio(dpr)
            self._scaled = pm
        return self._scaled

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, self.RADIUS, self.RADIUS)
        p.setClipPath(path)
        item = self.item
        hover = self._hover.value

        pm = self._scaled_pixmap()
        if pm is not None:
            p.fillRect(r, QColor("#1C1F25"))
            p.setOpacity(self._fade.value)
            p.drawPixmap(0, 0, pm)
            p.setOpacity(1.0)
        elif item is not None and item.is_video:
            p.fillRect(r, T.mix("#1B1E24", "#20242B", hover))
        else:
            p.fillRect(r, SkeletonClock.get().color())

        if hover > 0 and pm is not None:
            p.fillRect(r, QColor(255, 255, 255, int(16 * hover)))
        p.setClipping(False)

        if item is not None and item.is_video:
            self._paint_play(p, r, on_image=pm is not None)
            self._pill(p, f"{item.format_label}", r.left() + 8, r.top() + 8, pm is not None)
            self._pill(p, fmt_size(item.size), r.left() + 8, r.bottom() - 8, pm is not None, bottom=True)
        elif item is not None and item.is_heic and pm is not None:
            self._pill(p, "HEIC", r.left() + 8, r.top() + 8, True)

        border = T.mix(QColor(255, 255, 255, 14), T.qc(T.ACCENT, 0.85), hover)
        p.setPen(QPen(border, 1.2 if hover > 0.05 else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, self.RADIUS, self.RADIUS)

    def _paint_play(self, p: QPainter, r: QRectF, on_image: bool) -> None:
        d = min(44.0, r.width() * 0.3)
        c = r.center()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 110) if on_image else QColor(255, 255, 255, 18))
        p.drawEllipse(c, d / 2, d / 2)
        s = d * 0.34
        tri = QPainterPath()
        tri.moveTo(c.x() - s * 0.42, c.y() - s * 0.6)
        tri.lineTo(c.x() - s * 0.42, c.y() + s * 0.6)
        tri.lineTo(c.x() + s * 0.62, c.y())
        tri.closeSubpath()
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawPath(tri)

    def _pill(self, p: QPainter, text: str, x: float, y: float, on_image: bool, bottom: bool = False) -> None:
        f = T.font(10, QFont.Weight.DemiBold)
        fm = QFontMetrics(f)
        w = fm.horizontalAdvance(text) + 12
        h = fm.height() + 3
        top = y - h if bottom else y
        rect = QRectF(x, top, w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 150) if on_image else QColor("#2A2E36"))
        p.drawRoundedRect(rect, 5, 5)
        p.setPen(QColor(255, 255, 255, 235) if on_image else QColor(T.TEXT_2))
        p.setFont(f)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


class GalleryGrid(QWidget):
    MIN_TILE = 136
    GAP = 10

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.tiles: list[GalleryTile] = []

    def set_tiles(self, tiles: list[GalleryTile]) -> None:
        for t in self.tiles:
            t.hide()
            t.deleteLater()
        self.tiles = tiles
        for t in tiles:
            t.setParent(self)
            t.show()
        self._relayout()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def _relayout(self) -> None:
        n = len(self.tiles)
        w = self.width()
        if n == 0 or w <= 0:
            self.setMinimumHeight(0)
            return
        cols = max(2, (w + self.GAP) // (self.MIN_TILE + self.GAP))
        size = (w - self.GAP * (cols - 1)) / cols
        for i, t in enumerate(self.tiles):
            r, c = divmod(i, cols)
            x = round(c * (size + self.GAP))
            y = round(r * (size + self.GAP))
            x2 = round(c * (size + self.GAP) + size)
            y2 = round(r * (size + self.GAP) + size)
            t.setGeometry(x, y, x2 - x, y2 - y)
        rows = math.ceil(n / cols)
        self.setMinimumHeight(round(rows * size + (rows - 1) * self.GAP))


class GalleryCard(Card):
    thumbnailsWanted = Signal(list)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._keys: tuple = ()
        self._cache: dict[str, QPixmap] = {}
        self._tiles: dict[str, GalleryTile] = {}

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 10, 18)
        lay.setSpacing(14)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 10, 0)
        title = QLabel("Последние снимки и видео")
        title.setObjectName("Section")
        head.addWidget(title)
        head.addStretch(1)
        self.counter = QLabel("")
        self.counter.setObjectName("Caption")
        head.addWidget(self.counter)
        lay.addLayout(head)

        self.grid = GalleryGrid()
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, 10, 0)
        hl.addWidget(self.grid)
        hl.addStretch(1)
        self.scroll_area.setWidget(holder)
        lay.addWidget(self.scroll_area, 1)

        self.empty = QLabel("В папке DCIM нет фото и видео")
        self.empty.setObjectName("Muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.hide()
        lay.addWidget(self.empty, 1)

    def reset(self) -> None:
        self._keys = ()
        self._cache.clear()
        self._tiles.clear()
        self.counter.setText("")
        self.empty.hide()
        self.scroll_area.show()
        self.grid.set_tiles([GalleryTile(None) for _ in range(SKELETON_TILES)])

    def set_items(self, items: list[MediaItem]) -> None:
        keys = tuple(i.path for i in items)
        if keys == self._keys:
            return
        self._keys = keys
        tiles = []
        self._tiles = {}
        missing = []
        for it in items:
            tile = GalleryTile(it)
            pm = self._cache.get(it.path)
            if pm is not None:
                tile.set_pixmap(pm, animate=False)
            else:
                missing.append(it)
            self._tiles[it.path] = tile
            tiles.append(tile)
        self.grid.set_tiles(tiles)
        if missing:
            self.thumbnailsWanted.emit(missing)

    def set_thumbnail(self, path: str, image: QImage) -> None:
        pm = QPixmap.fromImage(image)
        self._cache[path] = pm
        tile = self._tiles.get(path)
        if tile is not None:
            tile.set_pixmap(pm)

    def set_total(self, total: int, finished: bool) -> None:
        shown = len(self._keys)
        if finished and total == 0:
            self.scroll_area.hide()
            self.empty.show()
            self.counter.setText("")
            return
        if shown:
            self.counter.setText(f"{shown} из {fmt_int(total)}, новые сверху")


# ============================================================================ настройки

class _PathField(QLineEdit):
    clicked = Signal()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.clicked.emit()
        super().mousePressEvent(e)


class FolderPicker(QWidget):
    """Поле с папкой экспорта + «Обзор…». Щелчок по полю тоже открывает выбор папки."""

    changed = Signal(str)

    def __init__(self, settings: QSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self._settings = settings
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.field = _PathField()
        self.field.setReadOnly(True)
        self.field.setCursor(Qt.CursorShape.PointingHandCursor)
        self.field.clicked.connect(self.choose)
        row.addWidget(self.field, 1)
        self.browse = Button("Обзор…", "secondary", height=34)
        self.browse.clicked.connect(self.choose)
        row.addWidget(self.browse)
        self.set_dest(str(settings.value("dest", default_export_dir())), save=False)

    def dest(self) -> str:
        return self.field.text()

    def set_dest(self, path: str, save: bool = False) -> None:
        if path == self.field.text():
            return
        self.field.setText(path)
        self.field.setCursorPosition(0)
        self.field.setToolTip(f"{path}\nЩёлкните, чтобы выбрать другую папку")
        if save:
            self._settings.setValue("dest", path)
            self.changed.emit(path)

    def choose(self) -> None:
        cur = Path(self.dest())
        start = cur if cur.exists() else cur.parent
        while not start.exists() and start != start.parent:
            start = start.parent
        chosen = QFileDialog.getExistingDirectory(self.window(), "Папка для экспорта фото и видео", str(start))
        if chosen:
            self.set_dest(str(Path(chosen)), save=True)


class SettingsCard(Card):
    def __init__(self, settings: QSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self._settings = settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(10)
        title = QLabel("Куда сохранять")
        title.setObjectName("Section")
        lay.addWidget(title)

        self.picker = FolderPicker(settings)
        lay.addWidget(self.picker)

        self.open_btn = Button("Открыть папку", "ghost", height=30, font_px=13)
        self.open_btn.clicked.connect(lambda: open_folder(self.dest()))
        lay.addWidget(self.open_btn, 0, Qt.AlignmentFlag.AlignLeft)

        lay.addSpacing(2)
        lay.addWidget(Divider())
        lay.addSpacing(2)
        self.keep = ToggleRow("Сохранять структуру папок",
                              "Как на iPhone: 100APPLE, 101APPLE и т. д.",
                              _bool(settings.value("keep_structure", True)))
        self.skip = ToggleRow("Пропускать уже экспортированные",
                              "Файлы, которые уже есть в папке, не копируются повторно",
                              _bool(settings.value("skip_existing", True)))
        self.keep.toggled.connect(lambda v: self._settings.setValue("keep_structure", v))
        self.skip.toggled.connect(lambda v: self._settings.setValue("skip_existing", v))
        lay.addWidget(self.keep)
        lay.addWidget(self.skip)

    def dest(self) -> str:
        return self.picker.dest()

    def options(self) -> ExportOptions:
        return ExportOptions(dest=self.dest(), keep_structure=self.keep.isChecked(),
                             skip_existing=self.skip.isChecked())

    def set_locked(self, locked: bool) -> None:
        for w in (self.picker, self.keep, self.skip):
            w.setEnabled(not locked)


def _bool(v) -> bool:
    if isinstance(v, str):
        return v.lower() in ("1", "true", "yes")
    return bool(v)


# ============================================================================ зона действия

class ActionCard(Card):
    exportRequested = Signal()
    cancelRequested = Signal()
    openFolderRequested = Signal()

    STATUS_TITLES = {
        "done": "Экспорт завершён",
        "done_with_errors": "Экспорт завершён с ошибками",
        "cancelled": "Экспорт остановлен",
        "disconnected": "iPhone отключён",
        "error": "Экспорт прерван",
    }

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.stack = QStackedWidget()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.addWidget(self.stack)
        self._exporting = False
        self._build_idle()
        self._build_progress()
        self._build_summary()
        self._page(0)

    def _page(self, index: int) -> None:
        """Карточка принимает высоту видимой страницы, а не самой высокой из трёх."""
        from PySide6.QtWidgets import QSizePolicy
        for i in range(self.stack.count()):
            pol = QSizePolicy.Policy.Preferred if i == index else QSizePolicy.Policy.Ignored
            self.stack.widget(i).setSizePolicy(pol, pol)
        self.stack.setCurrentIndex(index)
        self.stack.widget(index).adjustSize()
        self.stack.updateGeometry()

    # ---- страницы

    def _build_idle(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.export_btn = Button("Экспортировать", "primary", height=54, font_px=16, bold=True, radius=12)
        self.export_btn.clicked.connect(self.exportRequested)
        lay.addWidget(self.export_btn)
        cap = QHBoxLayout()
        cap.setSpacing(8)
        self.idle_spinner = Spinner(14, 2.0)
        cap.addWidget(self.idle_spinner)
        self.idle_caption = QLabel("")
        self.idle_caption.setObjectName("Caption")
        self.idle_caption.setWordWrap(True)
        cap.addWidget(self.idle_caption, 1)
        lay.addLayout(cap)
        self.stack.addWidget(page)

    def _build_progress(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        top = QHBoxLayout()
        t = QLabel("Экспорт")
        t.setObjectName("Section")
        top.addWidget(t)
        top.addStretch(1)
        self.counter = QLabel("0 / 0")
        self.counter.setObjectName("Counter")
        top.addWidget(self.counter)
        lay.addLayout(top)
        self.bar = ProgressBar(8)
        lay.addWidget(self.bar)
        self.current = ElidedLabel("", Qt.TextElideMode.ElideMiddle)
        self.current.setObjectName("Muted")
        lay.addWidget(self.current)
        stats = QHBoxLayout()
        self.speed = QLabel("")
        self.speed.setObjectName("Caption")
        self.eta = QLabel("")
        self.eta.setObjectName("Caption")
        self.percent = QLabel("")
        self.percent.setObjectName("Caption")
        stats.addWidget(self.speed)
        stats.addStretch(1)
        stats.addWidget(self.eta)
        stats.addSpacing(10)
        stats.addWidget(self.percent)
        lay.addLayout(stats)
        lay.addSpacing(4)
        self.cancel_btn = Button("Отмена", "secondary", height=38)
        self.cancel_btn.clicked.connect(self._on_cancel)
        lay.addWidget(self.cancel_btn)
        self.stack.addWidget(page)

    def _build_summary(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.sum_title = QLabel("")
        self.sum_title.setObjectName("Section")
        lay.addWidget(self.sum_title)
        self.sum_message = QLabel("")
        self.sum_message.setObjectName("Muted")
        self.sum_message.setWordWrap(True)
        lay.addWidget(self.sum_message)
        self.rows: dict[str, QLabel] = {}
        grid = QVBoxLayout()
        grid.setSpacing(6)
        for key, label in (("copied", "Скопировано как есть"), ("converted", "Конвертировано из HEIC в JPG"),
                           ("skipped", "Пропущено (уже в папке)"), ("errors", "Ошибки")):
            row = QHBoxLayout()
            name = QLabel(label)
            name.setObjectName("Muted")
            value = QLabel("0")
            value.setStyleSheet(f"font-weight: 600; color: {T.TEXT};")
            row.addWidget(name)
            row.addStretch(1)
            row.addWidget(value)
            holder = QWidget()
            holder.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            grid.addWidget(holder)
            self.rows[key] = value
            if key == "errors":
                self.errors_row = holder
        lay.addLayout(grid)
        self.sum_elapsed = QLabel("")
        self.sum_elapsed.setObjectName("Caption")
        lay.addWidget(self.sum_elapsed)
        lay.addSpacing(4)
        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.open_btn = Button("Открыть папку", "primary", height=38, bold=True)
        self.open_btn.clicked.connect(self.openFolderRequested)
        self.done_btn = Button("Готово", "secondary", height=38)
        self.done_btn.clicked.connect(lambda: self._page(0))
        btns.addWidget(self.open_btn, 1)
        btns.addWidget(self.done_btn)
        lay.addLayout(btns)
        self.stack.addWidget(page)

    # ---- состояние

    def is_exporting(self) -> bool:
        return self._exporting

    def show_idle(self) -> None:
        self._exporting = False
        self._page(0)

    def set_ready(self, ready: bool, count: int, size: int) -> None:
        self.export_btn.setEnabled(ready and count > 0)
        self.idle_spinner.setVisible(not ready)
        if not ready:
            self.idle_caption.setText("Сканирую DCIM, кнопка станет доступна через пару секунд")
        elif count == 0:
            self.idle_caption.setText("Экспортировать нечего")
        else:
            self.idle_caption.setText(
                f"{fmt_int(count)} {files_word(count)}, {fmt_gb(size)}. HEIC сохраняются как JPG с исходными метаданными.")

    def start_progress(self) -> None:
        self._exporting = True
        self.cancel_btn.setEnabled(True)
        self.cancel_btn.setText("Отмена")
        self.bar.set_value(0.0, animate=False)
        self.counter.setText("0 / 0")
        self.current.setFullText("Подготовка…")
        self.speed.setText("")
        self.eta.setText("")
        self.percent.setText("")
        self._page(1)

    def update_progress(self, d: dict) -> None:
        if not self._exporting:
            return
        self.counter.setText(f"{fmt_int(d['done'])} / {fmt_int(d['total'])}")
        self.bar.set_value(d["fraction"])
        self.percent.setText(f"{int(d['fraction'] * 100)} %")
        cur = d.get("current") or ""
        self.current.setFullText(cur if cur else "Завершение конвертации…")
        speed = d.get("speed") or 0.0
        self.speed.setText(fmt_speed(speed) if speed > 0 else "")
        eta = d.get("eta")
        self.eta.setText(f"осталось {fmt_duration(eta)}" if eta else "")

    def _on_cancel(self) -> None:
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setText("Останавливаю…")
        self.cancelRequested.emit()

    def show_summary(self, s: dict) -> None:
        self._exporting = False
        status = s.get("status", "done")
        self.sum_title.setText(self.STATUS_TITLES.get(status, "Экспорт завершён"))
        message = s.get("message") or ""
        if status == "disconnected":
            message = "Кабель отключён во время переноса. Подключите iPhone снова и запустите экспорт: готовые файлы будут пропущены."
        elif status == "cancelled":
            message = "Уже скопированные файлы остались в папке."
        self.sum_message.setText(message)
        self.sum_message.setVisible(bool(message))
        self.rows["copied"].setText(fmt_int(s.get("copied", 0)))
        self.rows["converted"].setText(fmt_int(s.get("converted", 0)))
        self.rows["skipped"].setText(fmt_int(s.get("skipped", 0)))
        errors = s.get("errors") or []
        self.rows["errors"].setText(fmt_int(len(errors)))
        self.rows["errors"].setStyleSheet(f"font-weight: 600; color: {T.DANGER if errors else T.TEXT};")
        self.errors_row.setVisible(bool(errors))
        if errors:
            lines = [f"{n}: {m}" for n, m in errors[:25]]
            if len(errors) > 25:
                lines.append(f"и ещё {len(errors) - 25}")
            self.errors_row.setToolTip("\n".join(lines))
        elapsed = s.get("elapsed") or 0
        moved = s.get("bytes_transferred") or 0
        self.sum_elapsed.setText(f"Передано {fmt_size(moved)} за {fmt_duration(elapsed)}" if moved else "")
        self._page(2)


# ============================================================================ экран целиком

class Workspace(QWidget):
    exportRequested = Signal(object)    # ExportOptions
    cancelRequested = Signal()
    thumbnailsWanted = Signal(list)

    def __init__(self, settings: QSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Screen")
        self._count = 0
        self._size = 0
        self._scan_done = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 24)
        root.setSpacing(16)
        self.header = HeaderCard()
        root.addWidget(self.header)

        body = QHBoxLayout()
        body.setSpacing(16)
        self.gallery = GalleryCard()
        self.gallery.thumbnailsWanted.connect(self.thumbnailsWanted)
        body.addWidget(self.gallery, 1)

        side = QVBoxLayout()
        side.setSpacing(16)
        self.settings_card = SettingsCard(settings)
        self.action = ActionCard()
        self.action.exportRequested.connect(self._on_export)
        self.action.cancelRequested.connect(self.cancelRequested)
        self.action.openFolderRequested.connect(lambda: open_folder(self.settings_card.dest()))
        side.addWidget(self.settings_card)
        side.addWidget(self.action)
        side.addStretch(1)
        side_w = QWidget()
        side_w.setLayout(side)
        side.setContentsMargins(0, 0, 0, 0)
        side_w.setFixedWidth(372)
        body.addWidget(side_w)
        root.addLayout(body, 1)

    def is_exporting(self) -> bool:
        return self.action.is_exporting()

    def reset_for_device(self, info: dict) -> None:
        self._count = self._size = 0
        self._scan_done = False
        self.header.set_info(info)
        self.header.set_scan(0, 0, False)
        self.gallery.reset()
        self.action.show_idle()
        self.action.set_ready(False, 0, 0)
        self.settings_card.set_locked(False)

    def update_info(self, info: dict) -> None:
        self.header.set_info(info)

    def scan_progress(self, count: int, size: int) -> None:
        self._count, self._size = count, size
        self.header.set_scan(count, size, False)
        self.gallery.set_total(count, False)

    def scan_finished(self, count: int, size: int) -> None:
        self._count, self._size = count, size
        self._scan_done = True
        self.header.set_scan(count, size, True)
        self.gallery.set_total(count, True)
        self.action.set_ready(True, count, size)

    def set_gallery(self, items: list) -> None:
        self.gallery.set_items(items)
        self.gallery.set_total(self._count, self._scan_done)

    def set_thumbnail(self, path: str, image: QImage) -> None:
        self.gallery.set_thumbnail(path, image)

    def _on_export(self) -> None:
        if not self._scan_done:
            return
        self.settings_card.set_locked(True)
        self.action.start_progress()
        self.exportRequested.emit(self.settings_card.options())

    def export_progress(self, d: dict) -> None:
        self.action.update_progress(d)

    def export_finished(self, summary: dict) -> None:
        self.settings_card.set_locked(False)
        self.action.show_summary(summary)
        self.action.set_ready(self._scan_done, self._count, self._size)
