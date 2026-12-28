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
    QPushButton, QFrame, QMessageBox, QStackedWidget, QDialog, QApplication, QScrollArea,
    QGridLayout
)
from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QCursor

# Sub-screen imports
from screen.login_dialog import QuickLoginDialog
from screen.admin_page import UserManagementPage
from screen.stock_page import MedicationManagementPage
from screen.dispense_page import DispenseMedicationPage
from screen.inventory_view_page import InventoryViewPage

from screen.low_stock_dialog import LowStockReportDialog
from inventory_check import fetch_low_stock_medicines
import app_theme as theme

# Import KioskRouter from Clinic.kiosk_main
from Clinic.kiosk_main import KioskRouter

import airtable_api
import sync_manager

from screen.inventory_view_page import EXPIRY_WARNING_DAYS

# App-bar section name for each page of the main stack.
SECTION_NAMES = {
    0: "Main Menu", 1: "Medication System", 2: "Manager Portal", 3: "Add / Restock",
    4: "Dispense", 5: "Stock Directory", 6: "Patient Kiosk",
}


class ConnectionChecker(QThread):
    """Checks Airtable health without freezing the UI (see sync_manager.cloud_status)."""
    checked = pyqtSignal(object)

    def run(self):
        try:
            self.checked.emit(sync_manager.cloud_status())
        except Exception:
            self.checked.emit("offline")


class StockStatsLoader(QThread):
    """
    Counts for the dashboard shortcuts, computed exactly like the Stock
    Directory's quick filters (so a number always matches the list it opens).
    """
    loaded = pyqtSignal(dict)

    def run(self):
        stats = {}
        try:
            from screen.inventory_view_page import group_by_medicine
            items = []
            table = getattr(airtable_api, "stock_table", None)
            for record in (table.all() if table is not None else []):
                fields = record.fields if hasattr(record, "fields") else record.get("fields", {})
                name = airtable_api.safe_extract(fields.get("Medicine Name"), str).strip()
                if not name:
                    continue
                items.append({
                    "name": name, "category": "", "dosage": "",
                    "qty": airtable_api.safe_extract(fields.get("Current Pills Count"), int),
                    "expiry": airtable_api.safe_extract(fields.get("Expiry Date"), str) or "9999-12-31",
                })
            groups = group_by_medicine(items)
            stats["medicines"] = len(groups)  # same as the directory's "All" list
            stats["expiring"] = sum(1 for g in groups if g["expiring"])
            stats["out"] = sum(1 for g in groups if g["out"])
        except Exception as error:
            print(f"Dashboard stats failed: {error}")
        try:
            # Same source as the Low Stock Report (catalog minimums).
            stats["low"] = len(fetch_low_stock_medicines())
        except Exception as error:
            print(f"Low-stock count failed: {error}")
        self.loaded.emit(stats)


class MedicineSystemApp(QWidget):
    """ Simplified and Highly Readable Main Clinic Application Dashboard """
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Clinic Management System")
        # Comfortable default size for the HDMI monitor (the app opens maximized).
        self.resize(theme.px(1200), theme.px(720))
        # Small enough for an 800x480 Raspberry Pi touchscreen.
        self.setMinimumSize(640, 400)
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

        # Top app bar: section, signed-in user, online status, clock.
        self.app_bar = theme.AppBar("Smart Clinic")
        self.stack.currentChanged.connect(
            lambda index: self.app_bar.set_section(SECTION_NAMES.get(index, "")))
        self.app_bar.set_section(SECTION_NAMES[0])
        # Log Out lives in the app bar so it is visible on every screen.
        self.logout_btn = QPushButton("Log Out")
        theme.style(self.logout_btn, variant="secondary", size="small")
        self.logout_btn.clicked.connect(self.secure_session_logout)
        self.app_bar.add_action(self.logout_btn)
        self.logout_btn.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.app_bar)
        # Scrolls rather than clipping if the window is smaller than a screen needs.
        layout.addWidget(theme.scroll_guard(self.stack), 1)
        self.setLayout(layout)
        # Each screen is sized by itself, not by the largest screen in the app.
        theme.size_stacks_to_current_page(self)

        # Online/offline indicator, refreshed in the background.
        self._connection_checker = None
        self.check_connection()
        self._connection_timer = QTimer(self)
        self._connection_timer.timeout.connect(self.check_connection)
        self._connection_timer.start(30000)
        self._stats_loader = None

    def check_connection(self):
        if self._connection_checker is not None and self._connection_checker.isRunning():
            return
        self._connection_checker = ConnectionChecker(self)
        self._connection_checker.checked.connect(self.app_bar.set_online)
        self._connection_checker.start()

    def refresh_dashboard_stats(self):
        """Reload the stat cards on the Medicine Operations menu (background)."""
        if self._stats_loader is not None and self._stats_loader.isRunning():
            return
        self._stats_loader = StockStatsLoader(self)
        self._stats_loader.loaded.connect(self.show_dashboard_stats)
        self._stats_loader.start()

    def show_dashboard_stats(self, stats):
        for key, card in self.stat_cards.items():
            card.set_value(f"{stats[key]:,}" if key in stats else "–")

    def build_menu_page(self, heading=""):
        """Centred menu column shared by the main menu and the medicine menu.

        Returns (page, column_layout, tiles_grid): menu tiles go in the
        two-column grid; other content can be inserted in the column.
        """
        page, page_layout = theme.make_page()
        column = QWidget()
        column.setFixedWidth(theme.px(900))
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(theme.px(10))

        if heading:
            title = theme.make_label(heading, "title")
            title.setAlignment(Qt.AlignCenter)
            layout.addWidget(title)
            layout.addSpacing(theme.px(6))

        grid = QGridLayout()
        grid.setHorizontalSpacing(theme.px(14))
        grid.setVerticalSpacing(theme.px(12))
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        page_layout.addStretch(1)
        page_layout.addWidget(column, alignment=Qt.AlignHCenter)
        page_layout.addStretch(1)

        # Scroll instead of squeezing the tiles together if the window is short.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.viewport().setProperty("role", "page")
        scroll.viewport().setAttribute(Qt.WA_StyledBackground, True)
        scroll.setWidget(page)
        return scroll, layout, grid

    def add_menu_tile(self, grid, title, description, icon_name, handler,
                      accent=None, accent_soft=None, span=False, large=False):
        tile = theme.MenuTile(title, description, icon_name, accent, accent_soft, large=large)
        tile.clicked.connect(handler)
        index = getattr(grid, "_tile_count", 0)
        if span:
            row = (index + 1) // 2
            grid.addWidget(tile, row, 0, 1, 2)
            grid._tile_count = (row + 1) * 2
        else:
            grid.addWidget(tile, index // 2, index % 2)
            grid._tile_count = index + 1
        return tile

    def build_main_menu_screen(self):
        page, layout, grid = self.build_menu_page("Choose a workspace")

        # Entering the medication system requires one staff sign-in.
        self.add_menu_tile(grid, "Medicine Stock", "Stock, dispensing and reports.",
                           "pill", self.handle_centralized_kiosk_login, large=True)
        self.add_menu_tile(grid, "Patient Kiosk", "Patient check-in and card printing.",
                           "id-card", self.open_patient_kiosk, "#047857", "#D1FAE5", large=True)

        self.stack.addWidget(page)

    def open_patient_kiosk(self):
        self.stack.setCurrentIndex(6)

    def build_medicine_sub_menu(self):
        page, layout, grid = self.build_menu_page()

        # Stock shortcuts: each number opens the list it counts.
        overview = theme.make_label("STOCK  ·  tap a number to open the list", "section-label")
        layout.insertWidget(0, overview)
        stats_row = QHBoxLayout()
        stats_row.setSpacing(theme.px(12))
        self.stat_cards = {
            "medicines": theme.StatCard("All medicines", kind="primary"),
            "expiring": theme.StatCard("Expiry alerts", kind="warning"),
            "low": theme.StatCard("Below minimum", kind="warning"),
            "out": theme.StatCard("Out of stock", kind="danger"),
        }
        self.stat_cards["medicines"].clicked.connect(lambda: self.open_inventory("all"))
        self.stat_cards["expiring"].clicked.connect(lambda: self.open_inventory("expiring"))
        self.stat_cards["expiring"].setToolTip(
            f"Medicines with a batch in stock that has expired or expires within {EXPIRY_WARNING_DAYS} days")
        self.stat_cards["low"].clicked.connect(self.launch_low_stock_report)
        self.stat_cards["low"].setToolTip("Below the minimum set in the Medicines Catalog")
        self.stat_cards["out"].clicked.connect(lambda: self.open_inventory("out"))
        for card in self.stat_cards.values():
            stats_row.addWidget(card)
        layout.insertLayout(1, stats_row)
        layout.insertSpacing(2, theme.px(8))
        layout.insertWidget(3, theme.make_label("ACTIONS", "section-label"))

        # The two everyday jobs, large.
        self.add_menu_tile(grid, "Give Medicine", "Scan a box and dispense pills.",
                           "pill", self.direct_open_dispense, "#047857", "#D1FAE5", large=True)
        self.add_menu_tile(grid, "Add / Restock", "Scan a box to add stock.",
                           "plus-box", self.direct_open_add_medicine, large=True)
        # Manager-only: shown only while a manager is signed in.
        self.manager_portal_btn = self.add_menu_tile(
            grid, "Manager Portal", "Staff accounts and stock disposal.",
            "shield", self.direct_open_manager_portal, "#6D28D9", "#EDE9FE", span=True)
        self.manager_portal_btn.hide()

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
            self.app_bar.set_user(f"{self.authenticated_user_name}  ·  {self.authenticated_user_role.capitalize()}")
        else:
            self.app_bar.set_user(None)
        self.logout_btn.setVisible(self.is_logged_in())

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
        self.refresh_dashboard_stats()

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
        self.open_inventory("all")

    def open_inventory(self, quick_filter="all"):
        """Stock Directory, optionally opened on a quick filter (dashboard shortcuts)."""
        if not self._require_session():
            return
        self.inventory_view_page.search_input.clear()
        self.inventory_view_page.quick_filter = quick_filter
        self.inventory_view_page.refresh_inventory_data()
        self.inventory_view_page.set_quick_filter(quick_filter)
        self.inventory_view_page.internal_stack.setCurrentIndex(0)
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
            self.refresh_dashboard_stats()  # stock may have changed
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