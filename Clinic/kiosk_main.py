import sys
from PyQt5.QtWidgets import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QStackedWidget,
    QScrollArea,
    QFrame,
    QSizePolicy,
)
from PyQt5.QtCore import Qt, QTimer

import kiosk_theme as theme
from checkingui import CheckinScreen
from patient_lookup_screen import PatientLookupScreen


class MainMenuScreen(QWidget):
    """Patient kiosk welcome screen."""

    def __init__(self, stack, on_back_to_main=None):
        super().__init__()
        self.stack = stack
        self.on_back_to_main = on_back_to_main
        self.init_ui()

    def init_ui(self):
        title = theme.make_label("Welcome to the Clinic", "display")
        title.setAlignment(Qt.AlignCenter)
        title.setWordWrap(True)

        subtitle = theme.make_label("What would you like to do?", "subtitle", word_wrap=True)
        subtitle.setAlignment(Qt.AlignCenter)

        btn_start = theme.make_button("Start Check-In", size="large")
        btn_start.clicked.connect(self.go_to_checkin)

        btn_find_patient = theme.make_button("Find Patient / Print Card", size="large")
        btn_find_patient.clicked.connect(self.go_to_find_patient)

        # Each action is a self-contained tile: the button with its description
        # laid out *below* it (never overlapping, whatever the width).
        self.action_tiles = [
            self.action_tile(btn_start, "Scan a patient card or type an ID to check in."),
            self.action_tile(btn_find_patient, "Search for a patient and print or reprint their card."),
        ]
        self.actions_grid = QGridLayout()
        self.actions_grid.setHorizontalSpacing(theme.px(28))
        self.actions_grid.setVerticalSpacing(theme.px(20))
        self._columns = None

        btn_exit_kiosk = theme.make_button("Exit Kiosk", variant="ghost", min_width=260)
        btn_exit_kiosk.clicked.connect(self.exit_kiosk_context)

        # Content column: fills the width up to a comfortable maximum and is
        # centred by equal stretches on both sides (not by an alignment flag,
        # which would size it from its one-line hint and let wrapped text
        # overflow).
        self.content = QWidget()
        self.content.setMaximumWidth(theme.px(1040))
        self.content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(theme.px(10))
        content_layout.addWidget(title)
        content_layout.addWidget(subtitle)
        content_layout.addSpacing(theme.px(28))
        content_layout.addLayout(self.actions_grid)
        content_layout.addSpacing(theme.px(32))
        content_layout.addWidget(btn_exit_kiosk, 0, Qt.AlignHCenter)

        centre_row = QHBoxLayout()
        centre_row.setContentsMargins(0, 0, 0, 0)
        centre_row.addStretch(1)
        centre_row.addWidget(self.content, 100)
        centre_row.addStretch(1)

        page, page_layout = theme.make_page()
        page_layout.setContentsMargins(theme.px(32), theme.px(24), theme.px(32), theme.px(24))
        page_layout.addStretch(1)
        page_layout.addLayout(centre_row)
        page_layout.addStretch(1)

        # Scrolls instead of clipping when the window is too short.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setProperty("role", "page")
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(page)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)

        self._reflow_actions(2)

    @staticmethod
    def action_tile(button, caption_text):
        tile = QWidget()
        tile.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        column = QVBoxLayout(tile)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(theme.px(10))
        button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        column.addWidget(button)
        caption = theme.make_label(caption_text, "subtitle", word_wrap=True)
        caption.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        caption.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        column.addWidget(caption)
        column.addStretch(1)
        tile.caption = caption
        tile.button = button
        return tile

    def _reflow_actions(self, columns):
        """Side by side when there is room, stacked on narrow windows."""
        if columns == self._columns:
            return
        self._columns = columns
        for tile in self.action_tiles:
            self.actions_grid.removeWidget(tile)
        for index, tile in enumerate(self.action_tiles):
            if columns == 2:
                self.actions_grid.addWidget(tile, 0, index)
            else:
                self.actions_grid.addWidget(tile, index, 0)
        for column in range(2):
            self.actions_grid.setColumnStretch(column, 1 if column < columns else 0)

    def _fit_captions(self):
        # Reserve the wrapped height of each description so it always sits
        # fully below its button.
        for tile in self.action_tiles:
            width = tile.caption.width()
            if width > 0:
                tile.caption.setMinimumHeight(max(0, tile.caption.heightForWidth(width)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        tile_min = max(max(t.button.sizeHint().width() for t in self.action_tiles), theme.px(300))
        available = min(self.content.maximumWidth(), self.width() - theme.px(64))
        self._reflow_actions(2 if available >= 2 * tile_min + theme.px(28) else 1)
        # Measure captions after the layout has applied the new widths.
        QTimer.singleShot(0, self._fit_captions)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._fit_captions)

    def go_to_checkin(self):
        checkin_widget = self.stack.widget(1)
        if hasattr(checkin_widget, "prepare_for_scan"):
            checkin_widget.prepare_for_scan()
        self.stack.setCurrentIndex(1)

    def go_to_find_patient(self):
        lookup_widget = self.stack.widget(2)
        if hasattr(lookup_widget, "prepare_for_lookup"):
            lookup_widget.prepare_for_lookup()
        self.stack.setCurrentIndex(2)

    def exit_kiosk_context(self):
        if self.on_back_to_main:
            self.on_back_to_main()


class KioskRouter(QWidget):
    """Router that holds all patient kiosk screens."""

    def __init__(self, on_back_to_main=None):
        super().__init__()
        self.setWindowTitle("Smart Clinic - Patient Kiosk")
        self.setObjectName("KioskRouter")
        self.setAttribute(Qt.WA_StyledBackground, True)

        # Uses the app-wide theme; styles this window directly only when the
        # application has not applied it (e.g. embedded in another app).
        theme.apply_theme(self)

        self.stack = QStackedWidget(self)

        self.main_menu = MainMenuScreen(self.stack, on_back_to_main=on_back_to_main)
        self.checkin = CheckinScreen(self.stack)
        self.find_patient = PatientLookupScreen(self.stack)

        self.stack.addWidget(self.main_menu)
        self.stack.addWidget(self.checkin)
        self.stack.addWidget(self.find_patient)

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        # Scrolls rather than clipping if the window is smaller than a screen needs.
        main_layout.addWidget(theme.scroll_guard(self.stack))
        # Each screen is sized by itself, not by the largest screen.
        theme.size_stacks_to_current_page(self)
        self.setLayout(main_layout)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    theme.apply_app_theme(app)
    ex = KioskRouter()
    theme.show_main_window(ex)
    sys.exit(app.exec_())
