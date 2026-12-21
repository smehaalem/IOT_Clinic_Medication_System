import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import (QApplication, QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
                             QScrollArea, QFrame)
from PyQt5.QtCore import Qt, QEvent, QTimer
import airtable_api
import app_theme as theme


class QuickLoginDialog(QDialog):
    """
    Staff sign-in gate: username + PIN; manager accounts then confirm their
    manager password (second step of the same sign-in).

    Uses the physical keyboard: Enter moves username -> PIN -> sign in.
    Problems are shown inside the dialog (no pop-ups), and the field that
    needs fixing is cleared/focused so the user can simply retype.
    """

    def __init__(self, parent=None, require_password=False):
        super().__init__(parent)
        self.require_password = require_password
        self.authenticated_user = None
        self.is_manager_phase = False
        self.matched_user_record = None
        self.init_ui()

    # -----------------------------------------------------------------
    # Layout
    # -----------------------------------------------------------------
    def init_ui(self):
        self.setWindowTitle("Staff Sign In")
        theme.prepare_dialog(self)
        self.setModal(True)
        self.setFixedWidth(theme.px(520))

        # The form sits in a scroll area that is only needed on very short
        # screens (see _fit_to_screen).
        self._content = QWidget()
        main_layout = QVBoxLayout(self._content)
        main_layout.setContentsMargins(theme.px(28), theme.px(24), theme.px(28), theme.px(24))
        main_layout.setSpacing(theme.px(6))

        self.title = theme.make_label("Staff Sign In", "title")
        self.title.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(self.title)
        self.subtitle = theme.make_label("Enter your username and PIN to open the medication system.",
                                         "subtitle", word_wrap=True)
        self.subtitle.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(self.subtitle)
        main_layout.addSpacing(theme.px(10))

        self.user_lbl = theme.make_label("Username", "field-label")
        main_layout.addWidget(self.user_lbl)
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter username")
        theme.add_search_icon(self.username_input, "user")
        self.username_input.returnPressed.connect(self.focus_next_field)
        self.username_input.textEdited.connect(self.clear_message)
        main_layout.addWidget(self.username_input)
        main_layout.addSpacing(theme.px(6))

        self.pin_lbl = theme.make_label("PIN Code", "field-label")
        main_layout.addWidget(self.pin_lbl)
        self.pin_input = QLineEdit()
        self.pin_input.setEchoMode(QLineEdit.Password)
        self.pin_input.setPlaceholderText("Enter PIN")
        theme.add_search_icon(self.pin_input, "lock")
        self.pin_input.returnPressed.connect(self.focus_next_field)
        self.pin_input.textEdited.connect(self.clear_message)
        main_layout.addWidget(self.pin_input)

        self.pass_lbl = theme.make_label("Manager Password", "field-label")
        main_layout.addWidget(self.pass_lbl)
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("Enter manager password")
        theme.add_search_icon(self.password_input, "shield")
        self.password_input.returnPressed.connect(self.handle_verification)
        self.password_input.textEdited.connect(self.clear_message)
        main_layout.addWidget(self.password_input)
        if not self.require_password:
            # Shown only when a manager reaches the password step.
            self.pass_lbl.hide()
            self.password_input.hide()

        main_layout.addSpacing(theme.px(8))
        # Inline feedback (wrong PIN, missing field, connection problem).
        self.message = theme.make_status_label()
        main_layout.addWidget(self.message)
        main_layout.addSpacing(theme.px(4))

        buttons = QHBoxLayout()
        buttons.setSpacing(theme.px(12))
        self.cancel_btn = theme.make_button("Cancel", variant="secondary")
        self.cancel_btn.clicked.connect(self.handle_cancel)
        self.verify_btn = theme.make_button("Sign In")
        self.verify_btn.clicked.connect(self.handle_verification)
        buttons.addWidget(self.cancel_btn, stretch=1)
        buttons.addWidget(self.verify_btn, stretch=2)
        main_layout.addLayout(buttons)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setFocusPolicy(Qt.NoFocus)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setWidget(self._content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._scroll)
        # Re-fit when rows or the message appear/disappear.
        for watched in (self.password_input, self.pin_input, self.message):
            watched.installEventFilter(self)
        self._fit_to_screen()

    def _fit_to_screen(self):
        """Show the whole form when it fits; otherwise cap at the screen height and scroll."""
        self._content.adjustSize()
        needed = self._content.sizeHint().height()
        area = theme.available_area(self)
        available = area.height() - theme.px(48) if area is not None else needed
        self._scroll.setMinimumHeight(min(needed, available))
        self.setMaximumHeight(max(available, theme.px(200)))
        self.adjustSize()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_to_screen()
        # Ready to type immediately.
        self.username_input.setFocus(Qt.OtherFocusReason)
        self.activateWindow()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Show, QEvent.Hide) and hasattr(self, '_scroll'):
            QTimer.singleShot(0, self._fit_to_screen)
        return super().eventFilter(obj, event)

    # -----------------------------------------------------------------
    # Feedback helpers
    # -----------------------------------------------------------------
    def show_error(self, text, field=None, clear_field=False):
        theme.set_status(self.message, text, "error")
        if field is not None:
            if clear_field:
                field.clear()
            field.setFocus(Qt.OtherFocusReason)
            field.selectAll()

    def clear_message(self):
        if self.message.isVisible():
            theme.clear_status(self.message)

    def set_busy(self, busy):
        self.verify_btn.setEnabled(not busy)
        self.verify_btn.setText("Checking..." if busy else
                                ("Confirm" if self.is_manager_phase else "Sign In"))
        if busy:
            # Paint "Checking..." before the (blocking) Airtable request.
            QApplication.processEvents()

    def focus_next_field(self):
        """Enter in username -> PIN; Enter in PIN -> password (if shown) or sign in."""
        if self.sender() is self.username_input and self.pin_input.isVisible():
            if not self.username_input.text().strip():
                self.show_error("Please enter your username.", self.username_input)
                return
            self.pin_input.setFocus(Qt.OtherFocusReason)
        elif self.sender() is self.pin_input and self.require_password:
            self.password_input.setFocus(Qt.OtherFocusReason)
        else:
            self.handle_verification()

    def handle_cancel(self):
        """Cancel closes the dialog; in the manager step it goes back to step one."""
        if self.is_manager_phase and not self.require_password:
            self._leave_manager_phase()
        else:
            self.reject()

    # -----------------------------------------------------------------
    # Verification (same rules as before)
    # -----------------------------------------------------------------
    @staticmethod
    def _is_manager_record(user):
        role_val = user.get("Role", "User")
        if isinstance(role_val, list):
            role_val = role_val[0] if role_val else "User"
        return str(role_val).strip().lower() in ("maneger", "manager")

    @staticmethod
    def _password_matches(user, password):
        db_pass_raw = str(user.get("Password", "")).strip()
        db_pass = db_pass_raw.split(".")[0] if "." in db_pass_raw else db_pass_raw
        return db_pass == password

    def _enter_manager_phase(self, user_match):
        """Second sign-in step for managers: confirm the manager password."""
        self.is_manager_phase = True
        self.matched_user_record = user_match
        self.title.setText("Manager Verification")
        self.subtitle.setText("This is a manager account. Enter your manager password to continue.")
        self.pin_lbl.hide()
        self.pin_input.hide()
        self.pass_lbl.show()
        self.password_input.show()
        self.password_input.clear()
        self.username_input.setReadOnly(True)
        self.cancel_btn.setText("Back")
        self.verify_btn.setText("Confirm")
        self.clear_message()
        self.password_input.setFocus(Qt.OtherFocusReason)

    def _leave_manager_phase(self):
        self.is_manager_phase = False
        self.matched_user_record = None
        self.title.setText("Staff Sign In")
        self.subtitle.setText("Enter your username and PIN to open the medication system.")
        self.pass_lbl.hide()
        self.password_input.hide()
        self.password_input.clear()
        self.pin_lbl.show()
        self.pin_input.show()
        self.pin_input.clear()
        self.username_input.setReadOnly(False)
        self.cancel_btn.setText("Cancel")
        self.verify_btn.setText("Sign In")
        self.clear_message()
        self.pin_input.setFocus(Qt.OtherFocusReason)

    def handle_verification(self):
        if not self.verify_btn.isEnabled():
            return  # a check is already running

        if self.is_manager_phase:
            password = self.password_input.text().strip()
            if not password:
                self.show_error("Please enter your manager password.", self.password_input)
                return
            if not self._password_matches(self.matched_user_record, password):
                self.show_error("Incorrect manager password. Please try again.",
                                self.password_input, clear_field=True)
                return
            self.authenticated_user = self.matched_user_record
            self.accept()
            return

        username = self.username_input.text().strip()
        pin = self.pin_input.text().strip()
        if not username:
            self.show_error("Please enter your username.", self.username_input)
            return
        if not pin:
            self.show_error("Please enter your PIN.", self.pin_input)
            return

        self.set_busy(True)
        try:
            all_users = airtable_api.get_all_users()
        except Exception as e:
            print(f"Sign-in lookup failed: {e}")
            all_users = None
        finally:
            self.set_busy(False)

        if not all_users:
            # get_all_users() falls back to the offline cache; empty means
            # neither Airtable nor the cache had any staff accounts.
            self.show_error("Could not load staff accounts. Check the internet connection and try again.")
            return

        user_match = None
        for u in all_users:
            db_user = str(u.get("Username", "")).strip()
            db_pin_raw = str(u.get("PIN Code", "")).strip()
            db_pin = db_pin_raw.split(".")[0] if "." in db_pin_raw else db_pin_raw
            if db_user == username and db_pin == pin:
                user_match = u
                break
        if not user_match:
            self.show_error("Wrong username or PIN. Please try again.", self.pin_input, clear_field=True)
            return
        if self.require_password:
            password = self.password_input.text().strip()
            if not self._password_matches(user_match, password):
                self.show_error("Incorrect manager password. Please try again.",
                                self.password_input, clear_field=True)
                return
        elif self._is_manager_record(user_match):
            self._enter_manager_phase(user_match)
            return
        self.authenticated_user = user_match
        self.accept()
