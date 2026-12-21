import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QMessageBox)
from PyQt5.QtCore import Qt, QEvent, QTimer
from PyQt5.QtGui import QCursor
import airtable_api
import app_theme as theme

# Display text for keyboard keys whose internal value is an emoji label.
KEY_DISPLAY = {'🔑 admin': 'admin', '🔽 Hide': 'Hide', '⌫': 'Del'}


class QuickLoginDialog(QDialog):
    """ Modern Pop-up Gate - Keyboard Hidden by Default, Opens ONLY on Click/Touch """

    def __init__(self, parent=None, require_password=False):
        super().__init__(parent)
        self.require_password = require_password
        self.authenticated_user = None
        self.current_focused_input = None
        # Managers confirm their manager password after username + PIN
        # (second step of the same sign-in).
        self.is_manager_phase = False
        self.matched_user_record = None
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Security Verification")
        self.setFixedWidth(theme.px(720))

        # The form lives in a scroll area that is only ever needed when the
        # dialog (with its keyboard) is taller than the screen; normally it is
        # sized to show everything (see _fit_to_screen).
        self._content = QWidget()
        main_layout = QVBoxLayout(self._content)
        main_layout.setContentsMargins(theme.px(28), theme.px(24), theme.px(28), theme.px(24))
        main_layout.setSpacing(theme.px(8))

        title = theme.make_label("Security Gate", "title")
        title.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title)
        subtitle = theme.make_label("Sign in with your staff username and PIN.", "subtitle")
        subtitle.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(subtitle)
        main_layout.addSpacing(theme.px(8))

        main_layout.addWidget(theme.make_label("Username", "field-label"))
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter username")
        self.username_input.focusInEvent = lambda event: self.handle_input_focus(self.username_input, event)
        main_layout.addWidget(self.username_input)

        self.pin_lbl = theme.make_label("PIN Code", "field-label")
        main_layout.addWidget(self.pin_lbl)
        self.pin_input = QLineEdit()
        self.pin_input.setEchoMode(QLineEdit.Password)
        self.pin_input.setPlaceholderText("••••")
        self.pin_input.focusInEvent = lambda event: self.handle_input_focus(self.pin_input, event)
        main_layout.addWidget(self.pin_input)

        self.pass_lbl = theme.make_label("Manager Password", "field-label")
        main_layout.addWidget(self.pass_lbl)
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("Enter manager password")
        self.password_input.focusInEvent = lambda event: self.handle_input_focus(self.password_input, event)
        main_layout.addWidget(self.password_input)
        if not self.require_password:
            # Shown only when a manager reaches the password step.
            self.pass_lbl.hide()
            self.password_input.hide()

        main_layout.addSpacing(theme.px(8))
        verify_btn = QPushButton("Verify Identity")
        theme.style(verify_btn)
        verify_btn.clicked.connect(self.handle_verification)
        main_layout.addWidget(verify_btn)

        # ⌨️ حاوية لوحة المفاتيح
        self.keyboard_widget = QWidget()
        keyboard_layout = QVBoxLayout(self.keyboard_widget)
        keyboard_layout.setContentsMargins(0, theme.px(8), 0, 0)
        keyboard_layout.setSpacing(theme.px(6))

        rows = [
            ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'],
            ['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p'],
            ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', '-'],
            ['z', 'x', 'c', 'v', 'b', 'n', 'm', '🔑 admin', 'Clear', '⌫', '🔽 Hide']
        ]

        for row in rows:
            row_layout = QHBoxLayout()
            row_layout.setSpacing(theme.px(6))
            for key in row:
                btn = QPushButton(KEY_DISPLAY.get(key, key))
                btn.setFocusPolicy(Qt.NoFocus)
                theme.style_key(btn, action=key in ['Clear', '⌫', '🔑 admin', '🔽 Hide'])
                btn.clicked.connect(lambda checked, k=key: self.handle_key_press(k))
                row_layout.addWidget(btn)
            keyboard_layout.addLayout(row_layout)

        main_layout.addWidget(self.keyboard_widget)

        # 🔐 مخفي تماماً عند التشغيل الأولي (By Default)
        self.keyboard_widget.hide()

        self._scroll = theme.scroll_guard(self._content)
        self._scroll.viewport().setProperty("role", None)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._scroll)
        # Re-fit whenever the keyboard (or the manager password row) appears or hides.
        for watched in (self.keyboard_widget, self.password_input):
            watched.installEventFilter(self)
        self._fit_to_screen()

        # 🔥 تفعيل الـ Event Filter فقط في آخر الدالة بعد ضمان جرد وبناء كل الـ Objects بسلام
        self.username_input.installEventFilter(self)
        self.pin_input.installEventFilter(self)
        self.password_input.installEventFilter(self)

        # إعطاء تركيز مبدئي صامت بدون إظهار الكيبورد
        self.current_focused_input = self.username_input
        self.username_input.setFocus()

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

    def handle_input_focus(self, input_field, event):
        self.current_focused_input = input_field
        super(QLineEdit, input_field).focusInEvent(event)
        input_field.setFocus(Qt.OtherFocusReason)
        input_field.setCursorPosition(len(input_field.text()))

    def eventFilter(self, obj, event):
        # حماية شاملة: تأكدي أولاً من أن الحقول قد تم تهيئتها بالكامل بالذاكرة قبل المقارنة
        u_input = getattr(self, 'username_input', None)
        p_input = getattr(self, 'pin_input', None)
        pass_input = getattr(self, 'password_input', None)

        if obj in [u_input, p_input, pass_input] and obj is not None:
            if event.type() in [QEvent.MouseButtonPress, QEvent.MouseButtonRelease]:
                self.keyboard_widget.show()
        if obj in (getattr(self, 'keyboard_widget', None), pass_input) and                 event.type() in (QEvent.Show, QEvent.Hide) and hasattr(self, '_scroll'):
            QTimer.singleShot(0, self._fit_to_screen)
        return super().eventFilter(obj, event)

    def handle_key_press(self, key):
        if not self.current_focused_input: return
        current_text = self.current_focused_input.text()

        if key == '⌫':
            self.current_focused_input.setText(current_text[:-1])
        elif key == 'Clear':
            self.current_focused_input.clear()
        elif key == '🔑 admin':
            self.current_focused_input.setText("admin")
        elif key == '🔽 Hide':
            self.keyboard_widget.hide()
            return
        else:
            self.current_focused_input.setText(current_text + key)

        self.current_focused_input.setFocus(Qt.OtherFocusReason)
        self.current_focused_input.setCursorPosition(len(self.current_focused_input.text()))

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
        self.pin_lbl.hide()
        self.pin_input.hide()
        self.pass_lbl.show()
        self.password_input.show()
        self.username_input.setReadOnly(True)
        self.current_focused_input = self.password_input
        self.password_input.setFocus(Qt.OtherFocusReason)

    def handle_verification(self):
        if self.is_manager_phase:
            password = self.password_input.text().strip()
            if not password:
                QMessageBox.warning(self, "Input Error", "Manager Password field cannot be left blank.")
                return
            if not self._password_matches(self.matched_user_record, password):
                QMessageBox.critical(self, "Access Denied", "Incorrect Manager Security Password.")
                return
            self.authenticated_user = self.matched_user_record
            self.accept()
            return

        username = self.username_input.text().strip()
        pin = self.pin_input.text().strip()
        if not username or not pin:
            QMessageBox.warning(self, "Input Error", "All fields must be filled.")
            return
        try:
            all_users = airtable_api.get_all_users()
            user_match = None
            for u in all_users:
                db_user = str(u.get("Username", "")).strip()
                db_pin_raw = str(u.get("PIN Code", "")).strip()
                db_pin = db_pin_raw.split(".")[0] if "." in db_pin_raw else db_pin_raw
                if db_user == username and db_pin == pin:
                    user_match = u
                    break
            if not user_match:
                QMessageBox.critical(self, "Access Denied", "Invalid Username or PIN Code.")
                return
            if self.require_password:
                password = self.password_input.text().strip()
                if not self._password_matches(user_match, password):
                    QMessageBox.critical(self, "Access Denied", "Incorrect Manager Security Password.")
                    return
            elif self._is_manager_record(user_match):
                self._enter_manager_phase(user_match)
                return
            self.authenticated_user = user_match
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Database Error", f"Connection failed: {str(e)}")