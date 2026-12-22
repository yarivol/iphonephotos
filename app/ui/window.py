"""Главное окно: переключение экранов по состоянию устройства."""

from __future__ import annotations

import ctypes

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGraphicsOpacityEffect, QMainWindow, QMessageBox, QStackedWidget, QWidget

from .. import APP_ID, APP_NAME
from ..device import DeviceService, State
from ..media import fmt_int
from ..platform_support import IS_WINDOWS
from . import theme as T
from .screens import PairingScreen, WaitingScreen
from .workspace import Workspace


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = size / 64
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.ACCENT))
        p.drawRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 14 * s, 14 * s)
        p.setPen(QPen(QColor("#FFFFFF"), max(1.2, 3.2 * s)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(21 * s, 11 * s, 22 * s, 42 * s), 6 * s, 6 * s)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(28 * s, 15.5 * s, 8 * s, 2.6 * s), 1.3 * s, 1.3 * s)
        p.end()
        icon.addPixmap(pm)
    return icon


def _dark_title_bar(widget: QWidget) -> None:
    if not IS_WINDOWS:
        return
    try:
        hwnd = int(widget.winId())
        value = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (новые и старые сборки Windows 10)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
    except Exception:
        pass


class MainWindow(QMainWindow):
    def __init__(self, service: DeviceService):
        super().__init__()
        self.service = service
        self.settings = QSettings(APP_ID, APP_ID)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(1060, 700)
        self.resize(1240, 800)

        self.stack = QStackedWidget()
        self.waiting = WaitingScreen(self.settings)
        self.pairing = PairingScreen()
        self.workspace = Workspace(self.settings)
        # Папка экспорта меняется и на стартовом экране, и в рабочем; держим их в синхроне.
        ws_picker = self.workspace.settings_card.picker
        self.waiting.folder.changed.connect(lambda p: ws_picker.set_dest(p))
        ws_picker.changed.connect(lambda p: self.waiting.folder.set_dest(p))
        for w in (self.waiting, self.pairing, self.workspace):
            self.stack.addWidget(w)
        self.setCentralWidget(self.stack)
        self._fade_anim: QPropertyAnimation | None = None
        self._state = State.WAITING
        self._device_serial = ""

        service.stateChanged.connect(self._on_state)
        service.deviceInfo.connect(self.workspace.update_info)
        service.scanProgress.connect(self.workspace.scan_progress)
        service.scanFinished.connect(self.workspace.scan_finished)
        service.galleryReady.connect(self.workspace.set_gallery)
        service.thumbnailReady.connect(self.workspace.set_thumbnail)
        service.exportProgress.connect(self.workspace.export_progress)
        service.exportFinished.connect(self._on_export_finished)
        self.workspace.thumbnailsWanted.connect(service.request_thumbnails)
        self.workspace.exportRequested.connect(self._on_export_requested)
        self.workspace.cancelRequested.connect(service.cancel_export)

        geo = self.settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)

    def showEvent(self, e):
        super().showEvent(e)
        _dark_title_bar(self)

    # ------------------------------------------------------------------ экраны

    def _show(self, widget: QWidget) -> None:
        if self.stack.currentWidget() is widget:
            return
        self.stack.setCurrentWidget(widget)
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(220)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: widget.setGraphicsEffect(None))
        self._fade_anim = anim
        anim.start()

    def _on_state(self, state: str, payload: dict) -> None:
        self._state = state
        if state == State.WAITING:
            self.waiting.set_service(payload.get("service", "running"), bool(payload.get("mux", True)))
            self._device_serial = ""
            self._show(self.waiting)
        elif state == State.READY:
            self.waiting.set_notice("")
            serial = payload.get("serial", "")
            if serial != self._device_serial or not self.workspace.is_exporting():
                self.workspace.reset_for_device(payload)
            self._device_serial = serial
            self._show(self.workspace)
        else:
            self.pairing.set_mode(state, payload.get("message", ""))
            self._show(self.pairing)

    def _on_export_requested(self, options) -> None:
        self.settings.setValue("dest", options.dest)
        self.service.start_export(options)

    def _on_export_finished(self, summary: dict) -> None:
        self.workspace.export_finished(summary)
        if summary.get("status") == "disconnected":
            done = summary.get("copied", 0) + summary.get("converted", 0)
            self.waiting.set_notice(
                f"Экспорт прерван: iPhone отключён. Сохранено файлов: {fmt_int(done)}. "
                "После подключения запустите экспорт снова, готовые файлы будут пропущены.")

    # ------------------------------------------------------------------ закрытие

    def closeEvent(self, e):
        if self.workspace.is_exporting():
            box = QMessageBox(self)
            box.setWindowTitle(APP_NAME)
            box.setIcon(QMessageBox.Icon.Question)
            box.setText("Идёт экспорт. Остановить его и закрыть программу?")
            box.setInformativeText("Уже скопированные файлы останутся в папке.")
            stop = box.addButton("Остановить и закрыть", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Продолжить экспорт", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is not stop:
                e.ignore()
                return
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(e)
