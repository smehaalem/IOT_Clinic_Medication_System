from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QMessageBox, QStackedWidget
)
from PyQt5.QtCore import Qt

import kiosk_theme as theme
from patient_repository import PatientRepository, PatientLookupError, clean_value


# (Airtable field, display label) shown on the Check-In profile.
CHECKIN_PROFILE_FIELDS = [
    ("Personal ID", "Personal ID"),
    ("Name", "Full Name"),
    ("Language", "Language"),
    ("Date of Birth", "Date of Birth"),
    ("Phone", "Phone"),
    ("Gender", "Gender"),
    ("ID Type", "ID Type"),
    ("City \\ Unhoused", "City / Unhoused"),
    ("Referred by", "Referred by"),
    ("Emergy contact", "Emergency Contact"),
    ("Notes", "Notes"),
]


class CheckinScreen(QWidget):
    """
    Patient Check-In terminal (read-only).

    Screen 0 waits for a scan: the hidden scanner field has focus as soon as
    the screen opens, and any click outside the manual ID field sends focus
    back to it. Screen 1 shows the patient's details until a navigation
    button is pressed (no timers, no printing).
    """

    def __init__(self, stack):
        super().__init__()
        self.stack = stack
        self.repository = None  # created on first lookup (read-only)

        self.kiosk_stack = QStackedWidget(self)

        self.init_search_view()  # Index 0
        self.init_profile_view()  # Index 1

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.kiosk_stack)

        self.kiosk_stack.setCurrentIndex(0)

    # =====================================================================
    # SCREEN 0: Scan / type Personal ID
    # =====================================================================
    def init_search_view(self):
        view, layout = theme.make_page()
        self.search_view = view

        card, form_layout = theme.make_card(margins=(28, 24, 28, 24))
        card.setMaximumWidth(theme.px(680))
        card.setMinimumWidth(theme.px(560))
        theme.add_shadow(card)

        heading = theme.make_label("Patient Check-In", "title")
        heading.setAlignment(Qt.AlignCenter)
        form_layout.addWidget(heading)
        intro = theme.make_label(
            "Hold your patient card under the scanner, or type your Personal ID or full name.",
            "subtitle", word_wrap=True
        )
        intro.setAlignment(Qt.AlignCenter)
        form_layout.addWidget(intro)
        form_layout.addSpacing(theme.px(4))

        # Hidden field that receives scanner input (the scanner types like a
        # keyboard and sends Enter). Not in the layout, so it takes no space.
        self.hidden_qr_input = theme.make_hidden_scanner(view, self.process_hardware_scan_trigger)

        scan_ready = theme.make_status_label()
        theme.set_status(scan_ready, "Scanner ready", "info")
        scan_ready.setAlignment(Qt.AlignCenter)
        form_layout.addWidget(scan_ready)

        form_layout.addWidget(theme.make_label("PERSONAL ID OR FULL NAME", "field-label"))

        self.id_input = QLineEdit()
        self.id_input.setPlaceholderText("e.g. 100234 or Dana Levi")
        theme.add_search_icon(self.id_input, "id-card")
        self.id_input.returnPressed.connect(self.process_manual_check_trigger)
        form_layout.addWidget(self.id_input)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(theme.px(12))

        back_btn = theme.make_button("Back", variant="secondary")
        back_btn.clicked.connect(self.exit_patient_kiosk_context)

        self.verify_btn = theme.make_button("Verify Profile")
        self.verify_btn.clicked.connect(self.process_manual_check_trigger)

        btn_layout.addWidget(back_btn, stretch=1)
        btn_layout.addWidget(self.verify_btn, stretch=2)
        form_layout.addLayout(btn_layout)

        layout.addStretch(1)
        layout.addWidget(card, alignment=Qt.AlignHCenter)
        layout.addStretch(2)
        self.kiosk_stack.addWidget(view)

        # Zero-click scanning: focus the hidden scanner field whenever this
        # view is shown, and snap back to it after stray clicks.
        self.scanner_guard = theme.ScannerFocusGuard(view, self.hidden_qr_input)

    # =====================================================================
    # SCREEN 1: Read-only patient profile
    # =====================================================================
    def init_profile_view(self):
        view, outer_layout = theme.make_page()

        back_to_scan_btn = theme.make_button("Back to Scanner", variant="secondary")
        back_to_scan_btn.clicked.connect(self.return_to_scanner_screen)

        close_action_btn = theme.make_button("Done && Close")
        close_action_btn.clicked.connect(self.exit_patient_kiosk_context)

        # Navigation lives in the header so it is always visible.
        header, self.welcome_title, _ = theme.make_header(
            "Welcome Back!", left=back_to_scan_btn, right=(close_action_btn,)
        )
        self.welcome_title.setWordWrap(True)
        outer_layout.addLayout(header)

        self.profile_view = theme.ProfileView(CHECKIN_PROFILE_FIELDS)
        outer_layout.addWidget(self.profile_view, stretch=1)
        self.kiosk_stack.addWidget(view)

    # =====================================================================
    # LOOKUP & NAVIGATION
    # =====================================================================
    def prepare_for_scan(self):
        """Reset the scan view: clear both inputs and focus the scanner."""
        self.id_input.clear()
        self.scanner_guard.focus_scanner(clear=True)

    def process_hardware_scan_trigger(self):
        # Scanned cards contain only the raw Personal ID: match it exactly.
        scanned_data = self.hidden_qr_input.text().strip()
        self.hidden_qr_input.clear()
        if scanned_data:
            self.execute_database_verification_query(target_id=scanned_data, allow_name=False)

    def process_manual_check_trigger(self):
        manual_id = self.id_input.text().strip()
        if not manual_id:
            QMessageBox.warning(self, "Input Required", "Please type your Personal ID or full name.")
            return
        self.execute_database_verification_query(target_id=manual_id, allow_name=True)

    def get_repository(self):
        if self.repository is None:
            self.repository = PatientRepository()
        return self.repository

    def execute_database_verification_query(self, target_id, allow_name=False):
        """
        Read-only lookup. Opens a profile only when exactly one record matches:
        - Personal ID: exact match (scanned or typed).
        - Full name (typed only): exact, case-insensitive match.
        No match or an ambiguous match shows an error - it never guesses.
        """
        repository = self.get_repository()

        if not repository.is_ready:
            QMessageBox.critical(self, "Configuration Error", repository.error)
            self.prepare_for_scan()
            return

        record = None
        try:
            record = repository.find_by_personal_id(target_id)
        except PatientLookupError as id_error:
            message = str(id_error)
            # Only fall back to the name when nothing matched by ID; an ID
            # duplicate or a connection failure is reported as is.
            if allow_name and message.startswith("No patient found"):
                try:
                    record = repository.find_by_exact_name(target_id)
                except PatientLookupError as name_error:
                    message = str(name_error)
                    if message.startswith("No patient found"):
                        message = f"No registered profile matches: {target_id}"

            if record is None:
                QMessageBox.critical(
                    self,
                    "Profile Not Found",
                    f"{message}\nPlease step over to the Medical Secretary desk."
                )
                self.prepare_for_scan()
                return

        fields = record.get('fields', {}) or {}
        self.welcome_title.setText(f"Welcome, {clean_value(fields.get('Name')) or 'Patient'}!")
        self.profile_view.set_fields(fields)
        self.profile_view.scroll_to_top()
        self.kiosk_stack.setCurrentIndex(1)

    def return_to_scanner_screen(self):
        self.kiosk_stack.setCurrentIndex(0)
        self.prepare_for_scan()

    def exit_patient_kiosk_context(self):
        self.id_input.clear()
        self.hidden_qr_input.clear()
        self.kiosk_stack.setCurrentIndex(0)
        self.stack.setCurrentIndex(0)
