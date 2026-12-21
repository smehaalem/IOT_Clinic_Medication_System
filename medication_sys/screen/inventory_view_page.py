import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QButtonGroup,
    QPushButton, QTableWidget, QTableWidgetItem, QComboBox, QHeaderView, QStackedWidget
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
import airtable_api
import app_theme as theme

# Shared with the Medicine Operations dashboard so the numbers match.
EXPIRY_WARNING_DAYS = 30   # "expiry alert" = in-stock batch expired or expiring within this many days
LOW_STOCK_THRESHOLD = 20   # quantities below this are shown in amber

# Quick filters: key -> button label.
QUICK_FILTERS = (("all", "All"), ("expiring", "Expiry alerts"), ("out", "Out of stock"))


def days_until(expiry):
    """Days from today to an expiry date string (None if it is not a date)."""
    if str(expiry).startswith("9999"):
        return None  # placeholder used when a batch has no expiry date
    try:
        return (datetime.strptime(str(expiry)[:10], "%Y-%m-%d").date() - datetime.now().date()).days
    except ValueError:
        return None


def group_by_medicine(items):
    """Group batch rows into one entry per medicine, with stock and expiry facts."""
    grouped = {}
    for item in items:
        key = str(item["name"]).lower()
        entry = grouped.setdefault(key, {
            "name": item["name"], "category": item["category"], "dosage": item["dosage"],
            "total_qty": 0, "batches": [], "next_expiry": None,
        })
        entry["total_qty"] += item["qty"]
        entry["batches"].append(item)
        if item["qty"] > 0 and days_until(item["expiry"]) is not None:
            if entry["next_expiry"] is None or str(item["expiry"]) < entry["next_expiry"]:
                entry["next_expiry"] = str(item["expiry"])[:10]
    for entry in grouped.values():
        left = days_until(entry["next_expiry"]) if entry["next_expiry"] else None
        entry["expiring"] = left is not None and left <= EXPIRY_WARNING_DAYS
        entry["out"] = entry["total_qty"] <= 0
    return list(grouped.values())


class InventoryViewPage(QWidget):
    """
    Clinic Inventory Browser (directory + batch breakdown).

    The directory opens with every medicine listed and filters instantly as
    the user types or scans a barcode (the search box has focus on open).
    """

    def __init__(self, parent=None, on_back_to_menu=None):
        super().__init__(parent)
        self.on_back_to_menu = on_back_to_menu
        self.all_cached_inventory = []
        self.quick_filter = "all"

        # Internal stack configuration to separate overview and detail screens
        self.internal_stack = QStackedWidget(self)

        self.init_directory_screen()  # Index 0
        self.init_details_screen()  # Index 1

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.internal_stack)

        self.internal_stack.setCurrentIndex(0)

        # 🔥 Trigger immediate database data sync upon workspace initialization
        self.refresh_inventory_data()

    # =====================================================================
    # 🎴 SCREEN 0: Full Width Main Directory Screen (With Scroll & Large Text)
    # =====================================================================
    def init_directory_screen(self):
        page, page_layout = theme.make_page()

        left_card, left_layout = theme.make_card()

        header_layout = QHBoxLayout()
        title, _, _ = theme.make_title_block(
            "Stock Directory", "Tap a medicine to see its batches.")

        back_btn = QPushButton("Back to Menu")
        theme.style(back_btn, variant="secondary")
        back_btn.clicked.connect(self.clear_page)
        back_btn.clicked.connect(self.on_back_to_menu)

        header_layout.addWidget(title, 1)
        header_layout.addWidget(back_btn, 0, Qt.AlignTop)
        left_layout.addLayout(header_layout)

        # One row: search/scan box + what to search in.
        search_row = QHBoxLayout()
        search_row.setSpacing(theme.px(12))

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Scan a barcode or type to filter...")
        theme.add_search_icon(self.search_input)
        self.search_input.textChanged.connect(self.run_live_filter)
        self.search_input.returnPressed.connect(self.handle_search_return)
        search_row.addWidget(self.search_input, stretch=1)

        self.search_type_combo = QComboBox()
        self.search_type_combo.addItems(["All Fields", "Medicine Name", "Category / Use", "Barcode", "Active Ingredient"])
        self.search_type_combo.setMinimumWidth(theme.px(200))
        self.search_type_combo.setToolTip("Which field to search in")
        self.search_type_combo.currentIndexChanged.connect(self.run_live_filter)
        search_row.addWidget(self.search_type_combo)
        left_layout.addLayout(search_row)

        # Quick filters (with live counts); the dashboard numbers open these.
        chips_row = QHBoxLayout()
        chips_row.setSpacing(theme.px(8))
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        self.filter_buttons = {}
        for key, label in QUICK_FILTERS:
            button = QPushButton(label)
            button.setCheckable(True)
            theme.style(button, variant="tab", size="small")
            button.clicked.connect(lambda _checked, k=key: self.set_quick_filter(k))
            self.filter_group.addButton(button)
            self.filter_buttons[key] = button
            chips_row.addWidget(button)
        chips_row.addStretch(1)
        self.result_count = theme.make_label("", "subtitle")
        chips_row.addWidget(self.result_count)
        self.filter_buttons["all"].setChecked(True)
        left_layout.addLayout(chips_row)

        # Full-width directory table with scrolling
        self.master_table = QTableWidget()
        self.master_table.setColumnCount(5)
        self.master_table.setHorizontalHeaderLabels(
            ["Medicine", "Category / Use", "Strength", "Next Expiry", "In Stock"])
        self.master_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.master_table.setEditTriggers(QTableWidget.NoEditTriggers)

        self.master_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.master_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.master_table.setVerticalScrollMode(QTableWidget.ScrollPerPixel)

        master_header = self.master_table.horizontalHeader()
        master_header.setSectionResizeMode(0, QHeaderView.Stretch)
        master_header.setSectionResizeMode(1, QHeaderView.Stretch)
        master_header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        master_header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        master_header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        theme.style_table(self.master_table)

        self.master_table.itemClicked.connect(self.handle_master_row_selection)
        left_layout.addWidget(self.master_table, stretch=1)
        self.empty_state = theme.make_status_label()
        left_layout.addWidget(self.empty_state)
        page_layout.addWidget(left_card, stretch=1)

        self.internal_stack.addWidget(page)

        # The search box doubles as the barcode scanner input: focused and
        # cleared whenever the directory is shown, and stray clicks return
        # focus to it.
        self.scanner_guard = theme.ScannerFocusGuard(page, self.search_input)

    # =====================================================================
    # 🎴 SCREEN 1: Full Width Detailed Batches Breakdown Screen
    # =====================================================================
    def init_details_screen(self):
        page, layout = theme.make_page()

        detail_card, detail_layout = theme.make_card()

        back_to_dir_btn = QPushButton("Back to Directory")
        theme.style(back_to_dir_btn, variant="secondary")
        back_to_dir_btn.clicked.connect(lambda: self.internal_stack.setCurrentIndex(0))

        header_layout, self.detail_title, self.detail_desc = theme.make_header(
            "Batches", " ", left=back_to_dir_btn)
        detail_layout.addLayout(header_layout)

        self.detail_table = QTableWidget()
        self.detail_table.setColumnCount(4)
        self.detail_table.setHorizontalHeaderLabels(["Batch Code", "Expiry Date", "Expires In", "Pills"])
        self.detail_table.setEditTriggers(QTableWidget.NoEditTriggers)

        self.detail_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.detail_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.detail_table.setVerticalScrollMode(QTableWidget.ScrollPerPixel)

        self.detail_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        theme.style_table(self.detail_table)
        detail_layout.addWidget(self.detail_table, stretch=1)

        layout.addWidget(detail_card, stretch=1)
        self.internal_stack.addWidget(page)

    # =====================================================================
    # ⚙️ INTERACTIVE LAYOUT HANDLING LOGIC & MUTATIONS
    # =====================================================================
    def refresh_inventory_data(self):
        """ Downloads latest stock records maps while normalizing lookups cleanly """
        self.master_table.setRowCount(0)
        self.all_cached_inventory = []

        try:
            if not hasattr(airtable_api, 'stock_table') or airtable_api.stock_table is None: return
            records = airtable_api.stock_table.all()

            for r in records:
                fields = r.fields if hasattr(r, 'fields') else r.get('fields', {})

                # 🔥 إصلاح مرن وقوي: جلب القيمة الرقمية للكمية بفحص الأسماء المحتملة في السيرفر لضمان قراءة الجدول كاملاً
                qty_raw = fields.get("Current Pills Count") or fields.get("Quantity") or fields.get("Pills Count") or 0

                # إذا كانت كمية الدواء فارغة أو نصية من صيغ الإدخال الأخرى
                try:
                    qty = int(float(qty_raw))
                except (ValueError, TypeError):
                    qty = 0

                # نعرض الدواء طالما الاسم موجود، حتى لو كانت الكمية صفرية في بعض الدفعات التاريخية لضمان اكتمال السجلات
                if fields.get("Medicine Name"):
                    raw_b = fields.get("Barcode lookup") or fields.get("Barcode", "NO_BARCODE")
                    if isinstance(raw_b, list):
                        clean_b = str(raw_b[0]).strip() if raw_b else "NO_BARCODE"
                    else:
                        clean_b = str(raw_b).strip()

                    # استخراج فئة الاستخدام بدقة ومطابقتها مع الحقل الظاهر في السيرفر
                    category_val = fields.get("Category") or fields.get("Category / Use") or "General Medicine"
                    if isinstance(category_val, list): category_val = category_val[0]

                    self.all_cached_inventory.append({
                        "name": fields.get("Medicine Name", "Unknown"),
                        "barcode": clean_b,
                        "category": category_val,
                        "ingredient": fields.get("Active Ingredient", ""),
                        "dosage": fields.get("Dosage", "N/A"),
                        "qty": qty,
                        "batch": fields.get("A Batch") or fields.get("Batch Number") or "N/A",
                        "expiry": fields.get("Expiry Date", "9999-12-31")
                    })

            self.all_cached_inventory.sort(key=lambda x: str(x['expiry']))

            self.update_filter_counts()
            self.run_live_filter()
        except Exception as e:
            print(f"Error executing inventory matrix refresh: {e}")

    @staticmethod
    def _bold_item(text, colour=None):
        item = QTableWidgetItem(text)
        font = item.font()
        font.setBold(True)
        item.setFont(font)
        if colour:
            item.setForeground(QColor(colour))
        return item

    def update_filter_counts(self):
        """Show how many medicines each quick filter would list."""
        groups = group_by_medicine(self.all_cached_inventory)
        counts = {
            "all": len(groups),
            "expiring": sum(1 for g in groups if g["expiring"]),
            "out": sum(1 for g in groups if g["out"]),
        }
        for key, label in QUICK_FILTERS:
            self.filter_buttons[key].setText(f"{label}  {counts[key]}")

    def set_quick_filter(self, key):
        """Select a quick filter (also used by the dashboard shortcuts)."""
        self.quick_filter = key if key in self.filter_buttons else "all"
        self.filter_buttons[self.quick_filter].setChecked(True)
        self.run_live_filter()

    def show_items_in_grid(self, items_list):
        """One row per medicine (after the text search and the quick filter)."""
        self.master_table.setRowCount(0)

        groups = group_by_medicine(items_list)
        if self.quick_filter == "expiring":
            groups = [g for g in groups if g["expiring"]]
        elif self.quick_filter == "out":
            groups = [g for g in groups if g["out"]]

        for idx, data in enumerate(groups):
            self.master_table.insertRow(idx)

            name_item = QTableWidgetItem(str(data["name"]))
            name_item.setData(Qt.UserRole, data["batches"])

            # Earliest expiry of the batches still in stock.
            if data["next_expiry"]:
                left = days_until(data["next_expiry"])
                if left is not None and left < 0:
                    expiry_item = self._bold_item(f"{data['next_expiry']}  (expired)", theme.C_DANGER)
                elif data["expiring"]:
                    expiry_item = self._bold_item(f"{data['next_expiry']}  ({left} d)", theme.C_WARNING)
                else:
                    expiry_item = QTableWidgetItem(data["next_expiry"])
            else:
                expiry_item = QTableWidgetItem("—")
                expiry_item.setForeground(QColor(theme.C_DISABLED_TEXT))

            # Colour-coded stock level: out of stock / low / fine.
            if data["total_qty"] <= 0:
                qty_colour = theme.C_DANGER
            elif data["total_qty"] < LOW_STOCK_THRESHOLD:
                qty_colour = theme.C_WARNING
            else:
                qty_colour = theme.C_SUCCESS

            self.master_table.setItem(idx, 0, name_item)
            self.master_table.setItem(idx, 1, QTableWidgetItem(str(data["category"])))
            self.master_table.setItem(idx, 2, QTableWidgetItem(str(data["dosage"])))
            self.master_table.setItem(idx, 3, expiry_item)
            self.master_table.setItem(idx, 4, self._bold_item(str(data["total_qty"]), qty_colour))

        count = len(groups)
        self.result_count.setText(f"{count} medicine{'s' if count != 1 else ''}")
        if count:
            theme.clear_status(self.empty_state)
        elif self.search_input.text().strip():
            theme.set_status(self.empty_state, "No medicine matches your search.", "muted")
        elif self.quick_filter != "all":
            theme.set_status(self.empty_state, "Nothing here right now.", "success")
        else:
            theme.set_status(self.empty_state, "No medicines in storage yet.", "muted")

    def handle_master_row_selection(self, item):
        """Open the batch breakdown of the tapped medicine."""
        row = item.row()
        name_cell = self.master_table.item(row, 0)
        batches = name_cell.data(Qt.UserRole)

        if not batches: return

        batches = sorted(batches, key=lambda b: str(b["expiry"]))
        total = sum(b["qty"] for b in batches)
        self.detail_title.setText(str(batches[0]["name"]))
        self.detail_desc.setText(f"{len(batches)} batch{'es' if len(batches) != 1 else ''}  ·  {total} pills in stock")
        self.detail_table.setRowCount(0)

        for idx, b in enumerate(batches):
            self.detail_table.insertRow(idx)
            left = days_until(b["expiry"])
            if left is None:
                left_item = QTableWidgetItem("—")
            elif left < 0:
                left_item = self._bold_item("Expired", theme.C_DANGER)
            elif left <= EXPIRY_WARNING_DAYS:
                left_item = self._bold_item(f"{left} days", theme.C_WARNING)
            else:
                left_item = QTableWidgetItem(f"{left} days")
            qty_colour = theme.C_DANGER if b["qty"] <= 0 else None
            self.detail_table.setItem(idx, 0, QTableWidgetItem(str(b["batch"])))
            self.detail_table.setItem(idx, 1, QTableWidgetItem(str(b["expiry"])))
            self.detail_table.setItem(idx, 2, left_item)
            self.detail_table.setItem(idx, 3, self._bold_item(str(b["qty"]), qty_colour))

        self.internal_stack.setCurrentIndex(1)

    def handle_search_return(self):
        """Enter (or a scanner's trailing Enter): open the medicine if only one matches."""
        if self.master_table.rowCount() == 1:
            self.handle_master_row_selection(self.master_table.item(0, 0))

    def run_live_filter(self):
        """ Filters master stock fields tracking variables cleanly """
        search_text = self.search_input.text().strip().lower()
        search_type = self.search_type_combo.currentText()

        # إذا تم مسح مربع البحث، يعود لعرض القائمة كاملة فوراً
        if not search_text:
            self.show_items_in_grid(self.all_cached_inventory)
            return

        filtered = []
        for med in self.all_cached_inventory:
            val_to_check = ""
            if search_type == "All Fields":
                val_to_check = " ".join(
                    str(med[key]) for key in ("name", "category", "barcode", "ingredient")
                )
            elif search_type == "Medicine Name":
                val_to_check = med["name"]
            elif search_type == "Category / Use":
                val_to_check = med["category"]
            elif search_type == "Barcode":
                val_to_check = med["barcode"]
            elif search_type == "Active Ingredient":
                val_to_check = med["ingredient"]

            if search_text in str(val_to_check).lower():
                filtered.append(med)

        self.show_items_in_grid(filtered)

    def clear_page(self):
        self.search_input.clear()
        self.quick_filter = "all"
        self.filter_buttons["all"].setChecked(True)
        self.master_table.setRowCount(0)
        self.detail_table.setRowCount(0)
        self.refresh_inventory_data()
        self.internal_stack.setCurrentIndex(0)