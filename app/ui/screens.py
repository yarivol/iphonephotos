"""Экраны «Подключите устройство» и «Доверять этому компьютеру»."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import winsvc
from ..platform_support import IS_WINDOWS, open_path
from . import theme as T
from .widgets import Button, Card, PhoneGlyph, Spinner, WarningBanner


def _centered(card: QWidget) -> QVBoxLayout:
    outer = QVBoxLayout()
    outer.setContentsMargins(24, 24, 24, 24)
    outer.addStretch(1)
    row = QHBoxLayout()
    row.addStretch(1)
    row.addWidget(card)
    row.addStretch(1)
    outer.addLayout(row)
    outer.addStretch(1)
    return outer


def _label(text: str, name: str, center: bool = True, wrap: bool = True) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    if center:
        lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    return lbl


class WaitingScreen(QWidget):
    def __init__(self, settings=None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Screen")
        card = Card()
        card.setFixedWidth(460)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(40, 40, 40, 32)
        lay.setSpacing(0)

        self.phone = PhoneGlyph(70, 136, mode="cable")
        lay.addWidget(self.phone, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(26)
        lay.addWidget(_label("Подключите устройство", "Display"))
        lay.addSpacing(10)
        lay.addWidget(_label(
            "Подключите iPhone кабелем USB и разблокируйте экран. "
            "Телефон определится автоматически.", "Body"))

        self.banner = WarningBanner()
        self.services_btn = Button("Открыть службы Windows", "secondary", height=32, font_px=12)
        self.services_btn.clicked.connect(lambda: open_path("services.msc"))
        self.banner.action_row.addWidget(self.services_btn)
        self.banner.action_row.addStretch(1)
        self.banner.hide()
        lay.addSpacing(22)
        lay.addWidget(self.banner)

        self.notice = _label("", "Notice")
        self.notice.hide()
        lay.addWidget(self.notice)

        lay.addSpacing(22)
        status = QHBoxLayout()
        status.setSpacing(10)
        status.addStretch(1)
        self.spinner = Spinner(14, 2.0)
        status.addWidget(self.spinner)
        self.status = QLabel("Ожидание подключения")
        self.status.setObjectName("Caption")
        status.addWidget(self.status)
        status.addStretch(1)
        lay.addLayout(status)

        column = QWidget()
        col = QVBoxLayout(column)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        col.addWidget(card)
        self.folder_card = None
        if settings is not None:
            from .workspace import FolderPicker, open_folder
            fc = Card()
            fc.setFixedWidth(460)
            fl = QVBoxLayout(fc)
            fl.setContentsMargins(20, 16, 20, 14)
            fl.setSpacing(8)
            head = QHBoxLayout()
            title = QLabel("Папка для экспорта")
            title.setObjectName("Section")
            head.addWidget(title)
            head.addStretch(1)
            open_btn = Button("Открыть", "ghost", height=26, font_px=12)
            head.addWidget(open_btn)
            fl.addLayout(head)
            self.folder = FolderPicker(settings)
            open_btn.clicked.connect(lambda: open_folder(self.folder.dest()))
            fl.addWidget(self.folder)
            hint = QLabel("Сюда будут сохраняться фото и видео. Папку можно сменить и позже.")
            hint.setObjectName("Caption")
            hint.setWordWrap(True)
            fl.addWidget(hint)
            col.addWidget(fc)
            self.folder_card = fc
        self.setLayout(_centered(column))

    def set_service(self, service: str, mux_ok: bool) -> None:
        if not IS_WINDOWS:
            self._set_service_linux(service, mux_ok)
            return
        show = True
        self.services_btn.setVisible(service == winsvc.STOPPED or (service == winsvc.RUNNING and not mux_ok))
        if service == winsvc.MISSING:
            self.banner.set_text(
                "Служба Apple Mobile Device Service не найдена",
                "Без драйвера Apple подключиться к iPhone не получится. Установите приложение "
                "«Устройства Apple» (Apple Devices) из Microsoft Store или iTunes, затем перезапустите программу.")
        elif service == winsvc.STOPPED:
            self.banner.set_text(
                "Служба Apple Mobile Device Service остановлена",
                "Откройте «Службы», найдите Apple Mobile Device Service и нажмите «Запустить». "
                "Программа подхватит её сама.")
        elif not mux_ok:
            self.banner.set_text(
                "Служба Apple не отвечает",
                "Служба установлена, но соединение с ней не устанавливается. "
                "Перезапустите Apple Mobile Device Service или переподключите кабель.")
        else:
            show = False
        self._show_banner(show)

    def _set_service_linux(self, service: str, mux_ok: bool) -> None:
        self.services_btn.hide()
        show = True
        if service == winsvc.MISSING:
            self.banner.set_text(
                "Не установлен usbmuxd",
                "Без него компьютер не видит iPhone. Установите пакет usbmuxd через менеджер пакетов "
                "(например, sudo apt install usbmuxd) и переподключите кабель.")
        elif service == winsvc.STOPPED or (service == winsvc.RUNNING and not mux_ok):
            self.banner.set_text(
                "Служба usbmuxd не отвечает",
                "Переподключите кабель. Если не помогло, выполните в терминале: "
                "sudo systemctl restart usbmuxd")
        else:
            show = False
        self._show_banner(show)

    def _show_banner(self, show: bool) -> None:
        self.banner.setVisible(show)
        self.status.setText("Служба недоступна, проверяю каждую секунду" if show else "Ожидание подключения")

    def set_notice(self, text: str) -> None:
        self.notice.setText(text)
        self.notice.setVisible(bool(text))


class PairingScreen(QWidget):
    MODES = {
        "connecting": ("plain", True, "Подключение к iPhone",
                       "Устанавливаем соединение по USB."),
        "trust": ("trust", True, "Нажмите «Доверять» на экране iPhone",
                  "Если телефон попросит, введите код-пароль. Программа продолжит работу "
                  "сразу после подтверждения."),
        "locked": ("locked", True, "Разблокируйте iPhone",
                   "Пока экран заблокирован, телефон не разрешает подключение. "
                   "Разблокируйте его, и всё продолжится автоматически."),
        "denied": ("plain", False, "Компьютеру не разрешён доступ",
                   "На iPhone было выбрано «Не доверять». Отключите и снова подключите кабель, "
                   "затем нажмите «Доверять»."),
        "error": ("plain", True, "Не удалось подключиться", ""),
    }

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Screen")
        card = Card()
        card.setFixedWidth(540)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(44, 40, 44, 36)
        lay.setSpacing(0)
        self.phone = PhoneGlyph(78, 152, mode="trust")
        lay.addWidget(self.phone, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(28)
        self.title = _label("", "Title")
        lay.addWidget(self.title)
        lay.addSpacing(10)
        self.body = _label("", "Body")
        lay.addWidget(self.body)
        lay.addSpacing(24)
        self.spinner = Spinner(26, 2.6)
        lay.addWidget(self.spinner, 0, Qt.AlignmentFlag.AlignHCenter)
        self.setLayout(_centered(card))

    def set_mode(self, mode: str, message: str = "") -> None:
        glyph, spin, title, body = self.MODES.get(mode, self.MODES["connecting"])
        if mode == "error":
            body = (message + "\n" if message else "") + "Повторная попытка через несколько секунд."
        self.phone.set_mode(glyph)

        self.title.setText(title)
        self.body.setText(body)
        self.spinner.setVisible(spin)
        self.phone.update()
        self.body.setStyleSheet(f"color: {T.TEXT_2};")
