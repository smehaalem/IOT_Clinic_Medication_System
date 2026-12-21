import sys
import os
from datetime import datetime

# Updated path resolution to include both project root and Clinic subsystem paths
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(current_dir)
clinic_dir = os.path.join(root_dir, 'Clinic')

if root_dir not in sys.path:
    sys.path.append(root_dir)
if clinic_dir not in sys.path:
    sys.path.append(clinic_dir)

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QMessageBox, QStackedWidget, QDialog, QApplication, QScrollArea
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCursor

# Sub-screen imports
from screen.login_dialog import QuickLoginDialog
from screen.admin_page import UserManagementPage
from screen.stock_page import MedicationManagementPage
from screen.dispense_page import DispenseMedicationPage
from screen.inventory_view_page import InventoryViewPage

from screen.low_stock_dialog import LowStockReportDialog
import app_theme as theme

# Import KioskRouter from Clinic.kiosk_main
from Clinic.kiosk_main import KioskRouter

class MedicineSystemApp(QWidget):
    """ Simplified and Highly Readable Main Clinic Application Dashboard """
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Clinic Management System")
        # Comfortable default size for the HDMI monitor (the app opens maximized).
        self.resize(theme.px(1200), theme.px(720))
        self.setMinimumSize(1024, 640)
        theme.apply_theme(self)

        # One sign-in per visit to the medication system (see
        # handle_centralized_kiosk_login); cleared by secure_session_logout.
        self.authenticated_user = None
        self.authenticated_user_id = None
        self.authenticated_user_role = "user"
        self.authenticated_user_name = "System User"

        self.stack = QStackedWidget(self)
        self.build_main_menu_screen()      # Index 0
        self.build_medicine_sub_menu()     # Index 1

        # Connect internal sub-pages to the Main Stack Core
        self.admin_page = UserManagementPage(on_back_to_menu=self.return_to_sub_menu)
        self.stack.addWidget(self.admin_page)  # Index 2

        self.med_management_page = MedicationManagementPage(on_back_to_menu=self.return_to_sub_menu)
        self.stack.addWidget(self.med_management_page)  # Index 3

        self.dispense_page = DispenseMedicationPage(on_back_to_menu=self.return_to_sub_menu)
        self.stack.addWidget(self.dispense_page)  # Index 4

        self.inventory_view_page = InventoryViewPage(self, on_back_to_menu=self.return_to_sub_menu)
        self.stack.addWidget(self.inventory_view_page)  # Index 5

        # Seamless Integration: Embed KioskRouter inside the framework stack
        self.kiosk_router_page = KioskRouter(on_back_to_main=lambda: self.stack.setCurrentIndex(0))
        self.stack.addWidget(self.kiosk_router_page)  # Index 6

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # Scrolls rather than clipping if the window is smaller than a screen needs.
        layout.addWidget(theme.scroll_guard(self.stack))
        self.setLayout(layout)
        # Each screen is sized by itself, not by the largest screen in the app.
        theme.size_stacks_to_current_page(self)

    def build_menu_page(self, title_text, subtitle_text):
        """Centered menu column shared by the main menu and the medicine menu."""
        page, page_layout = theme.make_page()
        column = QWidget()
        column.setFixedWidth(theme.px(560))
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(theme.px(14))

        title = theme.make_label(title_text, "display")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        subtitle = theme.make_label(subtitle_text, "subtitle")
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)
        self._last_menu_subtitle = subtitle
        layout.addSpacing(theme.px(12))

        page_layout.addStretch(1)
        page_layout.addWidget(column, alignment=Qt.AlignHCenter)
        page_layout.addStretch(1)

        # Scroll instead of squeezing the buttons together if the window is short.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.viewport().setProperty("role", "page")
        scroll.viewport().setAttribute(Qt.WA_StyledBackground, True)
        scroll.setWidget(page)
        return scroll, layout

    def add_menu_button(self, layout, text, handler, variant="primary"):
        button = QPushButton(text)
        theme.style(button, variant=variant, size="large")
        button.clicked.connect(handler)
        layout.addWidget(button)
        return button

    def build_main_menu_screen(self):
        page, layout = self.build_menu_page("Clinic Main Menu", "Choose a workspace")

        # Entering the medication system requires one staff sign-in.
        self.add_menu_button(layout, "Medicine Stock (Storage)", self.handle_centralized_kiosk_login)
        self.add_menu_button(layout, "Patient Kiosk (Check-In)", self.open_patient_kiosk)

        self.stack.addWidget(page)

    def open_patient_kiosk(self):
        self.stack.setCurrentIndex(6)

    def build_medicine_sub_menu(self):
        page, layout = self.build_menu_page("Medicine Operations", "")
        # The subtitle shows who is signed in (set in _refresh_sub_menu_for_session).
        self.session_label = self._last_menu_subtitle

        self.add_menu_button(layout, "Add New Medicine", self.direct_open_add_medicine)
        self.add_menu_button(layout, "Give Medicine (Dispense)", self.direct_open_dispense)
        self.add_menu_button(layout, "View Active Stock", self.direct_open_inventory_browser)
        self.add_menu_button(layout, "Low Stock Report", self.launch_low_stock_report)
        # Manager-only: shown only while a manager is signed in.
        self.manager_portal_btn = self.add_menu_button(
            layout, "Manager Portal", self.direct_open_manager_portal, variant="secondary"
        )
        self.manager_portal_btn.hide()

        layout.addSpacing(theme.px(6))
        back_btn = QPushButton("Log Out && Go Back")
        theme.style(back_btn, variant="ghost")
        back_btn.clicked.connect(self.secure_session_logout)
        layout.addWidget(back_btn)

        self.stack.addWidget(page)

    # -----------------------------------------------------------------
    # Session (single sign-in) and role handling
    # -----------------------------------------------------------------
    @staticmethod
    def _clean_text_value(value):
        """Return a clean string from Airtable values that may be plain text or lists."""
        if value is None:
            return ""
        if isinstance(value, list):
            value = value[0] if value else ""
        text = str(value).strip()
        return "" if text.lower() in ("none", "null", "nan") else text

    def _resolve_logged_in_full_name(self, logged_in_user):
        """Prefer the staff member's full name; fall back to the username."""
        for key in ("Full Name", "FullName", "Name", "Staff Name", "Employee Name", "Display Name"):
            value = self._clean_text_value(logged_in_user.get(key))
            if value:
                return value
        return self._clean_text_value(logged_in_user.get("Username")) or "Staff"

    def is_logged_in(self):
        return self.authenticated_user is not None

    def is_manager(self):
        return self.is_logged_in() and self.authenticated_user_role in ("maneger", "manager")

    def _apply_authenticated_session_to_pages(self):
        """Push the current sign-in into the pages that record who did what."""
        self.med_management_page.set_current_user(self.authenticated_user_id)
        self.dispense_page.set_user_session(self.authenticated_user_role, self.authenticated_user_name)

    def _refresh_sub_menu_for_session(self):
        self.manager_portal_btn.setVisible(self.is_manager())
        if self.is_logged_in():
            self.session_label.setText(
                f"Signed in as {self.authenticated_user_name} ({self.authenticated_user_role.capitalize()})"
            )
        else:
            self.session_label.setText("")

    def handle_centralized_kiosk_login(self):
        """Sign in once when entering the medication system."""
        dialog = QuickLoginDialog(self)
        if dialog.exec_() != QDialog.Accepted or not dialog.authenticated_user:
            return

        logged_in_user = dialog.authenticated_user
        self.authenticated_user = logged_in_user
        self.authenticated_user_id = logged_in_user.get("record_id") or logged_in_user.get("id")
        self.authenticated_user_role = (self._clean_text_value(logged_in_user.get("Role")) or "user").lower()
        self.authenticated_user_name = self._resolve_logged_in_full_name(logged_in_user)

        self._apply_authenticated_session_to_pages()
        self._refresh_sub_menu_for_session()
        print(f"Logged in staff: {self.authenticated_user_name} ({self.authenticated_user_role})")
        self.stack.setCurrentIndex(1)

    def _require_session(self):
        """Every medication screen needs a signed-in user."""
        if self.is_logged_in():
            return True
        self.stack.setCurrentIndex(0)
        return False

    def direct_open_add_medicine(self):
        if not self._require_session():
            return
        self._apply_authenticated_session_to_pages()
        self.med_management_page.clear_all_fields()
        self.stack.setCurrentIndex(3)

    def direct_open_dispense(self):
        if not self._require_session():
            return
        self.dispense_page.clear_page()
        self._apply_authenticated_session_to_pages()
        self.stack.setCurrentIndex(4)

    def direct_open_inventory_browser(self):
        if not self._require_session():
            return
        self.inventory_view_page.refresh_inventory_data()
        self.stack.setCurrentIndex(5)

    def direct_open_manager_portal(self):
        if not self._require_session():
            return
        if not self.is_manager():
            QMessageBox.critical(self, "Security Error", "The Manager Portal is available to managers only.")
            return
        self.admin_page.load_users_data()
        self.stack.setCurrentIndex(2)

    def return_to_sub_menu(self):
        """Back buttons of the medication screens: stay signed in."""
        if self.is_logged_in():
            self.stack.setCurrentIndex(1)
        else:
            self.stack.setCurrentIndex(0)

    def secure_session_logout(self):
        self.authenticated_user = None
        self.authenticated_user_id = None
        self.authenticated_user_role = "user"
        self.authenticated_user_name = "System User"
        self._refresh_sub_menu_for_session()
        self.stack.setCurrentIndex(0)

    def launch_low_stock_report(self):
        # Same report data (inventory_check.fetch_low_stock_medicines), shown as
        # a themed Qt dialog. The previous Tk window ran a nested Tk mainloop
        # that never returned, which froze this window after the report closed.
        dialog = LowStockReportDialog(self)
        dialog.exec_()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    theme.apply_app_theme(app)
    window = MedicineSystemApp()
    theme.show_main_window(window)
    sys.exit(app.exec_())