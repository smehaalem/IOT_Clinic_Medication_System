# -*- coding: utf-8 -*-
"""
Find Patient / Print Card screen (read-only).

- Scan a patient card (raw Personal ID) to open that patient's profile.
- Or type part of a name to get a results list and choose a patient.
- The profile is read-only and offers Print / Reprint Card.

Patients cannot be created, edited or deleted from this screen.
"""

import sys
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QStackedWidget, QListWidget, QListWidgetItem
)
from PyQt5.QtCore import Qt, QTimer, QEvent

import kiosk_theme as theme
from patient_repository import PatientRepository, PatientLookupError, clean_value

try:
    from printer_engine import create_label, print_label
except Exception:
    create_label = None
    print_label = None


# (Airtable field name, display label, full width) shown on the read-only profile.
PROFILE_FIELDS = [
    ("Personal ID", "Personal ID", False),
    ("Name", "Full Name", False),
    ("Language", "Language", False),
    ("Date of Birth", "Date of Birth", False),
    ("Phone", "Phone", False),
    ("Gender", "Gender", False),
    ("ID Type", "ID Type", False),
    ("City \\ Unhoused", "City / Unhoused", False),
    ("Referred by", "Referred by", False),
    ("Manual ID", "Manual ID", False),
    ("Emergy contact", "Emergency Contact", True),
    ("Notes", "Notes", True),
]


class PatientLookupScreen(QWidget):
    """Read-only patient search, profile view and card printing."""

    def __init__(self, stack):
        super().__init__()

        self.stack = stack
        self.repository = PatientRepository()
        self.current_fields = {}
        self.opened_from_results = False

        self.internal_stack = QStackedWidget(self)
        self.init_search_page()   # index 0
        self.init_profile_page()  # index 1

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.internal_stack)

        self.internal_stack.setCurrentIndex(0)

    # -----------------------------------------------------------------
    # Search page
    # -----------------------------------------------------------------
    def init_search_page(self):
        page, layout = theme.make_page()

        back_btn = theme.make_button("Back", variant="secondary")
        back_btn.clicked.connect(self.go_back)

        header, _, _ = theme.make_header(
            "Find Patient / Print Card",
            "Scan a patient card, or search by name.",
            left=back_btn,
        )
        layout.addLayout(header)

        # Hidden field that receives scanner input. The scanner behaves like
        # a keyboard and sends Enter after the raw Personal ID.
        self.scan_input = QLineEdit()
        self.scan_input.setProperty("role", "scanner")
        self.scan_input.setFixedSize(1, 1)
        self.scan_input.returnPressed.connect(self.handle_scan)

        scan_row = QHBoxLayout()
        scan_row.setSpacing(theme.px(12))

        self.scan_state_label = theme.make_status_label()

        scan_btn = theme.make_button("Scan Card", variant="secondary", min_width=150)
        scan_btn.clicked.connect(self.focus_scanner)

        scan_row.addWidget(self.scan_input)
        scan_row.addWidget(self.scan_state_label, stretch=1)
        scan_row.addWidget(scan_btn)
        layout.addLayout(scan_row)

        search_row = QHBoxLayout()
        search_row.setSpacing(theme.px(12))

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type part of the patient's name")
        self.search_input.returnPressed.connect(self.handle_name_search)

        search_btn = theme.make_button("Search", min_width=150)
        search_btn.clicked.connect(self.handle_name_search)

        search_row.addWidget(self.search_input, stretch=1)
        search_row.addWidget(search_btn)
        layout.addLayout(search_row)

        self.search_status = theme.make_status_label()
        layout.addWidget(self.search_status)

        self.results_list = QListWidget()
        self.results_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.results_list.itemActivated.connect(self.open_selected_result)
        self.results_list.itemClicked.connect(self.open_selected_result)
        layout.addWidget(self.results_list, stretch=1)

        self.search_input.installEventFilter(self)
        self.scan_input.installEventFilter(self)

        self.internal_stack.addWidget(page)

    # -----------------------------------------------------------------
    # Profile page
    # -----------------------------------------------------------------
    def init_profile_page(self):
        page, root = theme.make_page()

        self.profile_back_btn = theme.make_button("Back", variant="secondary", min_width=190)
        self.profile_back_btn.clicked.connect(self.back_to_search)

        self.print_btn = theme.make_button("Print / Reprint Card")
        self.print_btn.clicked.connect(self.print_current_card)

        header, self.profile_title, _ = theme.make_header(
            "Patient", left=self.profile_back_btn, right=(self.print_btn,)
        )
        root.addLayout(header)

        self.profile_status = theme.make_status_label()
        root.addWidget(self.profile_status)

        self.profile_view = theme.ProfileView(PROFILE_FIELDS)
        self.profile_labels = self.profile_view.labels
        root.addWidget(self.profile_view, stretch=1)

        self.internal_stack.addWidget(page)

    # -----------------------------------------------------------------
    # Scanner focus handling
    # -----------------------------------------------------------------
    def eventFilter(self, obj, event):
        if obj in (self.search_input, self.scan_input) and event.type() in (
            QEvent.FocusIn, QEvent.FocusOut
        ):
            QTimer.singleShot(0, self.update_scan_state)
        return super().eventFilter(obj, event)

    def update_scan_state(self):
        if self.scan_input.hasFocus():
            theme.set_status(self.scan_state_label, "Ready to scan a patient card.", "info")
        else:
            theme.set_status(
                self.scan_state_label, "Typing mode - press 'Scan Card' to scan.", "muted"
            )

    def focus_scanner(self):
        self.scan_input.clear()
        self.scan_input.setFocus(Qt.OtherFocusReason)
        self.update_scan_state()

    def showEvent(self, event):
        super().showEvent(event)
        if self.internal_stack.currentIndex() == 0:
            QTimer.singleShot(50, self.focus_scanner)

    # -----------------------------------------------------------------
    # Actions
    # -----------------------------------------------------------------
    def handle_scan(self):
        scanned = self.scan_input.text().strip()
        self.scan_input.clear()

        if not scanned:
            return

        self.results_list.clear()

        try:
            record = self.repository.find_by_personal_id(scanned)
        except PatientLookupError as error:
            self.set_status(self.search_status, str(error), False)
            self.focus_scanner()
            return

        theme.clear_status(self.search_status)
        self.show_profile(record, from_results=False)

    def handle_name_search(self):
        self.results_list.clear()

        try:
            records, truncated = self.repository.search_by_name(self.search_input.text())
        except PatientLookupError as error:
            self.set_status(self.search_status, str(error), False)
            return

        if not records:
            self.set_status(self.search_status, "No matching patient was found.", False)
            return

        for record in records:
            fields = record.get("fields", {}) or {}
            name = clean_value(fields.get("Name")) or "(no name)"
            personal_id = clean_value(fields.get("Personal ID")) or "-"
            dob = clean_value(fields.get("Date of Birth")) or "-"

            item = QListWidgetItem(f"{name}     ·     ID {personal_id}     ·     Born {dob}")
            item.setData(Qt.UserRole, record)
            self.results_list.addItem(item)

        message = f"{len(records)} patient(s) found. Tap a patient to open the profile."
        if truncated:
            message = (
                f"Showing the first {len(records)} matches. "
                "Type more of the name to narrow the results."
            )
        self.set_status(self.search_status, message, True)

    def open_selected_result(self, item):
        record = item.data(Qt.UserRole) if item else None
        if record:
            self.show_profile(record, from_results=True)

    def show_profile(self, record, from_results):
        self.current_fields = dict(record.get("fields", {}) or {})
        self.opened_from_results = from_results

        for field_name, label in self.profile_labels.items():
            label.setText(clean_value(self.current_fields.get(field_name)) or "-")

        name = clean_value(self.current_fields.get("Name")) or "Patient"
        self.profile_title.setText(name)
        self.profile_back_btn.setText("Back to Results" if from_results else "Back to Scan")

        has_id = bool(clean_value(self.current_fields.get("Personal ID")))
        self.print_btn.setEnabled(has_id)
        if has_id:
            theme.clear_status(self.profile_status)
        else:
            self.set_status(
                self.profile_status,
                "This patient has no Personal ID in Airtable, so a card cannot be printed.",
                False
            )

        self.profile_view.scroll_to_top()
        self.internal_stack.setCurrentIndex(1)

    def print_current_card(self):
        personal_id = clean_value(self.current_fields.get("Personal ID"))
        if not personal_id:
            self.set_status(self.profile_status, "No Personal ID is available for printing.", False)
            return

        if create_label is None or print_label is None:
            self.set_status(self.profile_status, "Printer module is not available.", False)
            return

        first, last = self.split_name(self.current_fields.get("Name"))
        data = {"first": first, "last": last, "id": personal_id}

        try:
            path = str(Path(__file__).resolve().parent / "last_patient_label.png")
            print_label(create_label(data, path))
            self.set_status(self.profile_status, "Card sent to printer.", True)
        except Exception as error:
            print(f"PatientLookupScreen: print failed: {error}")
            self.set_status(self.profile_status, "Card printing failed.", False)

    # -----------------------------------------------------------------
    # Navigation
    # -----------------------------------------------------------------
    def prepare_for_lookup(self):
        """Reset the screen each time it is opened from the menu."""
        self.current_fields = {}
        self.search_input.clear()
        self.results_list.clear()
        theme.clear_status(self.search_status)
        theme.clear_status(self.profile_status)

        if not self.repository.is_ready:
            self.set_status(self.search_status, self.repository.error, False)

        self.internal_stack.setCurrentIndex(0)
        QTimer.singleShot(50, self.focus_scanner)

    def back_to_search(self):
        self.current_fields = {}
        theme.clear_status(self.profile_status)
        self.internal_stack.setCurrentIndex(0)

        if not self.opened_from_results:
            theme.clear_status(self.search_status)
        QTimer.singleShot(50, self.focus_scanner)

    def go_back(self):
        if self.stack is not None:
            self.stack.setCurrentIndex(0)

    # -----------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------
    @staticmethod
    def split_name(full_name):
        parts = clean_value(full_name).split(None, 1)
        if not parts:
            return "Patient", ""
        return parts[0], parts[1] if len(parts) > 1 else ""

    @staticmethod
    def set_status(label, text, success):
        theme.set_status(label, text, "success" if success else "error")


if __name__ == "__main__":
    app = QApplication(sys.argv)

    theme.apply_app_theme(app)
    stack = QStackedWidget()
    screen = PatientLookupScreen(stack)

    stack.addWidget(screen)
    stack.resize(800, 480)
    stack.show()

    screen.prepare_for_lookup()

    sys.exit(app.exec_())
