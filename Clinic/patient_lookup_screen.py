# -*- coding: utf-8 -*-
"""
Find Patient / Print Card screen (read-only).

- Opens with every patient listed (loaded from Airtable in the background).
- Typing in the search box filters the list instantly by name or Personal ID.
- Scanning a patient card (raw Personal ID) opens that patient's profile
  directly - no click needed, the scanner field has focus automatically.
- The profile is read-only and offers Print / Reprint Card.

Patients cannot be created, edited or deleted from this screen.
"""

import sys
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QStackedWidget, QListWidget, QListWidgetItem
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal

import kiosk_theme as theme
from patient_repository import PatientRepository, PatientLookupError, clean_value

try:
    from printer_engine import create_label, print_label
except Exception:
    create_label = None
    print_label = None


# (Airtable field name, display label) shown on the read-only profile.
PROFILE_FIELDS = [
    ("Personal ID", "Personal ID"),
    ("Name", "Full Name"),
    ("Language", "Language"),
    ("Date of Birth", "Date of Birth"),
    ("Phone", "Phone"),
    ("Gender", "Gender"),
    ("ID Type", "ID Type"),
    ("City \\ Unhoused", "City / Unhoused"),
    ("Referred by", "Referred by"),
    ("Manual ID", "Manual ID"),
    ("Emergy contact", "Emergency Contact"),
    ("Notes", "Notes"),
]

# Rows drawn in the list at once; typing narrows the list further.
MAX_LIST_ROWS = 200


class PatientLoader(QThread):
    """Loads all patients off the UI thread so the screen never freezes."""

    loaded = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, repository, parent=None):
        super().__init__(parent)
        self.repository = repository

    def run(self):
        try:
            self.loaded.emit(self.repository.list_all())
        except PatientLookupError as error:
            self.failed.emit(str(error))
        except Exception as error:
            print(f"PatientLoader: {error}")
            self.failed.emit("Could not load patients from Airtable.")


class PatientLookupScreen(QWidget):
    """Read-only patient list, profile view and card printing."""

    def __init__(self, stack):
        super().__init__()

        self.stack = stack
        self.repository = PatientRepository()
        self.all_patients = []
        self.loader = None
        self.current_fields = {}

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
            "Scan a patient card, or type to filter the list.",
            left=back_btn,
        )
        layout.addLayout(header)

        # Hidden field that receives scanner input. The scanner behaves like
        # a keyboard and sends Enter after the raw Personal ID.
        self.scan_input = theme.make_hidden_scanner(page, self.handle_scan)

        search_row = QHBoxLayout()
        search_row.setSpacing(theme.px(12))

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type a name or Personal ID to filter")
        theme.add_search_icon(self.search_input)
        self.search_input.textChanged.connect(self.apply_filter)
        # A card scanned while the search box has focus lands here.
        self.search_input.returnPressed.connect(self.handle_search_return)

        clear_btn = theme.make_button("Clear", variant="secondary", min_width=120)
        clear_btn.clicked.connect(self.clear_filter)

        search_row.addWidget(self.search_input, stretch=1)
        search_row.addWidget(clear_btn)
        layout.addLayout(search_row)

        self.search_status = theme.make_status_label()
        layout.addWidget(self.search_status)

        self.results_list = QListWidget()
        self.results_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        theme.make_person_list(self.results_list)
        self.results_list.itemClicked.connect(self.open_selected_result)
        layout.addWidget(self.results_list, stretch=1)

        self.internal_stack.addWidget(page)

        # Zero-click scanning on this page.
        self.scanner_guard = theme.ScannerFocusGuard(page, self.scan_input)

    # -----------------------------------------------------------------
    # Profile page
    # -----------------------------------------------------------------
    def init_profile_page(self):
        page, root = theme.make_page()

        self.profile_back_btn = theme.make_button("Back to List", variant="secondary")
        self.profile_back_btn.clicked.connect(self.back_to_search)

        self.print_btn = theme.make_button("Print / Reprint Card")
        self.print_btn.clicked.connect(self.print_current_card)

        header, self.profile_title, _ = theme.make_header(
            "Patient", left=self.profile_back_btn, right=(self.print_btn,)
        )
        self.profile_title.setWordWrap(True)
        root.addLayout(header)

        self.profile_status = theme.make_status_label()
        root.addWidget(self.profile_status)

        self.profile_view = theme.ProfileView(PROFILE_FIELDS)
        root.addWidget(self.profile_view, stretch=1)

        self.internal_stack.addWidget(page)

    # -----------------------------------------------------------------
    # Loading & filtering
    # -----------------------------------------------------------------
    def load_patients(self):
        if not self.repository.is_ready:
            self.set_status(self.search_status, self.repository.error, False)
            return
        if self.loader is not None and self.loader.isRunning():
            return

        theme.set_status(self.search_status, "Loading patients...", "info")
        self.loader = PatientLoader(self.repository, self)
        self.loader.loaded.connect(self.on_patients_loaded)
        self.loader.failed.connect(lambda message: self.set_status(self.search_status, message, False))
        self.loader.start()

    def on_patients_loaded(self, records):
        self.all_patients = records
        self.apply_filter()

    @staticmethod
    def _summary(record):
        fields = record.get("fields", {}) or {}
        name = clean_value(fields.get("Name"))
        personal_id = clean_value(fields.get("Personal ID"))
        return name, personal_id, clean_value(fields.get("Date of Birth"))

    def filtered_patients(self):
        query = self.search_input.text().strip().lower()
        if not query:
            return list(self.all_patients)
        matches = []
        for record in self.all_patients:
            name, personal_id, _ = self._summary(record)
            if query in name.lower() or query in personal_id.lower():
                matches.append(record)
        return matches

    def apply_filter(self):
        """Redraw the list from the loaded patients (called on every keystroke)."""
        matches = self.filtered_patients()

        self.results_list.setUpdatesEnabled(False)
        self.results_list.clear()
        for record in matches[:MAX_LIST_ROWS]:
            name, personal_id, dob = self._summary(record)
            item = QListWidgetItem(name or "(no name)")
            item.setData(theme.PersonDelegate.META_ROLE,
                         f"ID {personal_id or '-'}   ·   Born {dob or '-'}")
            item.setData(Qt.UserRole, record)
            self.results_list.addItem(item)
        self.results_list.setUpdatesEnabled(True)

        if self.loader is not None and self.loader.isRunning() and not self.all_patients:
            return
        if not self.all_patients:
            self.set_status(self.search_status, "No patients were found in Airtable.", False)
        elif not matches:
            self.set_status(self.search_status, "No matching patient was found.", False)
        elif len(matches) > MAX_LIST_ROWS:
            theme.set_status(
                self.search_status,
                f"Showing the first {MAX_LIST_ROWS} of {len(matches)} patients. Type to narrow the list.",
                "muted"
            )
        else:
            theme.set_status(
                self.search_status,
                f"{len(matches)} patient(s). Tap a patient to open the profile.",
                "muted"
            )

    def clear_filter(self):
        self.search_input.clear()
        self.scanner_guard.focus_scanner(clear=True)

    # -----------------------------------------------------------------
    # Actions
    # -----------------------------------------------------------------
    def handle_scan(self):
        scanned = self.scan_input.text().strip()
        self.scan_input.clear()
        if scanned:
            self.open_by_personal_id(scanned)

    def handle_search_return(self):
        """Enter in the search box: a scanned card, or a single filtered match."""
        text = self.search_input.text().strip()
        if not text:
            return
        for record in self.all_patients:
            if self._summary(record)[1] == text:
                self.show_profile(record)
                return
        matches = self.filtered_patients()
        if len(matches) == 1:
            self.show_profile(matches[0])
        elif text.isdigit():
            # Looks like an ID that is not in the loaded list: ask Airtable.
            self.open_by_personal_id(text)

    def open_by_personal_id(self, personal_id):
        try:
            record = self.repository.find_by_personal_id(personal_id)
        except PatientLookupError as error:
            self.set_status(self.search_status, str(error), False)
            return
        self.show_profile(record)

    def open_selected_result(self, item):
        record = item.data(Qt.UserRole) if item else None
        if record:
            self.show_profile(record)

    def show_profile(self, record):
        self.current_fields = dict(record.get("fields", {}) or {})
        self.profile_view.set_fields(self.current_fields)

        name = clean_value(self.current_fields.get("Name")) or "Patient"
        # The name is shown in the profile's name card below the header.
        self.profile_title.setText("Patient Profile")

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
        """Reset the screen each time it is opened from the menu and reload."""
        self.current_fields = {}
        self.search_input.clear()
        theme.clear_status(self.profile_status)
        self.internal_stack.setCurrentIndex(0)
        self.apply_filter()
        self.load_patients()
        self.scanner_guard.focus_scanner(clear=True)

    def back_to_search(self):
        """Back to the list, keeping the current filter."""
        self.current_fields = {}
        theme.clear_status(self.profile_status)
        self.internal_stack.setCurrentIndex(0)
        self.scanner_guard.focus_scanner(clear=True)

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
