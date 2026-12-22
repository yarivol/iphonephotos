"""Цвета, шрифты и таблица стилей тёмной темы."""

import sys

from PySide6.QtGui import QColor, QFont, QPalette

BG = "#111215"
CARD = "#191B20"
CARD_RAISED = "#1E2026"
BORDER = "#272A32"
BORDER_HI = "#363A45"
TEXT = "#ECEDF0"
TEXT_2 = "#A0A4AE"
TEXT_3 = "#6C717C"
ACCENT = "#0A84FF"
ACCENT_HOVER = "#2B95FF"
ACCENT_PRESS = "#0570DB"
FIELD = "#131418"
CONTROL = "#23262D"
CONTROL_HOVER = "#2B2F37"
CONTROL_PRESS = "#1C1F25"
SKELETON_A = "#1D2026"
SKELETON_B = "#272B33"
WARN = "#FFB340"
WARN_BG = "#241E13"
SUCCESS = "#30D158"
DANGER = "#FF6961"

FONT_FAMILY = "Segoe UI" if sys.platform == "win32" else "Noto Sans"


def qc(hex_or_color, alpha: float | None = None) -> QColor:
    c = QColor(hex_or_color)
    if alpha is not None:
        c.setAlphaF(alpha)
    return c


def mix(a, b, t: float) -> QColor:
    a, b = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
        round(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def font(px: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(FONT_FAMILY)
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def dark_palette() -> QPalette:
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, QColor(BG))
    p.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    p.setColor(QPalette.ColorRole.Base, QColor(FIELD))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor(CARD))
    p.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    p.setColor(QPalette.ColorRole.Button, QColor(CONTROL))
    p.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    p.setColor(QPalette.ColorRole.ToolTipBase, QColor(CARD_RAISED))
    p.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    p.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    p.setColor(QPalette.ColorRole.PlaceholderText, QColor(TEXT_3))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(TEXT_3))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor(TEXT_3))
    return p


STYLESHEET = f"""
QWidget {{
    color: {TEXT};
    font-family: "{FONT_FAMILY}";
    font-size: 13px;
}}
QMainWindow, QWidget#Screen {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel#Display {{ font-size: 26px; font-weight: 600; color: {TEXT}; }}
QLabel#Title {{ font-size: 22px; font-weight: 600; color: {TEXT}; }}
QLabel#Section {{ font-size: 15px; font-weight: 600; color: {TEXT}; }}
QLabel#Body {{ font-size: 14px; color: {TEXT_2}; }}
QLabel#Muted {{ color: {TEXT_2}; }}
QLabel#Caption {{ font-size: 12px; color: {TEXT_3}; }}
QLabel#StatValue {{ font-size: 20px; font-weight: 600; color: {TEXT}; }}
QLabel#Counter {{ font-size: 15px; font-weight: 600; color: {TEXT}; }}
QLabel#Warn {{ font-size: 13px; font-weight: 600; color: {WARN}; }}
QLabel#WarnBody {{ font-size: 12px; color: #D9C7A6; }}
QLabel#Notice {{ font-size: 12px; color: {TEXT_2}; }}
QLineEdit {{
    background: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 10px;
    color: {TEXT};
    selection-background-color: {ACCENT};
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit:read-only {{ color: {TEXT_2}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px 1px 2px 1px; }}
QScrollBar::handle:vertical {{ background: #2C3038; border-radius: 4px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: #3A3F4A; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
QToolTip {{
    background: {CARD_RAISED};
    color: {TEXT};
    border: 1px solid {BORDER_HI};
    padding: 6px 8px;
    border-radius: 6px;
}}
QMessageBox {{ background: {CARD}; }}
QMessageBox QPushButton {{
    background: {CONTROL}; border: 1px solid {BORDER}; border-radius: 7px;
    padding: 6px 16px; min-width: 72px;
}}
QMessageBox QPushButton:hover {{ background: {CONTROL_HOVER}; }}
"""
