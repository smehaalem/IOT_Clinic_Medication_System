import sys
import os
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QMessageBox, QStackedWidget
)
from PyQt5.QtCore import Qt, QEvent

import kiosk_theme as theme
from patient_repository import PatientRepository, PatientLookupError, clean_value


# (Airtable field, display label, full width) shown on the Check-In profile.
CHECKIN_PROFILE_FIELDS = [
    ("Personal ID", "Personal ID", False),
    ("Name", "Full Name", False),
    ("Language", "Language", False),
    ("Date of Birth", "Date of Birth", False),
    ("Phone", "Phone", False),
    ("Gender", "Gender", False),
    ("ID Type", "ID Type", False),
    ("City \ Unhoused", "City / Unhoused", False),
    ("Referred by", "Referred by", False),
    ("Emergy contact", "Emergency Contact", True),
    ("Notes", "Notes", True),
]


class CheckinScreen(QWidget):
    """
    Patient Check-In terminal.
    Optimized for Raspberry Pi touch displays and keyboard-wedge QR/barcode scanners.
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

        # Keep keyboard focus on the hidden scanner field while on the scan view.
        self.installEventFilter(self)

    def showEvent(self, event):
        """Focus the scanner field as soon as the screen is shown."""
        super().showEvent(event)
        self.prepare_for_scan()

    # =====================================================================
    # SCREEN 0: Scan / type Personal ID
    # =====================================================================
    def init_search_view(self):
        view, layout = theme.make_page()
        layout.setAlignment(Qt.AlignHCenter | Qt.AlignTop)

        card, form_layout = theme.make_card(margins=(32, 26, 32, 26))
        card.setMaximumWidth(theme.px(760))

        form_layout.addWidget(theme.make_label("Patient Check-In", "title"))
        form_layout.addWidget(theme.make_label(
            "Scan your patient card, or type your Personal ID or full name below.",
            "subtitle", word_wrap=True
        ))

        # Hidden field that receives scanner input (the scanner types like a
        # keyboard and sends Enter).
        self.hidden_qr_input = QLineEdit()
        self.hidden_qr_input.setProperty("role", "scanner")
        self.hidden_qr_input.setFixedSize(1, 1)
        self.hidden_qr_input.returnPressed.connect(self.process_hardware_scan_trigger)
        form_layout.addWidget(self.hidden_qr_input)

        scan_ready = theme.make_status_label()
        theme.set_status(scan_ready, "Ready to scan - hold your card under the scanner.", "info")
        form_layout.addWidget(scan_ready)

        form_layout.addSpacing(theme.px(4))
        form_layout.addWidget(theme.make_label("PERSONAL ID OR FULL NAME", "field-label"))

        self.id_input = QLineEdit()
        self.id_input.setPlaceholderText("e.g. 100234")
        self.id_input.returnPressed.connect(self.process_manual_check_trigger)
        form_layout.addWidget(self.id_input)

        form_layout.addSpacing(theme.px(6))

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

    # =====================================================================
    # SCREEN 1: Read-only patient profile
    # =====================================================================
    def init_profile_view(self):
        view, outer_layout = theme.make_page()

        back_to_scan_btn = theme.make_button("Back to Scanner", variant="secondary")
        back_to_scan_btn.clicked.connect(self.return_to_scanner_screen)

        close_action_btn = theme.make_button("Done && Close")
        close_action_btn.clicked.connect(self.exit_patient_kiosk_context)

        header, self.welcome_title, _ = theme.make_header(
            "Welcome Back!", right=(back_to_scan_btn, close_action_btn)
        )
        outer_layout.addLayout(header)

        self.profile_view = theme.ProfileView(CHECKIN_PROFILE_FIELDS)
        labels = self.profile_view.labels
        self.lbl_id = labels["Personal ID"]
        self.lbl_name = labels["Name"]
        self.lbl_lang = labels["Language"]
        self.lbl_dob = labels["Date of Birth"]
        self.lbl_phone = labels["Phone"]
        self.lbl_gender = labels["Gender"]
        self.lbl_type = labels["ID Type"]
        self.lbl_emergency = labels["Emergy contact"]
        self.lbl_city = labels["City \ Unhoused"]
        self.lbl_referred = labels["Referred by"]
        self.lbl_notes = labels["Notes"]

        outer_layout.addWidget(self.profile_view, stretch=1)
        self.kiosk_stack.addWidget(view)

    # =====================================================================
    # LOOKUP & NAVIGATION (behaviour unchanged)
    # =====================================================================
    def eventFilter(self, obj, event):
        if self.kiosk_stack.currentIndex() == 0:
            if event.type() in [QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.WindowActivate]:
                if not self.id_input.hasFocus():
                    self.hidden_qr_input.setFocus(Qt.OtherFocusReason)
        return super().eventFilter(obj, event)

    def prepare_for_scan(self):
        self.id_input.clear()
        self.hidden_qr_input.clear()
        self.hidden_qr_input.setFocus(Qt.OtherFocusReason)
        self.hidden_qr_input.activateWindow()

    def process_hardware_scan_trigger(self):
        # Scanned cards contain only the raw Personal ID: match it exactly.
        scanned_data = self.hidden_qr_input.text().strip()
        if scanned_data:
            self.execute_database_verification_query(target_id=scanned_data, allow_name=False)

    def process_manual_check_trigger(self):
        manual_id = self.id_input.text().strip()
        if not manual_id:
            QMessageBox.warning(self, "Input Required", "Please type your Personal ID card identity digits.")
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

        self.lbl_id.setText(clean_value(fields.get('Personal ID')) or '-')
        self.lbl_name.setText(clean_value(fields.get('Name')) or '-')
        self.lbl_lang.setText(clean_value(fields.get('Language')) or '-')
        self.lbl_dob.setText(clean_value(fields.get('Date of Birth')) or '-')
        self.lbl_phone.setText(clean_value(fields.get('Phone')) or '-')
        self.lbl_gender.setText(clean_value(fields.get('Gender')) or '-')
        self.lbl_type.setText(clean_value(fields.get('ID Type')) or '-')
        self.lbl_emergency.setText(clean_value(fields.get('Emergy contact')) or '-')
        self.lbl_city.setText(clean_value(fields.get('City \\ Unhoused')) or '-')
        self.lbl_referred.setText(clean_value(fields.get('Referred by')) or '-')
        self.lbl_notes.setText(clean_value(fields.get('Notes')) or '-')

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
