# -*- coding: utf-8 -*-
"""
Application-wide look and feel for the IOT Clinic Medication System
(medication_sys/ and Clinic/): one font family, one type scale, one palette,
and one set of button / input / table / dialog styles.

Sizes are designed for a 1366x768 HDMI monitor and scale up smoothly for
1920x1080 (about 1.24x). Call apply_app_theme(app) once after creating the
QApplication; every window and dialog then inherits the theme.

Screens do not set inline stylesheets. They tag widgets with properties
(style(widget, variant="success"), role="title", ...) and this stylesheet
styles them. Purely visual - no Airtable, barcode or printer logic.
"""

import os

from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QFrame, QScrollArea, QSizePolicy, QStackedWidget,
    QLineEdit, QAbstractSpinBox, QComboBox, QTextEdit, QPlainTextEdit,
    QGraphicsDropShadowEffect, QStyledItemDelegate, QStyle
)
from PyQt5.QtCore import Qt, QObject, QEvent, QTimer, QSize, QRect, QRectF
from PyQt5.QtGui import QCursor, QFont, QFontDatabase, QColor

import app_icons


# ---------------------------------------------------------------------------
# Typography
# ---------------------------------------------------------------------------
# First installed family wins: Segoe UI on Windows; on Raspberry Pi OS
# (no Segoe UI) Noto Sans / DejaVu Sans, which cover Latin, Hebrew and Arabic.
FONT_CANDIDATES = ["Segoe UI", "Noto Sans", "DejaVu Sans", "Arial"]

# Base sizes in px at 1366x768 (scaled by scale()).
SIZE_DISPLAY = 40   # main menu headline
SIZE_TITLE = 30     # screen titles
SIZE_SECTION = 24   # card / section headings, patient name
SIZE_BODY = 20      # body text, inputs, table cells, dialog text
SIZE_BUTTON = 19    # buttons
SIZE_TILE = 24      # large menu buttons
SIZE_HINT = 17      # subtitles, helper and status text
SIZE_LABEL = 16     # form field labels, table headers
SIZE_STAT = 34      # numbers on dashboard stat cards

# ---------------------------------------------------------------------------
# Colours (text colours meet WCAG AA on their backgrounds)
# ---------------------------------------------------------------------------
C_PAGE = "#F8FAFC"
C_PAGE_TINT = "#EEF0FF"      # top of the page background wash
C_SURFACE = "#FFFFFF"
C_SUNKEN = "#F8FAFC"
C_SECONDARY = "#F1F5F9"     # back / secondary buttons
C_BORDER = "#CBD5E1"
C_DIVIDER = "#E2E8F0"
C_TEXT = "#0F172A"
C_MUTED = "#475569"
C_PRIMARY = "#4F46E5"
C_PRIMARY_LIGHT = "#6366F1"  # top of the primary button gradient
C_PRIMARY_BORDER = "#C7D2FE"
C_PRIMARY_HOVER = "#4338CA"
C_PRIMARY_PRESSED = "#3730A3"
C_PRIMARY_SOFT = "#EEF2FF"
C_SUCCESS = "#047857"
C_WARNING = "#B45309"
C_WARNING_SOFT = "#FFFBEB"
C_SUCCESS_HOVER = "#065F46"
C_SUCCESS_SOFT = "#ECFDF5"
C_DANGER = "#B91C1C"
C_DANGER_HOVER = "#991B1B"
C_DANGER_SOFT = "#FEF2F2"
C_DISABLED_BG = "#E2E8F0"
C_DISABLED_TEXT = "#64748B"

# ---------------------------------------------------------------------------
# Sizing (base px at 1366x768; touch targets >= 48 px)
# ---------------------------------------------------------------------------
H_BUTTON = 54
H_TILE = 72         # large menu buttons (58 px on an 800x480 screen)
H_INPUT = 52
H_ROW = 50
RADIUS = 10
MARGIN = 24
SPACING = 14

_BASE_W, _BASE_H = 1366, 768
_scale = None
_font_family = None


def scale_for_size(width, height):
    """Scale factor for an available screen area (1.0 at 1366x768, ~1.24 at 1920x1080)."""
    raw = min(width / _BASE_W, (height + 40) / _BASE_H)
    # Damped so 1080p gets bigger text without becoming oversized.
    return max(0.8, min(1.6, 1.0 + (raw - 1.0) * 0.6))


def target_screen():
    """
    The screen the application window is shown on (and sized for).

    CLINIC_SCREEN=<index or name> picks one explicitly; otherwise the screen
    under the mouse/touch point at start-up (the monitor the kiosk is being
    used on), falling back to the primary screen. Sizing for the primary
    screen while the window opens on another monitor (e.g. a laptop panel
    plus the HDMI monitor) made every screen too big for its window.
    """
    app = QApplication.instance()
    if app is None:
        return None
    screens = app.screens()
    wanted = os.environ.get("CLINIC_SCREEN", "").strip()
    if wanted:
        for index, screen in enumerate(screens):
            if wanted == str(index) or wanted == screen.name():
                return screen
    return app.screenAt(QCursor.pos()) or app.primaryScreen()


def scale():
    """Scale factor for the target screen (CLINIC_UI_SCALE=<number> overrides)."""
    global _scale
    if _scale is None:
        _scale = 1.0
        override = os.environ.get("CLINIC_UI_SCALE", "").strip()
        screen = target_screen()
        if override:
            try:
                _scale = max(0.6, min(2.5, float(override)))
            except ValueError:
                override = ""
        if not override and screen is not None:
            geo = screen.availableGeometry()
            _scale = scale_for_size(geo.width(), geo.height())
    return _scale


def size_stacks_to_current_page(root):
    """
    Make every QStackedWidget under `root` (and root itself) take its minimum
    size from the page being shown, not from its largest page.

    By default a stack is as wide as its widest page (e.g. a wide table
    screen), so a simple screen such as the kiosk welcome page was
    centred in an area wider than the window - it looked shifted right and was
    cut off at the edge. Hidden pages get an Ignored size policy so they do
    not count; the shown page keeps its own policy.
    """
    stacks = root.findChildren(QStackedWidget)
    if isinstance(root, QStackedWidget):
        stacks.append(root)
    for stack in stacks:
        if stack.property("sized_to_current_page"):
            continue
        stack.setProperty("sized_to_current_page", True)

        def refresh(_index=None, stack=stack):
            current = stack.currentWidget()
            for i in range(stack.count()):
                page = stack.widget(i)
                original = page.property("own_size_policy")
                if original is None:
                    original = page.sizePolicy()
                    page.setProperty("own_size_policy", original)
                if page is current:
                    page.setSizePolicy(original)
                else:
                    page.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
                page.updateGeometry()
            stack.updateGeometry()

        stack.currentChanged.connect(refresh)
        refresh()


def available_area(widget=None):
    """Usable desktop area (QRect) of the screen a widget is on, or of the target screen."""
    screen = None
    if widget is not None and widget.isVisible() and widget.windowHandle() is not None:
        screen = widget.windowHandle().screen()
    screen = screen or target_screen()
    return screen.availableGeometry() if screen is not None else None


def show_main_window(window):
    """Open a top-level window maximised on the screen the UI was sized for."""
    screen = target_screen()
    if screen is not None:
        window.move(screen.availableGeometry().topLeft())
    window.showMaximized()


class _MinimumSizeHolder(QWidget):
    """
    Holds one child and reports only the child's *minimum* size to a scroll
    area. A QStackedWidget reports the height-for-width of its tallest page -
    including hidden pages - and QScrollArea would size the content to that,
    showing a scroll bar on screens that actually fit (e.g. 800x480).
    """

    def __init__(self, child):
        super().__init__()
        self.child = child
        child.setParent(self)

    def minimumSizeHint(self):
        return self.child.minimumSizeHint().expandedTo(self.child.minimumSize())

    def sizeHint(self):
        return self.minimumSizeHint()

    def resizeEvent(self, event):
        self.child.setGeometry(self.rect())
        super().resizeEvent(event)

    def event(self, event):
        if event.type() == QEvent.LayoutRequest:
            self.updateGeometry()
        return super().event(event)


def scroll_guard(widget):
    """
    Wrap a whole window's content so that, if the window is ever smaller than
    the layout needs, it scrolls instead of being cut off at the screen edge.
    No scroll bars appear while everything fits.
    """
    widget = _MinimumSizeHolder(widget)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    # Never take focus on a click, so a click on empty space does not steal
    # focus from the scanner input or a field being typed in.
    area.setFocusPolicy(Qt.NoFocus)
    area.viewport().setProperty("role", "page")
    area.setWidget(widget)
    return area


def px(value):
    """Scale a base pixel value for the current monitor."""
    return int(round(value * scale()))


def font_family():
    """Return the first available family from FONT_CANDIDATES."""
    global _font_family
    if _font_family is None:
        available = set(QFontDatabase().families())
        _font_family = next(
            (name for name in FONT_CANDIDATES if name in available),
            "Sans Serif"
        )
    return _font_family


def stylesheet():
    """Single stylesheet for every screen and dialog in the application."""
    p = px
    arrow = app_icons.save_png("chevron-down", C_MUTED, 16)
    primary_grad = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {C_PRIMARY_LIGHT}, stop:1 {C_PRIMARY})"
    primary_grad_hover = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {C_PRIMARY}, stop:1 {C_PRIMARY_HOVER})"
    success_grad = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #059669, stop:1 {C_SUCCESS})"
    danger_grad = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #DC2626, stop:1 {C_DANGER})"
    return f"""
    QWidget {{
        font-family: "{font_family()}";
        font-size: {p(SIZE_BODY)}px;
        color: {C_TEXT};
    }}
    QDialog, QMessageBox {{ background-color: {C_SURFACE}; }}

    /* Soft indigo wash at the top of every screen. */
    QWidget[role="page"] {{
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                    stop:0 {C_PAGE_TINT}, stop:0.45 {C_PAGE}, stop:1 {C_PAGE});
    }}

    QFrame[role="card"] {{
        background-color: {C_SURFACE};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 6)}px;
    }}
    QFrame[role="panel"] {{
        background-color: {C_SUNKEN};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 4)}px;
    }}
    QFrame[role="card"] QLabel, QFrame[role="panel"] QLabel {{ border: none; background: transparent; }}

    /* ---------- Text ---------- */
    QLabel[role="display"] {{ font-size: {p(SIZE_DISPLAY)}px; font-weight: bold; color: {C_TEXT}; }}
    QLabel[role="title"]   {{ font-size: {p(SIZE_TITLE)}px; font-weight: bold; color: {C_TEXT}; }}
    QLabel[role="section"] {{ font-size: {p(SIZE_SECTION)}px; font-weight: bold; color: {C_TEXT}; }}
    QLabel[role="subtitle"] {{ font-size: {p(SIZE_HINT)}px; color: {C_MUTED}; }}
    QLabel[role="emphasis"] {{ font-size: {p(SIZE_BODY)}px; font-weight: bold; color: {C_PRIMARY}; }}
    QLabel[role="eyebrow"] {{
        font-size: {p(SIZE_LABEL)}px; font-weight: bold; color: {C_PRIMARY};
    }}
    QLabel[role="field-label"] {{
        font-size: {p(SIZE_LABEL)}px; font-weight: bold; color: {C_MUTED};
    }}
    QLabel[role="field-value"] {{ font-size: {p(SIZE_BODY)}px; color: {C_TEXT}; }}
    QLabel[role="row-text"] {{ font-size: {p(SIZE_BODY)}px; font-weight: bold; color: {C_TEXT}; }}
    QLabel[role="chip"] {{
        font-size: {p(SIZE_LABEL)}px; font-weight: bold; color: {C_PRIMARY};
        background-color: {C_PRIMARY_SOFT}; border: 1px solid {C_PRIMARY_BORDER};
        border-radius: {p(12)}px; padding: {p(4)}px {p(12)}px;
    }}

    QLabel[role="status"] {{
        font-size: {p(SIZE_HINT)}px; font-weight: bold;
        border-radius: {p(RADIUS)}px; padding: {p(10)}px {p(14)}px;
        min-height: {p(22)}px;
    }}
    QLabel[role="status"][kind="error"]   {{ color: {C_DANGER}; background-color: {C_DANGER_SOFT}; border: 1px solid #FECACA; }}
    QLabel[role="status"][kind="success"] {{ color: {C_SUCCESS}; background-color: {C_SUCCESS_SOFT}; border: 1px solid #A7F3D0; }}
    QLabel[role="status"][kind="info"]    {{ color: {C_PRIMARY_HOVER}; background-color: {C_PRIMARY_SOFT}; border: 1px solid {C_PRIMARY_BORDER}; }}
    QLabel[role="status"][kind="muted"]   {{ color: {C_MUTED}; background-color: {C_SECONDARY}; border: 1px solid {C_DIVIDER}; }}

    /* ---------- Buttons (default = primary; also used by dialogs) ---------- */
    QPushButton {{
        background: {primary_grad};
        color: #FFFFFF;
        border: none;
        border-radius: {p(RADIUS + 2)}px;
        font-size: {p(SIZE_BUTTON)}px;
        font-weight: bold;
        padding: 0px {p(20)}px;
        min-height: {p(H_BUTTON)}px;
    }}
    QPushButton:hover   {{ background: {primary_grad_hover}; }}
    QPushButton:pressed {{ background: {C_PRIMARY_PRESSED}; }}
    QPushButton:disabled {{ background: {C_DISABLED_BG}; color: {C_DISABLED_TEXT}; }}

    QPushButton[variant="success"] {{ background: {success_grad}; }}
    QPushButton[variant="success"]:hover {{ background: {C_SUCCESS_HOVER}; }}
    QPushButton[variant="danger"] {{ background: {danger_grad}; }}
    QPushButton[variant="danger"]:hover {{ background: {C_DANGER_HOVER}; }}

    QPushButton[variant="secondary"], QPushButton[variant="tab"] {{
        background: {C_SURFACE};
        color: {C_TEXT};
        border: 1px solid {C_DIVIDER};
    }}
    QPushButton[variant="secondary"]:hover, QPushButton[variant="tab"]:hover {{
        background: {C_SECONDARY}; border-color: {C_BORDER};
    }}
    QPushButton[variant="secondary"]:pressed {{ background: {C_DIVIDER}; }}
    QPushButton[variant="tab"] {{ background: transparent; border-color: transparent; color: {C_MUTED}; }}
    QPushButton[variant="tab"]:checked {{
        background: {C_PRIMARY_SOFT}; color: {C_PRIMARY_HOVER}; border: 1px solid {C_PRIMARY_BORDER};
    }}

    QPushButton[variant="ghost"] {{
        background: transparent;
        color: {C_MUTED};
        border: 1px solid transparent;
    }}
    QPushButton[variant="ghost"]:hover {{ color: {C_TEXT}; background: {C_SURFACE}; border-color: {C_DIVIDER}; }}

    QPushButton[btn_size="large"] {{
        min-height: {p(H_TILE)}px;
        font-size: {p(SIZE_TILE)}px;
        border-radius: {p(RADIUS + 6)}px;
    }}
    QPushButton[btn_size="small"] {{
        min-height: {p(38)}px;
        padding: 0px {p(14)}px;
        font-size: {p(SIZE_HINT)}px;
        border-radius: {p(RADIUS)}px;
    }}

    /* Menu tiles: icon badge + title + description + chevron. */
    QPushButton[variant="tile"] {{
        background: {C_SURFACE};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 8)}px;
        padding: 0px;
        text-align: left;
    }}
    QPushButton[variant="tile"]:hover {{ border-color: {C_PRIMARY_BORDER}; background: #FCFCFF; }}
    QPushButton[variant="tile"]:pressed {{ background: {C_PRIMARY_SOFT}; border-color: {C_PRIMARY}; }}
    QLabel[role="tile-title"] {{ font-size: {p(SIZE_TILE - 2)}px; font-weight: bold; color: {C_TEXT}; background: transparent; }}
    QLabel[role="tile-desc"] {{ font-size: {p(SIZE_HINT)}px; color: {C_MUTED}; background: transparent; }}
    QLabel[role="tile-icon"] {{ background: transparent; }}

    /* ---------- Inputs ---------- */
    QLineEdit, QComboBox, QDateEdit, QSpinBox {{
        background-color: {C_SURFACE};
        border: 2px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 2)}px;
        padding: 0px {p(12)}px;
        min-height: {p(H_INPUT - 4)}px;
        font-size: {p(SIZE_BODY)}px;
        color: {C_TEXT};
        selection-background-color: {C_PRIMARY};
    }}
    QLineEdit:hover, QComboBox:hover, QDateEdit:hover, QSpinBox:hover {{ border-color: {C_BORDER}; }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {{
        border-color: {C_PRIMARY};
        background-color: {C_SURFACE};
    }}
    QLineEdit:read-only {{ background-color: {C_SECONDARY}; color: {C_MUTED}; border-color: {C_DIVIDER}; }}
    QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QSpinBox:disabled {{
        background-color: {C_SECONDARY};
        color: {C_DISABLED_TEXT};
    }}
    QLineEdit[role="scanner"] {{
        background: transparent; border: none; color: transparent;
        min-height: 0px; padding: 0px;
    }}
    QComboBox::drop-down, QDateEdit::drop-down {{
        subcontrol-origin: padding; subcontrol-position: center right;
        width: {p(34)}px; border: none;
    }}
    QComboBox::down-arrow, QDateEdit::down-arrow {{
        image: url("{arrow}"); width: {p(16)}px; height: {p(16)}px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {C_SURFACE};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS)}px;
        padding: {p(4)}px;
        selection-background-color: {C_PRIMARY_SOFT};
        selection-color: {C_TEXT};
        font-size: {p(SIZE_BODY)}px;
        outline: none;
    }}
    /* Spin box: native step arrows, kept inside the rounded border. */
    QSpinBox {{ padding-right: {p(4)}px; }}
    QSpinBox::up-button, QSpinBox::down-button {{ width: {p(32)}px; margin-right: {p(4)}px; }}
    QSpinBox::up-button {{ margin-top: {p(4)}px; }}
    QSpinBox::down-button {{ margin-bottom: {p(4)}px; }}

    QCheckBox {{ spacing: {p(8)}px; }}
    QCheckBox::indicator {{ width: {p(24)}px; height: {p(24)}px; }}

    /* ---------- Lists ---------- */
    QListWidget {{
        background-color: {C_SURFACE};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 4)}px;
        font-size: {p(SIZE_BODY)}px;
        outline: none;
        padding: {p(4)}px;
    }}
    QListWidget::item {{
        padding: {p(12)}px {p(12)}px;
        border-bottom: 1px solid {C_SECONDARY};
        color: {C_TEXT};
        border-radius: {p(RADIUS - 2)}px;
    }}
    QListWidget::item:hover    {{ background-color: {C_PAGE}; }}
    QListWidget::item:selected {{ background-color: {C_PRIMARY_SOFT}; color: {C_TEXT}; }}
    /* Lists whose rows are widgets or painted by a delegate: the row
       handles its own padding. */
    QListWidget[role="widget-list"]::item, QListWidget[role="person-list"]::item {{ padding: 0px; border: none; }}

    /* ---------- Tables ---------- */
    QTableWidget, QTableView {{
        background-color: {C_SURFACE};
        alternate-background-color: #FBFCFE;
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 4)}px;
        gridline-color: {C_SECONDARY};
        font-size: {p(SIZE_BODY)}px;
        selection-background-color: {C_PRIMARY_SOFT};
        selection-color: {C_TEXT};
        outline: none;
    }}
    QTableWidget::item, QTableView::item {{
        padding: {p(4)}px {p(12)}px; border: none; border-bottom: 1px solid {C_SECONDARY};
    }}
    QTableWidget::item:hover, QTableView::item:hover {{ background-color: {C_PAGE}; }}
    QTableWidget::item:selected, QTableView::item:selected {{ background-color: {C_PRIMARY_SOFT}; color: {C_TEXT}; }}
    QHeaderView {{ background: transparent; border: none; }}
    QHeaderView::section {{
        background-color: {C_SURFACE};
        color: {C_MUTED};
        font-size: {p(SIZE_LABEL)}px;
        font-weight: bold;
        border: none;
        border-bottom: 1px solid {C_DIVIDER};
        padding: {p(12)}px {p(12)}px;
    }}
    QHeaderView::section:first {{ border-top-left-radius: {p(RADIUS + 4)}px; }}
    QHeaderView::section:last {{ border-top-right-radius: {p(RADIUS + 4)}px; }}
    QTableCornerButton::section {{ background-color: {C_SURFACE}; border: none; }}

    /* ---------- Scrolling (slim, but easy to grab by touch) ---------- */
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{
        background: transparent; width: {p(12)}px; margin: {p(6)}px 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {C_BORDER}; min-height: {p(48)}px; border-radius: {p(4)}px;
    }}
    QScrollBar:horizontal {{
        background: transparent; height: {p(12)}px; margin: 2px {p(6)}px;
    }}
    QScrollBar::handle:horizontal {{
        background: {C_BORDER}; min-width: {p(48)}px; border-radius: {p(4)}px;
    }}
    QScrollBar::handle:hover {{ background: #94A3B8; }}
    QScrollBar::handle:pressed {{ background: {C_MUTED}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

    /* ---------- Read-only profile card (label | value rows) ---------- */
    QFrame[role="profile-card"] {{
        background-color: {C_SURFACE};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 6)}px;
    }}
    QFrame[role="profile-hero"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C_PRIMARY_SOFT}, stop:1 {C_SURFACE});
        border: none;
        border-bottom: 1px solid {C_DIVIDER};
        border-top-left-radius: {p(RADIUS + 6)}px;
        border-top-right-radius: {p(RADIUS + 6)}px;
    }}
    QFrame[role="profile-row"] {{
        background: transparent;
        border: none;
        border-bottom: 1px solid {C_SECONDARY};
    }}
    QFrame[role="profile-row"][last="true"] {{ border-bottom: none; }}
    QFrame[role="profile-card"] QLabel {{ border: none; background: transparent; }}
    QLabel[role="profile-label"] {{
        font-size: {p(SIZE_LABEL + 1)}px; font-weight: bold; color: {C_MUTED};
    }}
    QLabel[role="profile-value"] {{ font-size: {p(SIZE_BODY)}px; color: {C_TEXT}; }}
    QLabel[role="profile-name"] {{ font-size: {p(SIZE_SECTION + 1)}px; font-weight: bold; color: {C_TEXT}; }}

    /* ---------- App bar (top of the main window) ---------- */
    QFrame[role="appbar"] {{
        background-color: {C_SURFACE};
        border: none;
        border-bottom: 1px solid {C_DIVIDER};
    }}
    QFrame[role="appbar"] QLabel {{ background: transparent; border: none; }}
    QLabel[role="appbar-title"] {{ font-size: {p(SIZE_SECTION - 2)}px; font-weight: bold; color: {C_TEXT}; }}
    QLabel[role="appbar-section"] {{ font-size: {p(SIZE_HINT + 1)}px; font-weight: bold; color: {C_MUTED}; }}
    QLabel[role="appbar-clock"] {{ font-size: {p(SIZE_BODY)}px; font-weight: bold; color: {C_TEXT}; }}
    QLabel[role="pill"] {{
        font-size: {p(SIZE_LABEL)}px; font-weight: bold;
        border-radius: {p(13)}px; padding: {p(4)}px {p(12)}px;
    }}
    QLabel[role="pill"][kind="online"]   {{ color: {C_SUCCESS}; background-color: {C_SUCCESS_SOFT}; border: 1px solid #A7F3D0; }}
    QLabel[role="pill"][kind="offline"]  {{ color: {C_DANGER}; background-color: {C_DANGER_SOFT}; border: 1px solid #FECACA; }}
    QLabel[role="pill"][kind="warning"]  {{ color: {C_WARNING}; background-color: {C_WARNING_SOFT}; border: 1px solid #FDE68A; }}
    QLabel[role="pill"][kind="checking"] {{ color: {C_MUTED}; background-color: {C_SECONDARY}; border: 1px solid {C_DIVIDER}; }}

    /* ---------- Dashboard stat cards ---------- */
    QPushButton[variant="stat"] {{
        background: {C_SURFACE};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 6)}px;
        padding: 0px;
        text-align: left;
    }}
    QPushButton[variant="stat"]:hover {{ border-color: {C_PRIMARY_BORDER}; background: #FCFCFF; }}
    QPushButton[variant="stat"]:pressed {{ background: {C_PRIMARY_SOFT}; border-color: {C_PRIMARY}; }}
    QLabel[role="section-label"] {{
        font-size: {p(SIZE_LABEL)}px; font-weight: bold; color: {C_MUTED};
    }}
    QLabel[role="stat-value"] {{ font-size: {p(SIZE_STAT)}px; font-weight: bold; color: {C_TEXT}; }}
    QLabel[role="stat-value"][kind="primary"] {{ color: {C_PRIMARY}; }}
    QLabel[role="stat-value"][kind="success"] {{ color: {C_SUCCESS}; }}
    QLabel[role="stat-value"][kind="warning"] {{ color: {C_WARNING}; }}
    QLabel[role="stat-value"][kind="danger"]  {{ color: {C_DANGER}; }}
    QLabel[role="stat-caption"] {{ font-size: {p(SIZE_HINT)}px; font-weight: bold; color: {C_MUTED}; }}

    /* ---------- Dialogs ---------- */
    QMessageBox QLabel {{ font-size: {p(SIZE_BODY)}px; color: {C_TEXT}; }}
    QMessageBox QLabel#qt_msgbox_label {{ min-width: {p(400)}px; }}
    QMessageBox QPushButton {{ min-width: {p(130)}px; }}

    QToolTip {{
        background-color: {C_TEXT}; color: #FFFFFF; border: none;
        padding: {p(6)}px; font-size: {p(SIZE_HINT)}px;
    }}
    """


def apply_app_theme(app=None):
    """Apply the theme to the whole application (call once at start-up)."""
    app = app or QApplication.instance()
    if app is None:
        return
    font = QFont(font_family())
    font.setPixelSize(px(SIZE_BODY))
    app.setFont(font)
    app.setStyleSheet(stylesheet())
    app.setProperty("clinic_theme_applied", True)


def is_app_themed():
    app = QApplication.instance()
    return bool(app and app.property("clinic_theme_applied"))


def apply_theme(widget):
    """Theme one top-level widget when the app-wide theme is not active."""
    if not is_app_themed():
        widget.setStyleSheet(stylesheet())


# ---------------------------------------------------------------------------
# Tagging helpers
# ---------------------------------------------------------------------------
def repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def style(widget, role=None, variant=None, size=None):
    """Tag a widget for the stylesheet. Buttons also get a pointing cursor."""
    if role is not None:
        widget.setProperty("role", role)
    if variant is not None:
        widget.setProperty("variant", variant)
    if size is not None:
        widget.setProperty("btn_size", size)
    if isinstance(widget, QPushButton):
        widget.setCursor(QCursor(Qt.PointingHandCursor))
        # Touch/scanner UI: tapping a button must not take keyboard focus
        # away from the scanner field or the field being typed in.
        widget.setFocusPolicy(Qt.NoFocus)
        widget.setAutoDefault(False)
        auto_icon(widget)
    repolish(widget)
    return widget


# ---------------------------------------------------------------------------
# Icons
# ---------------------------------------------------------------------------
# Button text (lower case, '&' unescaped) -> icon, matched by prefix.
_BUTTON_ICON_RULES = (
    (("back", "cancel"), "back"),
    (("done", "confirm", "complete"), "check"),
    (("print",), "printer"),
    (("log out", "exit"), "logout"),
    (("add new staff", "create new"), "plus"),
    (("sync",), "refresh"),
    (("purge", "delete"), "trash"),
    (("edit",), "edit"),
    (("verify cloud",), "search"),
)


def icon(name, color=None, size=None):
    """QIcon for an app_icons drawing (default colour: body text)."""
    return app_icons.qicon(name, color or C_TEXT, size or px(20))


def auto_icon(button):
    """Give a button the icon its label implies (Back -> arrow, Print -> printer...)."""
    if not button.icon().isNull() or button.property("variant") in ("tile", "tab"):
        return
    text = button.text().replace("&&", "&").strip().lower()
    name = next((icon_name for prefixes, icon_name in _BUTTON_ICON_RULES
                 if text.startswith(prefixes)), None)
    if name is None:
        return
    variant = button.property("variant")
    color = {"secondary": C_TEXT, "ghost": C_MUTED}.get(variant, "#FFFFFF")
    size = px(16) if button.property("btn_size") == "small" else px(18)
    button.setIcon(app_icons.qicon(name, color, size))
    button.setIconSize(QSize(size, size))


def add_search_icon(line_edit, name="search"):
    """Magnifier (or scan) icon inside the left edge of a search box."""
    line_edit.addAction(app_icons.qicon(name, "#94A3B8", px(20)), QLineEdit.LeadingPosition)
    return line_edit


def add_shadow(widget, blur=28, offset_y=6, alpha=26):
    """Soft elevation shadow (use on a few small widgets - it costs repaints)."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(px(blur))
    effect.setOffset(0, px(offset_y))
    effect.setColor(QColor(15, 23, 42, alpha))
    widget.setGraphicsEffect(effect)
    return widget


def make_badge(icon_name, size=56, fg=None, bg=None):
    """Icon on a soft rounded square, e.g. at the top of a card or dialog."""
    label = QLabel()
    label.setProperty("role", "tile-icon")
    label.setPixmap(app_icons.badge(icon_name, fg or C_PRIMARY, bg or C_PRIMARY_SOFT, px(size)))
    label.setFixedSize(px(size), px(size))
    return label


class MenuTile(QPushButton):
    """
    Large menu button: icon badge, title, one-line description and a chevron.
    Behaves like any QPushButton (clicked signal, setVisible, setEnabled).
    """

    def __init__(self, title, description="", icon_name="chevron-right",
                 accent=None, accent_soft=None, parent=None, large=False):
        super().__init__(parent)
        self.setProperty("variant", "tile")
        self._base_height = px(H_TILE + (40 if large else 12))
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setAutoDefault(False)
        self.setAccessibleName(title)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

        row = QHBoxLayout(self)
        row.setContentsMargins(px(18), px(14), px(18), px(14))
        row.setSpacing(px(16))

        self.badge = make_badge(icon_name, 68 if large else 56, accent or C_PRIMARY, accent_soft or C_PRIMARY_SOFT)
        row.addWidget(self.badge, 0, Qt.AlignVCenter)

        text_box = QVBoxLayout()
        text_box.setSpacing(px(2))
        text_box.addStretch(1)  # keep title + description centred vertically
        self.title_label = make_label(title, "tile-title")
        text_box.addWidget(self.title_label)
        self.desc_label = make_label(description, "tile-desc", word_wrap=True)
        self.desc_label.setVisible(bool(description))
        text_box.addWidget(self.desc_label)
        text_box.addStretch(1)
        row.addLayout(text_box, 1)

        chevron = QLabel()
        chevron.setProperty("role", "tile-icon")
        chevron.setPixmap(app_icons.pixmap("chevron-right", "#94A3B8", px(18)))
        row.addWidget(chevron, 0, Qt.AlignVCenter)

        # Clicks on the labels belong to the tile.
        for child in (self.badge, self.title_label, self.desc_label, chevron):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setMinimumHeight(self._base_height)

    def text(self):
        return self.title_label.text()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Grow when the description wraps onto a second line (parent layouts
        # size rows from the one-line height otherwise, clipping the text).
        needed = max(self._base_height, self.layout().totalHeightForWidth(self.width()))
        if needed != self.minimumHeight():
            self.setMinimumHeight(needed)

    def sizeHint(self):
        return self.layout().sizeHint().expandedTo(QSize(0, self._base_height))

    def minimumSizeHint(self):
        return self.layout().minimumSize()


def prepare_dialog(dialog):
    """Common dialog setup: no "?" help button in the title bar (Windows)."""
    dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowContextHelpButtonHint)
    return dialog


def make_hidden_scanner(parent, on_scan):
    """
    Invisible input that receives a keyboard-wedge scanner's text + Enter.
    It is a child of `parent` but not in any layout, so it takes no space
    and does not shift the visible fields.
    """
    field = QLineEdit(parent)
    field.setProperty("role", "scanner")
    field.setFixedSize(1, 1)
    field.move(0, 0)
    field.returnPressed.connect(on_scan)
    return field


def clean_display(value):
    """
    Turn a raw Airtable value into display text: ['Russian'] -> 'Russian',
    lists joined with ', ', linked/collaborator dicts -> their name/text.
    """
    if value is None:
        return ""
    if isinstance(value, dict):
        for key in ("name", "text", "value", "email", "url"):
            if value.get(key):
                return str(value[key]).strip()
        return ""
    if isinstance(value, (list, tuple)):
        parts = [clean_display(item) for item in value]
        return ", ".join(part for part in parts if part)
    text = str(value).strip()
    return "" if text.lower() in ("none", "null", "nan") else text


def form_grid(fields, columns=2):
    """
    Lay out (label_text, widget) pairs in a grid of labelled cells.
    Returns (grid_layout, {label_text: QLabel}).
    """
    grid = QGridLayout()
    grid.setHorizontalSpacing(px(SPACING + 4))
    grid.setVerticalSpacing(px(SPACING - 4))
    labels = {}
    for index, (text, widget) in enumerate(fields):
        cell = QVBoxLayout()
        cell.setSpacing(px(4))
        label = make_label(text, "field-label")
        labels[text] = label
        cell.addWidget(label)
        cell.addWidget(widget)
        grid.addLayout(cell, index // columns, index % columns)
    for column in range(columns):
        grid.setColumnStretch(column, 1)
    return grid, labels


def style_table(table):
    """Readable row height and header for data tables."""
    table.verticalHeader().setDefaultSectionSize(px(H_ROW + 4))
    table.setMouseTracking(True)  # row hover highlight
    table.verticalHeader().setVisible(False)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    # Headers line up with the (left-aligned) cell text below them.
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return table


# ---------------------------------------------------------------------------
# Widget factories
# ---------------------------------------------------------------------------
def make_page():
    page = QWidget()
    page.setProperty("role", "page")
    page.setAttribute(Qt.WA_StyledBackground, True)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(px(MARGIN), px(MARGIN - 6), px(MARGIN), px(MARGIN - 6))
    layout.setSpacing(px(SPACING))
    return page, layout


def make_card(margins=(24, 20, 24, 20), role="card"):
    card = QFrame()
    card.setProperty("role", role)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(*[px(m) for m in margins])
    layout.setSpacing(px(SPACING - 4))
    return card, layout


def make_label(text, role="field-value", word_wrap=False):
    label = QLabel(text)
    label.setProperty("role", role)
    label.setWordWrap(word_wrap)
    return label


def make_button(text, variant="primary", size=None, min_width=None, focusable=False):
    button = QPushButton(text)
    if variant != "primary":
        button.setProperty("variant", variant)
    if size:
        button.setProperty("btn_size", size)
    if min_width:
        button.setMinimumWidth(px(min_width))
    button.setCursor(QCursor(Qt.PointingHandCursor))
    if not focusable:
        button.setFocusPolicy(Qt.NoFocus)  # keep keyboard/scanner focus where it is
        button.setAutoDefault(False)       # Enter in a dialog field must not press it
    auto_icon(button)
    return button


def make_header(title_text, subtitle_text="", left=None, right=()):
    """Standard screen header: [left button] Title / subtitle ... [right buttons]."""
    row = QHBoxLayout()
    row.setSpacing(px(SPACING - 2))

    if left is not None:
        row.addWidget(left, alignment=Qt.AlignVCenter)

    text_box = QVBoxLayout()
    text_box.setSpacing(2)
    title = make_label(title_text, "title")
    text_box.addWidget(title)
    subtitle = None
    if subtitle_text:
        subtitle = make_label(subtitle_text, "subtitle", word_wrap=True)
        text_box.addWidget(subtitle)
    row.addLayout(text_box, stretch=1)

    for widget in right:
        row.addWidget(widget, alignment=Qt.AlignVCenter)

    return row, title, subtitle


def make_title_block(title_text, subtitle_text="", icon_name=None, accent=None, accent_soft=None):
    """Screen title with an optional icon badge and one-line description.
    Returns (widget, title_label, subtitle_label)."""
    block = QWidget()
    row = QHBoxLayout(block)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(px(12))
    # (icon_name / accent are accepted for compatibility; titles carry no
    # decorative badge.)
    text_box = QVBoxLayout()
    text_box.setSpacing(0)
    title = make_label(title_text, "title")
    text_box.addWidget(title)
    subtitle = make_label(subtitle_text, "subtitle", word_wrap=True)
    subtitle.setVisible(bool(subtitle_text))
    text_box.addWidget(subtitle)
    row.addLayout(text_box, 1)
    return block, title, subtitle


def make_status_label():
    label = QLabel("")
    label.setProperty("role", "status")
    label.setProperty("kind", "none")
    label.setWordWrap(True)
    label.hide()
    return label


def set_status(label, text, kind):
    """kind: 'error', 'success', 'info', 'muted' or 'none'."""
    label.setText(text or "")
    label.setProperty("kind", kind if text else "none")
    repolish(label)
    label.setVisible(bool(text))
    label.updateGeometry()


def clear_status(label):
    set_status(label, "", "none")


class ProfileView(QScrollArea):
    """
    Read-only patient profile shared by Check-In and Find Patient.

    A white card (rounded, subtle border) of two-column rows: a bold slate
    label on the left and the value on the right. Values word-wrap, so long
    fields (emergency contact, notes) grow downwards; the card scrolls when it
    is taller than the screen.

    fields: list of (airtable_field_name, display_label[, ...]); extra tuple
    items are accepted for compatibility and ignored.
    self.labels maps airtable_field_name -> value QLabel.
    """

    HERO_FIELDS = ("Name", "Personal ID", "Date of Birth", "Language")

    def __init__(self, fields, parent=None, hero=True):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)

        card = QFrame()
        card.setProperty("role", "profile-card")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Name card at the top: initials avatar, full name, ID / birth date.
        self.hero = None
        if hero:
            self.hero = QFrame()
            self.hero.setProperty("role", "profile-hero")
            hero_row = QHBoxLayout(self.hero)
            hero_row.setContentsMargins(px(20), px(16), px(20), px(16))
            hero_row.setSpacing(px(16))
            self.avatar = QLabel()
            self.avatar.setFixedSize(px(68), px(68))
            hero_row.addWidget(self.avatar, 0, Qt.AlignVCenter)
            hero_text = QVBoxLayout()
            hero_text.setSpacing(px(2))
            self.hero_name = make_label("", "profile-name", word_wrap=True)
            self.hero_meta = make_label("", "subtitle", word_wrap=True)
            hero_text.addWidget(self.hero_name)
            hero_text.addWidget(self.hero_meta)
            hero_row.addLayout(hero_text, 1)
            outer.addWidget(self.hero)

        rows_box = QWidget()
        card_layout = QVBoxLayout(rows_box)
        card_layout.setContentsMargins(px(20), px(4), px(20), px(6))
        card_layout.setSpacing(0)
        outer.addWidget(rows_box)

        self.labels = {}
        # With a name card, the name / ID / birth date / language appear there,
        # so they are not repeated as rows.
        if hero:
            fields = [field for field in fields if field[0] not in self.HERO_FIELDS]
        for index, field in enumerate(fields):
            field_name, display_name = field[0], field[1]

            row = QFrame()
            row.setProperty("role", "profile-row")
            if index == len(fields) - 1:
                row.setProperty("last", "true")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, px(12), 0, px(12))
            row_layout.setSpacing(px(16))

            label = make_label(display_name, "profile-label", word_wrap=True)
            label.setFixedWidth(px(210))
            label.setAlignment(Qt.AlignLeft | Qt.AlignTop)

            value = make_label("-", "profile-value", word_wrap=True)
            value.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

            row_layout.addWidget(label)
            row_layout.addWidget(value, 1)
            card_layout.addWidget(row)
            self.labels[field_name] = value

        holder = QWidget()
        holder_layout = QVBoxLayout(holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.addWidget(card)
        holder_layout.addStretch()
        self.setWidget(holder)

    def set_fields(self, fields_dict):
        """Fill every row from an Airtable fields dict (raw values are cleaned)."""
        fields_dict = fields_dict or {}
        for field_name, label in self.labels.items():
            label.setText(clean_display(fields_dict.get(field_name)) or "-")
        if self.hero is not None:
            name = clean_display(fields_dict.get("Name")) or "Patient"
            self.avatar.setPixmap(app_icons.avatar(name, px(68), font_family()))
            self.hero_name.setText(name)
            meta = [
                f"ID {clean_display(fields_dict.get('Personal ID')) or '-'}",
                f"Born {clean_display(fields_dict.get('Date of Birth')) or '-'}",
                f"Speaks {clean_display(fields_dict.get('Language')) or '-'}",
            ]
            self.hero_meta.setText("   ·   ".join(meta))

    def scroll_to_top(self):
        self.verticalScrollBar().setValue(0)


# ---------------------------------------------------------------------------
# Scanner focus (zero-click scanning)
# ---------------------------------------------------------------------------
def is_manual_input(widget):
    """True for an editable text/number field the user types into by hand."""
    if isinstance(widget, QLineEdit):
        return not widget.isReadOnly() and widget.property("role") != "scanner"
    return isinstance(widget, (QAbstractSpinBox, QTextEdit, QPlainTextEdit))


class ScannerFocusGuard(QObject):
    """
    Keeps keyboard focus on a scan page's scanner input, so a keyboard-wedge
    barcode/QR scanner works without anyone touching the screen.

    - When the page is shown, the scanner input is cleared (clear_on_show)
      and focused, and the window is activated.
    - A click anywhere on the page that is not a manual text field (empty
      space, a label, a list row, a combo box, a button) sends focus straight
      back to the scanner input.
    - A manual text field the user tapped keeps its focus.

    `page` should be the scan page itself (e.g. index 0 of a screen's internal
    stack): the guard only acts while that page is visible.
    """

    def __init__(self, page, scanner, clear_on_show=True):
        super().__init__(page)
        self.page = page
        self.scanner = scanner
        self.clear_on_show = clear_on_show
        page.installEventFilter(self)
        app = QApplication.instance()
        if app is not None:
            app.focusChanged.connect(self._on_focus_changed)

    def _active(self):
        return self.page.isVisible() and self.scanner.isEnabled()

    def focus_scanner(self, clear=False):
        """Focus the scanner input now (optionally clearing it first)."""
        if clear:
            self.scanner.clear()
        self.scanner.setFocus(Qt.OtherFocusReason)
        self.scanner.activateWindow()

    def _refocus(self):
        if not self._active():
            return
        if QApplication.mouseButtons() != Qt.NoButton:
            # Never move focus while a finger/mouse is still down: a button
            # that loses focus mid-press cancels its click. Try again after
            # the release.
            QTimer.singleShot(60, self._refocus)
            return
        current = QApplication.focusWidget()
        if current is self.scanner:
            return
        if current is not None:
            # A dialog or popup (message box, combo list, calendar) has focus.
            if current.window() is not self.page.window():
                return
            # The user is typing in another field on this page.
            if is_manual_input(current) and self.page.isAncestorOf(current):
                return
        self.scanner.setFocus(Qt.OtherFocusReason)

    def eventFilter(self, obj, event):
        if obj is self.page:
            kind = event.type()
            if kind == QEvent.Show:
                if self.clear_on_show:
                    self.scanner.clear()
                QTimer.singleShot(0, lambda: self._active() and self.focus_scanner())
            elif kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.WindowActivate):
                QTimer.singleShot(0, self._refocus)
        return False

    def _on_focus_changed(self, old, new):
        if new is None or new is self.scanner or not self._active():
            return
        if self.page.isAncestorOf(new) and not is_manual_input(new):
            QTimer.singleShot(0, self._refocus)


# ---------------------------------------------------------------------------
# People list (avatar + name + details), painted for speed
# ---------------------------------------------------------------------------
class PersonDelegate(QStyledItemDelegate):
    """
    Paints a list row as: [avatar]  Name (bold)          >
                                    detail line (muted)
    Item data: Qt.DisplayRole = name, PersonDelegate.META_ROLE = detail text.
    """

    META_ROLE = Qt.UserRole + 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self._avatars = {}

    def _avatar(self, name, size):
        key = (name, size)
        if key not in self._avatars:
            self._avatars[key] = app_icons.avatar(name, size, font_family())
        return self._avatars[key]

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), px(76))

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(painter.Antialiasing, True)
        rect = option.rect.adjusted(px(2), px(2), -px(2), -px(2))

        if option.state & QStyle.State_Selected:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(C_PRIMARY_SOFT))
            painter.drawRoundedRect(QRectF(rect), px(10), px(10))
        elif option.state & QStyle.State_MouseOver:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(C_PAGE))
            painter.drawRoundedRect(QRectF(rect), px(10), px(10))

        name = index.data(Qt.DisplayRole) or ""
        meta = index.data(self.META_ROLE) or ""
        size = px(48)
        x = rect.left() + px(12)
        painter.drawPixmap(x, rect.top() + (rect.height() - size) // 2, self._avatar(name, size))

        text_left = x + size + px(14)
        text_width = rect.right() - px(40) - text_left
        name_font = QFont(font_family())
        name_font.setPixelSize(px(SIZE_BODY))
        name_font.setBold(True)
        meta_font = QFont(font_family())
        meta_font.setPixelSize(px(SIZE_HINT))

        mid = rect.top() + rect.height() // 2
        painter.setFont(name_font)
        painter.setPen(QColor(C_TEXT))
        painter.drawText(QRect(text_left, mid - px(28), text_width, px(28)),
                         Qt.AlignLeft | Qt.AlignBottom,
                         painter.fontMetrics().elidedText(name, Qt.ElideRight, text_width))
        painter.setFont(meta_font)
        painter.setPen(QColor(C_MUTED))
        painter.drawText(QRect(text_left, mid + px(2), text_width, px(26)),
                         Qt.AlignLeft | Qt.AlignTop,
                         painter.fontMetrics().elidedText(meta, Qt.ElideRight, text_width))

        chevron = app_icons.pixmap("chevron-right", "#94A3B8", px(18))
        painter.drawPixmap(rect.right() - px(30), mid - px(9), chevron)

        if index.row() < index.model().rowCount() - 1:
            painter.setPen(QColor(C_SECONDARY))
            painter.drawLine(text_left, option.rect.bottom(), rect.right() - px(8), option.rect.bottom())
        painter.restore()


def make_person_list(list_widget):
    """Turn a QListWidget into an avatar people list (see PersonDelegate)."""
    list_widget.setProperty("role", "person-list")
    list_widget.setItemDelegate(PersonDelegate(list_widget))
    list_widget.setMouseTracking(True)
    list_widget.setUniformItemSizes(True)
    repolish(list_widget)
    return list_widget


# ---------------------------------------------------------------------------
# App bar and dashboard stat cards
# ---------------------------------------------------------------------------
class AppBar(QFrame):
    """
    Slim bar across the top of the main window:
    [badge] Smart Clinic  ·  <section>          [user]  [● Online]  Mon 21 Dec  15:42
    Purely visual: the owner calls set_section / set_user / set_online.
    """

    def __init__(self, title="Smart Clinic", parent=None):
        super().__init__(parent)
        self.setProperty("role", "appbar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        row = QHBoxLayout(self)
        row.setContentsMargins(px(20), px(8), px(20), px(8))
        row.setSpacing(px(12))

        row.addWidget(make_label(title, "appbar-title"), 0, Qt.AlignVCenter)
        self.section = make_label("", "appbar-section")
        row.addWidget(self.section, 0, Qt.AlignVCenter)
        row.addStretch(1)

        self.user_chip = make_label("", "chip")
        self.user_chip.hide()
        row.addWidget(self.user_chip, 0, Qt.AlignVCenter)

        self.status = make_label("", "pill")
        row.addWidget(self.status, 0, Qt.AlignVCenter)
        self.set_online(None)

        self.clock = make_label("", "appbar-clock")
        row.addWidget(self.clock, 0, Qt.AlignVCenter)

        self._row = row
        self.action_button = None
        self._tick()
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick)
        self._clock_timer.start(10000)

    def _compact(self):
        """Narrow window (e.g. 800 px Pi screen): drop the section and the date."""
        return self.width() < px(1150)

    def _tick(self):
        from datetime import datetime
        now = datetime.now()
        self.clock.setText(now.strftime("%H:%M" if self._compact() else "%a %d %b   %H:%M"))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.section.setVisible(not self._compact() and bool(self.section.text()))
        self._tick()

    def add_action(self, button):
        """Put a (small) button at the right end of the bar, e.g. Log Out."""
        self.action_button = button
        self._row.addWidget(button, 0, Qt.AlignVCenter)
        return button

    def set_section(self, text):
        self.section.setText(f"·   {text}" if text else "")
        self.section.setVisible(not self._compact() and bool(text))

    def set_user(self, text):
        self.user_chip.setText(text or "")
        self.user_chip.setVisible(bool(text))

    def set_online(self, online):
        """
        True / False, None while the first check is still running, or a state
        string: "online", "offline", "limited" (Airtable request limit reached)
        or "error" (Airtable refused the request).
        """
        if online is True:
            online = "online"
        elif online is False:
            online = "offline"

        tooltip = ""
        if online is None:
            text, kind = "●  Checking...", "checking"
        elif online == "online":
            text, kind = "●  Online", "online"
        elif online == "limited":
            text, kind = "●  Airtable limit", "warning"
            tooltip = ("Airtable has refused requests (request limit reached). "
                       "Using local data; changes are queued and sync later.")
        elif online == "error":
            text, kind = "●  Cloud error", "warning"
            tooltip = "Airtable refused the request. Using local data; changes are queued."
        else:
            text, kind = "●  Offline", "offline"
        self.status.setText(text)
        self.status.setToolTip(tooltip)
        self.status.setProperty("kind", kind)
        repolish(self.status)


class StatCard(QPushButton):
    """
    Dashboard number that is also a shortcut: big number + caption + chevron.
    Tapping it opens the matching filtered list (connect .clicked).
    """

    def __init__(self, caption, icon_name=None, kind="primary", parent=None):
        super().__init__(parent)
        self.setProperty("variant", "stat")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setAutoDefault(False)
        self.setAccessibleName(caption)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(px(16), px(12), px(12), px(12))
        row.setSpacing(px(12))
        children = []
        if icon_name:
            colours = {
                "primary": (C_PRIMARY, C_PRIMARY_SOFT), "success": (C_SUCCESS, "#D1FAE5"),
                "warning": (C_WARNING, "#FEF3C7"), "danger": (C_DANGER, "#FEE2E2"),
            }
            fg, bg = colours.get(kind, colours["primary"])
            badge = make_badge(icon_name, 44, fg, bg)
            row.addWidget(badge, 0, Qt.AlignVCenter)
            children.append(badge)
        text_box = QVBoxLayout()
        text_box.setSpacing(0)
        self.value = make_label("–", "stat-value")
        self.value.setProperty("kind", kind)
        text_box.addWidget(self.value)
        self.caption = make_label(caption, "stat-caption")
        text_box.addWidget(self.caption)
        row.addLayout(text_box, 1)
        chevron = QLabel()
        chevron.setPixmap(app_icons.pixmap("chevron-right", "#94A3B8", px(18)))
        row.addWidget(chevron, 0, Qt.AlignVCenter)
        for child in children + [self.value, self.caption, chevron]:
            child.setAttribute(Qt.WA_TransparentForMouseEvents)
            child.setStyleSheet("background: transparent;")
        self.setMinimumHeight(row.sizeHint().height())

    def text(self):
        return self.caption.text()

    def sizeHint(self):
        return self.layout().sizeHint()

    def minimumSizeHint(self):
        return self.layout().minimumSize()

    def set_value(self, value):
        self.value.setText(str(value))
