"""Собственные виджеты с ручной отрисовкой: карточки, кнопки, переключатели, прогресс, иллюстрации."""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve, QObject, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme as T


# ---------------------------------------------------------------------------- анимации

class Tween(QObject):
    """Плавно меняет число от текущего значения к целевому и перерисовывает виджет."""

    def __init__(self, widget: QWidget, duration: int = 160, value: float = 0.0,
                 curve: QEasingCurve.Type = QEasingCurve.Type.OutCubic):
        super().__init__(widget)
        self._w = widget
        self.value = value
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(duration)
        self._anim.setEasingCurve(curve)
        self._anim.valueChanged.connect(self._on_value)

    def _on_value(self, v) -> None:
        self.value = float(v)
        self._w.update()

    def to(self, target: float) -> None:
        if abs(self.value - target) < 1e-4 and self._anim.state() != QVariantAnimation.State.Running:
            return
        self._anim.stop()
        self._anim.setStartValue(float(self.value))
        self._anim.setEndValue(float(target))
        self._anim.start()

    def jump(self, target: float) -> None:
        self._anim.stop()
        self.value = float(target)
        self._w.update()


class SkeletonClock(QObject):
    """Общий «пульс» для всех скелетонов, чтобы они мерцали синхронно."""

    tick = Signal()
    _instance: "SkeletonClock | None" = None

    def __init__(self):
        super().__init__()
        self.phase = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(1500)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._on)
        self._anim.start()

    def _on(self, v) -> None:
        self.phase = float(v)
        self.tick.emit()

    @classmethod
    def get(cls) -> "SkeletonClock":
        if cls._instance is None:
            cls._instance = SkeletonClock()
        return cls._instance

    def color(self) -> QColor:
        t = 0.5 - 0.5 * math.cos(self.phase * 2 * math.pi)
        return T.mix(T.SKELETON_A, T.SKELETON_B, t)


def rounded(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def _keyboard_focus(widget: QWidget, e) -> None:
    widget._kb_focus = e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason)
    widget.update()


# ---------------------------------------------------------------------------- карточка

class Card(QWidget):
    def __init__(self, parent: QWidget | None = None, radius: float = 14, hoverable: bool = False,
                 fill: str = T.CARD):
        super().__init__(parent)
        self._radius = radius
        self._fill = fill
        self._hoverable = hoverable
        self._hover = Tween(self, 180)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, hoverable)

    def enterEvent(self, e):
        if self._hoverable:
            self._hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self._hoverable:
            self._hover.to(0.0)
        super().leaveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        h = self._hover.value
        p.setPen(QPen(T.mix(T.BORDER, T.BORDER_HI, h), 1))
        p.setBrush(T.mix(self._fill, T.CARD_RAISED, h * 0.6))
        p.drawRoundedRect(r, self._radius, self._radius)


class Divider(QWidget):
    def __init__(self, vertical: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._vertical = vertical
        if vertical:
            self.setFixedWidth(1)
        else:
            self.setFixedHeight(1)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T.BORDER))


# ---------------------------------------------------------------------------- кнопка

_VARIANTS = {
    "primary": dict(bg=T.ACCENT, hover=T.ACCENT_HOVER, press=T.ACCENT_PRESS,
                    border=None, border_hover=None, fg="#FFFFFF"),
    "secondary": dict(bg=T.CONTROL, hover=T.CONTROL_HOVER, press=T.CONTROL_PRESS,
                      border=T.BORDER, border_hover=T.BORDER_HI, fg=T.TEXT),
    "ghost": dict(bg=T.qc(T.ACCENT, 0.0), hover=T.qc(T.ACCENT, 0.12), press=T.qc(T.ACCENT, 0.18),
                  border=None, border_hover=None, fg=T.ACCENT),
}


class Button(QAbstractButton):
    def __init__(self, text: str, variant: str = "secondary", height: int = 36, font_px: int = 13,
                 bold: bool = False, radius: float = 8, parent: QWidget | None = None):
        super().__init__(parent)
        self.setText(text)
        self._v = _VARIANTS[variant]
        self._h = height
        self._radius = radius
        self._font = T.font(font_px, QFont.Weight.DemiBold if bold else QFont.Weight.Medium)
        self._hover = Tween(self, 150)
        self._press = Tween(self, 90)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(height)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(self._font)
        return QSize(fm.horizontalAdvance(self.text()) + 32, self._h)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def enterEvent(self, e):
        self._hover.to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover.to(0.0)
        super().leaveEvent(e)

    def focusInEvent(self, e):
        _keyboard_focus(self, e)
        super().focusInEvent(e)

    def mousePressEvent(self, e):
        self._press.to(1.0)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._press.to(0.0)
        super().mouseReleaseEvent(e)

    def changeEvent(self, e):
        if e.type() == e.Type.EnabledChange and not self.isEnabled():
            self._hover.jump(0.0)
            self._press.jump(0.0)
        super().changeEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        v = self._v
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        bg = T.mix(T.mix(v["bg"], v["hover"], self._hover.value), v["press"], self._press.value)
        fg = QColor(v["fg"])
        if not enabled:
            bg = QColor("#1F2228") if v["border"] is not None or v is _VARIANTS["primary"] else QColor(0, 0, 0, 0)
            fg = QColor(T.TEXT_3)
        if v["border"] is not None:
            border = T.mix(v["border"], v["border_hover"], self._hover.value) if enabled else QColor(T.BORDER)
            p.setPen(QPen(border, 1))
        elif v is _VARIANTS["primary"] and not enabled:
            p.setPen(QPen(QColor(T.BORDER), 1))
        else:
            p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, self._radius, self._radius)
        if self.hasFocus() and getattr(self, "_kb_focus", False):
            p.setPen(QPen(T.qc(T.ACCENT, 0.7), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), self._radius - 1, self._radius - 1)
        p.setPen(fg)
        p.setFont(self._font)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text())


# ---------------------------------------------------------------------------- переключатель

class ToggleSwitch(QAbstractButton):
    W, H = 40, 22

    def __init__(self, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self._pos = Tween(self, 170, 1.0 if checked else 0.0, QEasingCurve.Type.OutBack)
        self._hover = Tween(self, 150)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self.W, self.H)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.toggled.connect(lambda on: self._pos.to(1.0 if on else 0.0))
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def set_hover(self, on: bool) -> None:
        self._hover.to(1.0 if on else 0.0)

    def enterEvent(self, e):
        self.set_hover(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.set_hover(False)
        super().leaveEvent(e)

    def sizeHint(self) -> QSize:
        return QSize(self.W, self.H)

    def focusInEvent(self, e):
        _keyboard_focus(self, e)
        super().focusInEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = max(0.0, min(1.0, self._pos.value))
        off = T.mix("#2C3038", "#353A44", self._hover.value)
        on = T.mix(T.ACCENT, T.ACCENT_HOVER, self._hover.value)
        track = T.mix(off, on, t)
        r = QRectF(0.5, 0.5, self.W - 1, self.H - 1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self.hasFocus() and getattr(self, "_kb_focus", False):
            p.setPen(QPen(T.qc(T.ACCENT, 0.6), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        knob_d = self.H - 6
        x = 3 + self._pos.value * (self.W - 6 - knob_d)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, 3, knob_d, knob_d))


class ToggleRow(QWidget):
    """Подпись + пояснение + переключатель; щелчок по всей строке переключает."""

    toggled = Signal(bool)

    def __init__(self, title: str, hint: str, checked: bool, parent: QWidget | None = None):
        super().__init__(parent)
        self.switch = ToggleSwitch(checked)
        self.switch.toggled.connect(self.toggled)
        t = QLabel(title)
        t.setStyleSheet(f"font-size: 13px; color: {T.TEXT};")
        h = QLabel(hint)
        h.setObjectName("Caption")
        h.setWordWrap(True)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.setContentsMargins(0, 0, 0, 0)
        text.addWidget(t)
        text.addWidget(h)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(14)
        row.addLayout(text, 1)
        row.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def isChecked(self) -> bool:
        return self.switch.isChecked()

    def enterEvent(self, e):
        self.switch.set_hover(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.switch.set_hover(False)
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.switch.toggle()
        super().mouseReleaseEvent(e)


# ---------------------------------------------------------------------------- индикаторы

class Spinner(QWidget):
    def __init__(self, size: int = 22, width: float = 2.4, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._width = width
        self._angle = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(360.0)
        self._anim.setDuration(950)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._on)

    def _on(self, v) -> None:
        self._angle = float(v)
        self.update()

    def showEvent(self, e):
        self._anim.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._anim.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m = self._width / 2 + 1
        r = QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m)
        p.setPen(QPen(T.qc(T.TEXT, 0.08), self._width))
        p.drawEllipse(r)
        pen = QPen(QColor(T.ACCENT), self._width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(r, int(-self._angle * 16), int(100 * 16))


class ProgressBar(QWidget):
    def __init__(self, height: int = 8, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self._v = Tween(self, 320, 0.0, QEasingCurve.Type.OutCubic)

    def set_value(self, fraction: float, animate: bool = True) -> None:
        fraction = max(0.0, min(1.0, fraction))
        if animate:
            self._v.to(fraction)
        else:
            self._v.jump(fraction)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        rad = r.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#262930"))
        p.drawRoundedRect(r, rad, rad)
        w = r.width() * self._v.value
        if w > 0.5:
            p.setBrush(QColor(T.ACCENT))
            p.drawRoundedRect(QRectF(r.left(), r.top(), max(w, r.height()), r.height()), rad, rad)


class SkeletonBar(QWidget):
    def __init__(self, w: int, h: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(w, h)
        SkeletonClock.get().tick.connect(self.update)

    def paintEvent(self, _):
        if not self.isVisible():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(SkeletonClock.get().color())
        r = QRectF(self.rect())
        p.drawRoundedRect(r, 5, 5)


class ElidedLabel(QLabel):
    def __init__(self, text: str = "", mode: Qt.TextElideMode = Qt.TextElideMode.ElideMiddle,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._full = text
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(10)
        self._refresh()

    def setFullText(self, text: str) -> None:
        self._full = text
        self.setToolTip(text if text else "")
        self._refresh()

    def fullText(self) -> str:
        return self._full

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._refresh()

    def _refresh(self) -> None:
        fm = self.fontMetrics()
        super().setText(fm.elidedText(self._full, self._mode, max(10, self.width())))


# ---------------------------------------------------------------------------- иллюстрации

class PhoneGlyph(QWidget):
    """Схематичный iPhone. mode: cable | plain | trust | locked."""

    def __init__(self, w: int, h: int, mode: str = "plain", parent: QWidget | None = None):
        super().__init__(parent)
        self._mode = mode
        self._body = QSize(w, h)
        extra = int(h * 0.42) if mode == "cable" else 0
        self.setFixedSize(w + 8, h + 8 + extra)
        self._pulse = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(2200)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._on)

    def _on(self, v) -> None:
        self._pulse = float(v)
        self.update()

    def set_mode(self, mode: str) -> None:
        if mode == "cable" and self._mode != "cable":
            mode = "plain"
        self._mode = mode
        if mode in ("cable", "trust"):
            if self.isVisible() and self._anim.state() != QVariantAnimation.State.Running:
                self._anim.start()
        else:
            self._anim.stop()
        self.update()

    def showEvent(self, e):
        if self._mode in ("cable", "trust"):
            self._anim.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._anim.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self._body.width(), self._body.height()
        x0 = (self.width() - w) / 2
        y0 = 4
        body = QRectF(x0, y0, w, h)
        rad = w * 0.2

        p.setPen(QPen(QColor("#3A3F4A"), 2))
        p.setBrush(QColor("#15171B"))
        p.drawRoundedRect(body, rad, rad)
        inset = max(3.0, w * 0.07)
        screen = body.adjusted(inset, inset, -inset, -inset)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1C1F25"))
        p.drawRoundedRect(screen, rad - inset * 0.7, rad - inset * 0.7)
        island_w = w * 0.3
        p.setBrush(QColor("#0C0D10"))
        p.drawRoundedRect(QRectF(body.center().x() - island_w / 2, screen.top() + h * 0.03,
                                 island_w, h * 0.045), h * 0.022, h * 0.022)

        if self._mode == "trust":
            self._paint_trust(p, screen)
        elif self._mode == "locked":
            self._paint_lock(p, screen)
        else:
            self._paint_home(p, screen)

        if self._mode == "cable":
            self._paint_cable(p, body)

    def _paint_home(self, p: QPainter, screen: QRectF) -> None:
        # Сетка «иконок» приглушёнными плитками
        cols, rows = 3, 4
        gap = screen.width() * 0.08
        tile = (screen.width() - gap * (cols + 1)) / cols
        top = screen.top() + screen.height() * 0.17
        for r in range(rows):
            for c in range(cols):
                x = screen.left() + gap + c * (tile + gap)
                y = top + r * (tile + gap)
                p.setBrush(QColor("#262A31") if (r + c) % 3 else QColor("#2D323B"))
                p.drawRoundedRect(QRectF(x, y, tile, tile), tile * 0.26, tile * 0.26)

    def _paint_trust(self, p: QPainter, screen: QRectF) -> None:
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawRect(screen.adjusted(2, 2, -2, -2))
        dw = screen.width() * 0.86
        dh = screen.height() * 0.42
        dlg = QRectF(screen.center().x() - dw / 2, screen.center().y() - dh / 2, dw, dh)
        p.setBrush(QColor("#2A2E36"))
        p.drawRoundedRect(dlg, dw * 0.09, dw * 0.09)
        lh = dh * 0.07
        p.setBrush(QColor("#4A505C"))
        p.drawRoundedRect(QRectF(dlg.left() + dw * 0.18, dlg.top() + dh * 0.16, dw * 0.64, lh), lh / 2, lh / 2)
        p.setBrush(QColor("#3A3F4A"))
        p.drawRoundedRect(QRectF(dlg.left() + dw * 0.12, dlg.top() + dh * 0.32, dw * 0.76, lh * 0.8), lh / 2, lh / 2)
        p.drawRoundedRect(QRectF(dlg.left() + dw * 0.22, dlg.top() + dh * 0.44, dw * 0.56, lh * 0.8), lh / 2, lh / 2)
        bh = dh * 0.2
        by = dlg.bottom() - bh - dh * 0.1
        bw = dw * 0.36
        p.setBrush(QColor("#363A44"))
        p.drawRoundedRect(QRectF(dlg.left() + dw * 0.09, by, bw, bh), bh / 2, bh / 2)
        glow = 0.55 + 0.45 * (0.5 - 0.5 * math.cos(self._pulse * 2 * math.pi))
        p.setBrush(T.qc(T.ACCENT, glow))
        p.drawRoundedRect(QRectF(dlg.right() - dw * 0.09 - bw, by, bw, bh), bh / 2, bh / 2)

    def _paint_lock(self, p: QPainter, screen: QRectF) -> None:
        cx, cy = screen.center().x(), screen.center().y()
        s = screen.width() * 0.34
        pen = QPen(QColor(T.TEXT_2), max(2.0, s * 0.11))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(cx - s * 0.36, cy - s * 0.78, s * 0.72, s * 0.8), 0, 180 * 16)
        p.drawLine(QPointF(cx - s * 0.36, cy - s * 0.38), QPointF(cx - s * 0.36, cy - s * 0.1))
        p.drawLine(QPointF(cx + s * 0.36, cy - s * 0.38), QPointF(cx + s * 0.36, cy - s * 0.1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.TEXT_2))
        p.drawRoundedRect(QRectF(cx - s * 0.55, cy - s * 0.12, s * 1.1, s * 0.82), s * 0.14, s * 0.14)
        p.setBrush(QColor("#1C1F25"))
        p.drawEllipse(QPointF(cx, cy + s * 0.25), s * 0.1, s * 0.1)

    def _paint_cable(self, p: QPainter, body: QRectF) -> None:
        cx = body.center().x()
        top = body.bottom() + 4
        plug_w, plug_h = body.width() * 0.2, body.height() * 0.08
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#4A505C"))
        p.drawRoundedRect(QRectF(cx - plug_w / 2, top, plug_w, plug_h), 3, 3)
        end = self.height() - 2
        pen = QPen(QColor("#3A3F4A"), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(cx, top + plug_h), QPointF(cx, end))
        # Бегущая по кабелю точка: «ищем устройство»
        y = top + plug_h + (end - top - plug_h) * (1 - self._pulse)
        alpha = math.sin(self._pulse * math.pi)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.qc(T.ACCENT, 0.9 * alpha))
        p.drawEllipse(QPointF(cx, y), 3.2, 3.2)


class BatteryGlyph(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(28, 14)
        self._level: int | None = None
        self._charging = False

    def set_level(self, level: int | None, charging: bool) -> None:
        self._level, self._charging = level, charging
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(0.75, 0.75, 24, 12.5)
        p.setPen(QPen(QColor(T.TEXT_3), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(body, 3.5, 3.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.TEXT_3))
        p.drawRoundedRect(QRectF(25.6, 4.5, 2.2, 5), 1, 1)
        if self._level is None:
            return
        lvl = max(0, min(100, self._level)) / 100
        color = T.SUCCESS if self._charging else (T.DANGER if lvl <= 0.2 else T.TEXT)
        p.setBrush(QColor(color))
        inner = body.adjusted(2.2, 2.2, -2.2, -2.2)
        p.drawRoundedRect(QRectF(inner.left(), inner.top(), max(2.0, inner.width() * lvl), inner.height()), 1.8, 1.8)


class WarningBanner(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.title = QLabel()
        self.title.setObjectName("Warn")
        self.title.setWordWrap(True)
        self.body = QLabel()
        self.body.setObjectName("WarnBody")
        self.body.setWordWrap(True)
        self.action_row = QHBoxLayout()
        self.action_row.setContentsMargins(0, 4, 0, 0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(4)
        lay.addWidget(self.title)
        lay.addWidget(self.body)
        lay.addLayout(self.action_row)

    def set_text(self, title: str, body: str) -> None:
        self.title.setText(title)
        self.body.setText(body)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(T.qc(T.WARN, 0.32), 1))
        p.setBrush(QColor(T.WARN_BG))
        p.drawRoundedRect(r, 10, 10)
