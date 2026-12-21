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
    QPushButton, QFrame, QScrollArea, QSizePolicy, QStackedWidget
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCursor, QFont, QFontDatabase


# ---------------------------------------------------------------------------
# Typography
# ---------------------------------------------------------------------------
# First installed family wins. DejaVu Sans ships with Raspberry Pi OS and
# covers Latin, Hebrew and Arabic; Segoe UI / Arial are used on Windows.
FONT_CANDIDATES = ["Noto Sans", "DejaVu Sans", "Segoe UI", "Arial"]

# Base sizes in px at 1366x768 (scaled by scale()).
SIZE_DISPLAY = 34   # main menu headline
SIZE_TITLE = 26     # screen titles
SIZE_SECTION = 21   # card / section headings, patient name
SIZE_BODY = 17      # body text, inputs, table cells, dialog text
SIZE_BUTTON = 17    # buttons
SIZE_TILE = 21      # large menu buttons
SIZE_HINT = 15      # subtitles, helper and status text
SIZE_LABEL = 14     # form field labels, table headers

# ---------------------------------------------------------------------------
# Colours (text colours meet WCAG AA on their backgrounds)
# ---------------------------------------------------------------------------
C_PAGE = "#F1F5F9"
C_SURFACE = "#FFFFFF"
C_SUNKEN = "#F8FAFC"
C_BORDER = "#CBD5E1"
C_DIVIDER = "#E2E8F0"
C_TEXT = "#0F172A"
C_MUTED = "#475569"
C_PRIMARY = "#4338CA"
C_PRIMARY_HOVER = "#3730A3"
C_PRIMARY_PRESSED = "#312E81"
C_PRIMARY_SOFT = "#EEF2FF"
C_SUCCESS = "#047857"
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
H_BUTTON = 48
H_TILE = 76
H_INPUT = 46
H_KEY = 52
H_ROW = 44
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

    By default a stack is as wide as its widest page (e.g. a screen with a
    touch keyboard), so a simple screen such as the kiosk welcome page was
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


def scroll_guard(widget):
    """
    Wrap a whole window's content so that, if the window is ever smaller than
    the layout needs, it scrolls instead of being cut off at the screen edge.
    No scroll bars appear while everything fits.
    """
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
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
    return f"""
    QWidget {{
        font-family: "{font_family()}";
        font-size: {p(SIZE_BODY)}px;
        color: {C_TEXT};
    }}
    QDialog, QMessageBox {{ background-color: {C_SURFACE}; }}

    QWidget[role="page"] {{ background-color: {C_PAGE}; }}

    QFrame[role="card"] {{
        background-color: {C_SURFACE};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 4)}px;
    }}
    QFrame[role="panel"] {{
        background-color: {C_SUNKEN};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS + 4)}px;
    }}
    QFrame[role="card"] QLabel, QFrame[role="panel"] QLabel {{ border: none; background: transparent; }}

    /* ---------- Text ---------- */
    QLabel[role="display"] {{ font-size: {p(SIZE_DISPLAY)}px; font-weight: bold; }}
    QLabel[role="title"]   {{ font-size: {p(SIZE_TITLE)}px; font-weight: bold; }}
    QLabel[role="section"] {{ font-size: {p(SIZE_SECTION)}px; font-weight: bold; color: {C_PRIMARY}; }}
    QLabel[role="subtitle"] {{ font-size: {p(SIZE_HINT)}px; color: {C_MUTED}; }}
    QLabel[role="emphasis"] {{ font-size: {p(SIZE_BODY)}px; font-weight: bold; color: {C_PRIMARY}; }}
    QLabel[role="field-label"] {{
        font-size: {p(SIZE_LABEL)}px; font-weight: bold; color: {C_MUTED};
    }}
    QLabel[role="field-value"] {{ font-size: {p(SIZE_BODY)}px; color: {C_TEXT}; }}
    QLabel[role="row-text"] {{ font-size: {p(SIZE_BODY)}px; font-weight: bold; color: {C_TEXT}; }}

    QLabel[role="status"] {{
        font-size: {p(SIZE_HINT)}px; font-weight: bold;
        border-radius: {p(RADIUS - 2)}px; padding: {p(10)}px {p(14)}px;
        min-height: {p(24)}px;
    }}
    QLabel[role="status"][kind="error"]   {{ color: {C_DANGER}; background-color: {C_DANGER_SOFT}; }}
    QLabel[role="status"][kind="success"] {{ color: {C_SUCCESS}; background-color: {C_SUCCESS_SOFT}; }}
    QLabel[role="status"][kind="info"]    {{ color: {C_PRIMARY}; background-color: {C_PRIMARY_SOFT}; }}
    QLabel[role="status"][kind="muted"]   {{ color: {C_MUTED}; background-color: {C_DIVIDER}; }}

    /* ---------- Buttons (default = primary; also used by dialogs) ---------- */
    QPushButton {{
        background-color: {C_PRIMARY};
        color: #FFFFFF;
        border: none;
        border-radius: {p(RADIUS)}px;
        font-size: {p(SIZE_BUTTON)}px;
        font-weight: bold;
        padding: 0px {p(20)}px;
        min-height: {p(H_BUTTON)}px;
    }}
    QPushButton:hover   {{ background-color: {C_PRIMARY_HOVER}; }}
    QPushButton:pressed {{ background-color: {C_PRIMARY_PRESSED}; }}
    QPushButton:disabled {{ background-color: {C_DISABLED_BG}; color: {C_DISABLED_TEXT}; }}

    QPushButton[variant="success"] {{ background-color: {C_SUCCESS}; }}
    QPushButton[variant="success"]:hover {{ background-color: {C_SUCCESS_HOVER}; }}
    QPushButton[variant="danger"] {{ background-color: {C_DANGER}; }}
    QPushButton[variant="danger"]:hover {{ background-color: {C_DANGER_HOVER}; }}

    QPushButton[variant="secondary"], QPushButton[variant="tab"] {{
        background-color: {C_SURFACE};
        color: {C_TEXT};
        border: 2px solid {C_BORDER};
    }}
    QPushButton[variant="secondary"]:hover, QPushButton[variant="tab"]:hover {{
        background-color: {C_PAGE}; border-color: {C_MUTED};
    }}
    QPushButton[variant="secondary"]:pressed {{ background-color: {C_DIVIDER}; }}
    QPushButton[variant="tab"]:checked {{
        background-color: {C_PRIMARY}; color: #FFFFFF; border-color: {C_PRIMARY};
    }}

    QPushButton[variant="ghost"] {{
        background-color: transparent;
        color: {C_MUTED};
        border: 2px dashed {C_BORDER};
    }}
    QPushButton[variant="ghost"]:hover {{ color: {C_TEXT}; border-style: solid; background-color: {C_SURFACE}; }}

    QPushButton[btn_size="large"] {{
        min-height: {p(H_TILE)}px;
        font-size: {p(SIZE_TILE)}px;
        border-radius: {p(RADIUS + 6)}px;
    }}
    QPushButton[btn_size="small"] {{
        min-height: {p(38)}px;
        padding: 0px {p(12)}px;
        font-size: {p(SIZE_HINT)}px;
    }}

    /* On-screen keyboard keys */
    QPushButton[variant="key"] {{
        background-color: {C_SURFACE};
        color: {C_TEXT};
        border: 1px solid {C_BORDER};
        border-radius: {p(RADIUS - 2)}px;
        min-height: {p(H_KEY)}px;
        padding: 0px {p(4)}px;
        font-size: {p(SIZE_BODY + 2)}px;
    }}
    QPushButton[variant="key"]:hover {{ background-color: {C_PRIMARY_SOFT}; }}
    QPushButton[variant="key"]:pressed {{ background-color: {C_DIVIDER}; }}
    QPushButton[variant="key-action"] {{
        background-color: {C_DIVIDER};
        color: {C_TEXT};
        border: none;
        border-radius: {p(RADIUS - 2)}px;
        min-height: {p(H_KEY)}px;
        padding: 0px {p(6)}px;
        font-size: {p(SIZE_HINT)}px;
    }}
    QPushButton[variant="key-action"]:hover {{ background-color: {C_BORDER}; }}

    /* ---------- Inputs ---------- */
    QLineEdit, QComboBox, QDateEdit, QSpinBox {{
        background-color: {C_SURFACE};
        border: 2px solid {C_BORDER};
        border-radius: {p(RADIUS)}px;
        padding: 0px {p(12)}px;
        min-height: {p(H_INPUT - 4)}px;
        font-size: {p(SIZE_BODY)}px;
        color: {C_TEXT};
        selection-background-color: {C_PRIMARY};
    }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus,
    QLineEdit[active="true"], QDateEdit[active="true"], QSpinBox[active="true"] {{
        border-color: {C_PRIMARY};
        background-color: {C_PRIMARY_SOFT};
    }}
    QLineEdit:read-only {{ background-color: {C_PAGE}; color: {C_MUTED}; border-color: {C_DIVIDER}; }}
    QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QSpinBox:disabled {{
        background-color: {C_PAGE};
        color: {C_DISABLED_TEXT};
    }}
    QLineEdit[role="scanner"] {{
        background: transparent; border: none; color: transparent;
        min-height: 0px; padding: 0px;
    }}
    QComboBox::drop-down, QDateEdit::drop-down {{
        width: {p(34)}px; border: none;
    }}
    QComboBox QAbstractItemView {{
        background-color: {C_SURFACE};
        border: 1px solid {C_BORDER};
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
    QCheckBox::indicator {{ width: {p(26)}px; height: {p(26)}px; }}

    /* ---------- Lists ---------- */
    QListWidget {{
        background-color: {C_SURFACE};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS)}px;
        font-size: {p(SIZE_BODY)}px;
        outline: none;
    }}
    QListWidget::item {{
        padding: {p(12)}px {p(12)}px;
        border-bottom: 1px solid {C_DIVIDER};
        color: {C_TEXT};
    }}
    QListWidget::item:hover    {{ background-color: {C_PAGE}; }}
    QListWidget::item:selected {{ background-color: {C_PRIMARY_SOFT}; color: {C_TEXT}; }}
    /* Lists whose rows are widgets (e.g. text + action button): the row
       widget handles its own padding. */
    QListWidget[role="widget-list"]::item {{ padding: 0px; }}

    /* ---------- Tables ---------- */
    QTableWidget, QTableView {{
        background-color: {C_SURFACE};
        alternate-background-color: {C_SUNKEN};
        border: 1px solid {C_DIVIDER};
        border-radius: {p(RADIUS)}px;
        gridline-color: {C_DIVIDER};
        font-size: {p(SIZE_BODY)}px;
        selection-background-color: {C_PRIMARY_SOFT};
        selection-color: {C_TEXT};
        outline: none;
    }}
    QTableWidget::item, QTableView::item {{ padding: {p(4)}px {p(10)}px; border: none; }}
    QHeaderView::section {{
        background-color: {C_PAGE};
        color: {C_MUTED};
        font-size: {p(SIZE_LABEL)}px;
        font-weight: bold;
        border: none;
        border-bottom: 2px solid {C_DIVIDER};
        padding: {p(10)}px {p(10)}px;
    }}
    QTableCornerButton::section {{ background-color: {C_PAGE}; border: none; }}

    /* ---------- Scrolling (wide bars for touch) ---------- */
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{
        background: {C_PAGE}; width: {p(16)}px; margin: {p(4)}px 2px; border-radius: {p(6)}px;
    }}
    QScrollBar::handle:vertical {{
        background: {C_BORDER}; min-height: {p(48)}px; border-radius: {p(6)}px;
    }}
    QScrollBar:horizontal {{
        background: {C_PAGE}; height: {p(16)}px; margin: 2px {p(4)}px; border-radius: {p(6)}px;
    }}
    QScrollBar::handle:horizontal {{
        background: {C_BORDER}; min-width: {p(48)}px; border-radius: {p(6)}px;
    }}
    QScrollBar::handle:pressed {{ background: {C_MUTED}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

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
    repolish(widget)
    return widget


def set_active(widget, active):
    """Highlight (or un-highlight) the input the touch keyboard types into."""
    widget.setProperty("active", "true" if active else "false")
    repolish(widget)


def style_key(button, action=False):
    """On-screen keyboard key (action=True for Clear / Backspace / Hide)."""
    return style(button, variant="key-action" if action else "key")


# Visible text for on-screen keyboard keys. The key *values* passed to each
# screen's handle_key_press() are unchanged; only the label differs.
KEY_LABELS = {
    "🔑 admin": "admin",
    "🔽 Hide": "Hide",
    "🔽": "Hide",
    "⌫": "Del",
    " ": "Space",
}
ACTION_KEYS = {"Clear", "⌫", "🔽", "🔽 Hide", "🔑 admin", "Space", " "}


def key_label(key):
    return KEY_LABELS.get(key, key)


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
    table.verticalHeader().setDefaultSectionSize(px(H_ROW))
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

    fields: list of (airtable_field_name, display_label, full_width).
    Short fields are laid out in two columns; long ones span the full width.
    self.labels maps airtable_field_name -> value QLabel.
    """

    def __init__(self, fields, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)

        card, card_layout = make_card(margins=(28, 22, 28, 22))
        grid = QGridLayout()
        grid.setHorizontalSpacing(px(32))
        grid.setVerticalSpacing(px(16))
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        self.labels = {}
        row, column = 0, 0
        for field_name, display_name, full_width in fields:
            if full_width and column == 1:
                row, column = row + 1, 0

            cell = QVBoxLayout()
            cell.setSpacing(2)
            cell.addWidget(make_label(display_name.upper(), "field-label"))

            value = make_label("-", "field-value", word_wrap=True)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
            cell.addWidget(value)
            self.labels[field_name] = value

            if full_width:
                grid.addLayout(cell, row, 0, 1, 2)
                row, column = row + 1, 0
            else:
                grid.addLayout(cell, row, column)
                row, column = (row, 1) if column == 0 else (row + 1, 0)

        card_layout.addLayout(grid)
        card_layout.addStretch()
        self.setWidget(card)

    def scroll_to_top(self):
        self.verticalScrollBar().setValue(0)
