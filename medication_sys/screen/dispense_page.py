import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QPushButton, QMessageBox, QStackedWidget, QTableWidget,
    QTableWidgetItem, QComboBox, QHeaderView, QCheckBox
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIntValidator, QColor
import airtable_api
import app_theme as theme
from screen.inventory_view_page import days_until


class DispenseMedicationPage(QWidget):
    """
    Medication Dispensing workspace.

    Screen 0 lists every medicine in stock and filters instantly as the user
    types or scans (the search box has focus on open). Screen 1 shows the
    batches and runs the Hybrid FIFO allocation.
    """

    def __init__(self, parent=None, on_back_to_menu=None):
        super().__init__(parent)
        self.on_back_to_menu = on_back_to_menu
        self.user_role = "User"
        self.user_full_name = "System User"
        self.scanned_barcode = ""
        self.loaded_batches = []
        self.all_cached_inventory = []

        self.internal_stack = QStackedWidget(self)

        self.init_scan_screen()  # Index 0
        self.init_selection_screen()  # Index 1

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.internal_stack)

        self.internal_stack.setCurrentIndex(0)

    def set_user_session(self, role, full_name):
        self.user_role = str(role).strip().lower()
        self.user_full_name = str(full_name).strip()
        self.preload_inventory_cache()
        self.run_live_filter()

    def preload_inventory_cache(self):
        """ Pulls inventory and unpacks the Barcode lookup field list structure """
        self.all_cached_inventory = []
        try:
            if not hasattr(airtable_api, 'stock_table') or airtable_api.stock_table is None:
                return
            records = airtable_api.stock_table.all()
            if not records: return

            for r in records:
                fields = r.fields if hasattr(r, 'fields') else r.get('fields', {})
                qty = airtable_api.safe_extract(fields.get("Current Pills Count"), int)
                if qty > 0:
                    raw_b = fields.get("Barcode lookup") or fields.get("Barcode", "")
                    # "" for medicines without a real barcode (e.g. "NO_BARCODE").
                    clean_b = airtable_api.clean_barcode_value(raw_b)

                    self.all_cached_inventory.append({
                        "id": r.id if hasattr(r, 'id') else r.get('id'),
                        "name": airtable_api.safe_extract(fields.get("Medicine Name"), str),
                        "barcode": clean_b,
                        "ingredient": airtable_api.safe_extract(fields.get("Active Ingredient"), str),
                        "dosage": airtable_api.safe_extract(fields.get("Dosage"), str),
                        "qty": qty,
                        "batch": airtable_api.safe_extract(fields.get("A Batch"), str),
                        "expiry": airtable_api.safe_extract(fields.get("Expiry Date"), str),
                    })
                    item = self.all_cached_inventory[-1]
                    left = days_until(item["expiry"])
                    item["expired"] = left is not None and left < 0
        except Exception as e:
            print(f"⚠️ Stock cache bypass log: {e}")

    # =====================================================================
    # 🎴 SCREEN 0: Live Search & Scanner Entry Layout (Large Readable Text)
    # =====================================================================
    def init_scan_screen(self):
        page, page_layout = theme.make_page()

        left_card, left_layout = theme.make_card()

        header_layout = QHBoxLayout()
        title, _, _ = theme.make_title_block(
            "Dispense Medication", "Scan a box or pick a medicine to give.",
            "pill", "#047857", "#D1FAE5")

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
        self.search_input.returnPressed.connect(self.handle_scanner_return_pressed)
        search_row.addWidget(self.search_input, stretch=1)

        self.search_type_combo = QComboBox()
        self.search_type_combo.addItems(["All Fields", "Barcode", "Medicine Name", "Active Ingredient", "Batch ID"])
        self.search_type_combo.setMinimumWidth(theme.px(200))
        self.search_type_combo.setToolTip("Which field to search in")
        self.search_type_combo.currentIndexChanged.connect(self.run_live_filter)
        search_row.addWidget(self.search_type_combo)
        left_layout.addLayout(search_row)

        # Inline messages (no popups: a popup would steal the scanner focus).
        self.scan_status = theme.make_status_label()
        left_layout.addWidget(self.scan_status)

        self.live_matches_list = QTableWidget()
        self.live_matches_list.setColumnCount(3)
        self.live_matches_list.setHorizontalHeaderLabels(["Medication Name", "Strength", "Barcode"])
        self.live_matches_list.setSelectionBehavior(QTableWidget.SelectRows)
        self.live_matches_list.setEditTriggers(QTableWidget.NoEditTriggers)

        self.live_matches_list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.live_matches_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.live_matches_list.setVerticalScrollMode(QTableWidget.ScrollPerPixel)

        self.live_matches_list.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        theme.style_table(self.live_matches_list)
        self.live_matches_list.itemClicked.connect(self.handle_table_row_selection)
        left_layout.addWidget(self.live_matches_list, stretch=1)

        page_layout.addWidget(left_card, stretch=1)
        self.internal_stack.addWidget(page)

        # The search box doubles as the barcode scanner input: focused and
        # cleared whenever this screen is shown; stray clicks return to it.
        self.scanner_guard = theme.ScannerFocusGuard(page, self.search_input)

    # =====================================================================
    # 🎴 SCREEN 1: Grid Table Selection Board (Large Readable Text)
    # =====================================================================
    def init_selection_screen(self):
        page, page_layout = theme.make_page()

        # Navigation in the header so it is always visible.
        another_btn = QPushButton("Back to Search")
        theme.style(another_btn, variant="secondary")
        another_btn.clicked.connect(lambda: self.internal_stack.setCurrentIndex(0))

        finish_btn = QPushButton("Done && Close")
        theme.style(finish_btn)
        finish_btn.clicked.connect(self.clear_page)
        finish_btn.clicked.connect(self.on_back_to_menu)

        header, self.med_name_title, self.total_stock_lbl = theme.make_header(
            "Medicine Name: Loading...", "Total Inventory Count: --",
            left=another_btn, right=(finish_btn,)
        )
        self.med_name_title.setWordWrap(True)
        page_layout.addLayout(header)

        form_card, form_layout = theme.make_card()

        # Result of the last dispense, shown in place of a popup.
        self.dispense_status = theme.make_status_label()
        form_layout.addWidget(self.dispense_status)

        self.batch_table = QTableWidget()
        self.batch_table.setColumnCount(5)
        self.batch_table.setHorizontalHeaderLabels(["Select", "Batch ID", "Expiry Date", "Stock Qty", "Status"])
        self.batch_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.batch_table.setEditTriggers(QTableWidget.NoEditTriggers)

        self.batch_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.batch_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.batch_table.setVerticalScrollMode(QTableWidget.ScrollPerPixel)

        self.batch_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        theme.style_table(self.batch_table)
        form_layout.addWidget(self.batch_table, stretch=1)

        form_layout.addWidget(theme.make_label("Required Pills / Dosage Count", "field-label"))
        qty_row = QHBoxLayout()
        qty_row.setSpacing(theme.px(12))
        self.quantity_input = QLineEdit()
        self.quantity_input.setPlaceholderText("Type pill count to dispense...")
        # Whole numbers only (1 - 99999).
        self.quantity_input.setValidator(QIntValidator(1, 99999, self.quantity_input))
        self.quantity_input.returnPressed.connect(self.execute_smart_dispense)
        qty_row.addWidget(self.quantity_input, stretch=1)

        self.dispense_btn = QPushButton("Confirm && Run FIFO Allocation")
        theme.style(self.dispense_btn, variant="success")
        self.dispense_btn.clicked.connect(self.execute_smart_dispense)
        qty_row.addWidget(self.dispense_btn)
        form_layout.addLayout(qty_row)

        page_layout.addWidget(form_card, stretch=1)
        self.internal_stack.addWidget(page)

    # =====================================================================
    # ⚙️ INTERACTIVE INTERFACE LOGIC & DATA PARSING
    # =====================================================================
    def run_live_filter(self):
        """ Fully optimized filter matching text against sanitized real barcodes using lookup structures """
        search_text = self.search_input.text().strip().lower()
        search_type = self.search_type_combo.currentText()
        self.live_matches_list.setRowCount(0)

        if not self.all_cached_inventory: return

        matched_items = []
        for med in self.all_cached_inventory:
            # A medicine is listed only while it has stock that is not expired.
            if med.get("expired"):
                continue
            if not search_text:
                # Empty search box: list every medicine in stock.
                matched_items.append(med)
                continue
            val_to_check = ""
            if search_type == "All Fields":
                val_to_check = " ".join(
                    str(med[key]) for key in ("name", "barcode", "ingredient", "batch")
                )
            elif search_type == "Medicine Name":
                val_to_check = med["name"]
            elif search_type == "Barcode":
                val_to_check = med["barcode"]
            elif search_type == "Active Ingredient":
                val_to_check = med["ingredient"]
            elif search_type == "Batch ID":
                val_to_check = med["batch"]

            val_to_check = str(val_to_check).lower()
            if search_text in val_to_check:
                matched_items.append(med)

        seen_barcodes = set()
        row_idx = 0
        for med in matched_items:
            clean_b = med['barcode']

            if isinstance(clean_b, dict):
                clean_b = clean_b.get('text', '')
            elif str(clean_b).startswith("{'text':"):
                try:
                    import ast
                    parsed_dict = ast.literal_eval(str(clean_b))
                    clean_b = parsed_dict.get('text', clean_b)
                except Exception:
                    pass

            # One row per product: by barcode, or by name for medicines
            # without a barcode (so they are not merged into a single row).
            row_key = str(clean_b) if clean_b else "name:" + med["name"].strip().lower()
            if row_key not in seen_barcodes:
                seen_barcodes.add(row_key)
                self.live_matches_list.insertRow(row_idx)

                name_item = QTableWidgetItem(med["name"])
                dosage_item = QTableWidgetItem(med["dosage"])
                barcode_item = QTableWidgetItem(str(clean_b) if clean_b else "No barcode")
                if not clean_b:
                    barcode_item.setForeground(QColor(theme.C_DISABLED_TEXT))

                name_item.setData(Qt.UserRole, {"barcode": clean_b, "name": med["name"]})

                self.live_matches_list.setItem(row_idx, 0, name_item)
                self.live_matches_list.setItem(row_idx, 1, dosage_item)
                self.live_matches_list.setItem(row_idx, 2, barcode_item)
                row_idx += 1

    def handle_scanner_return_pressed(self):
        text = self.search_input.text().strip()
        if not text:
            return
        theme.clear_status(self.scan_status)
        same_barcode = [m for m in self.all_cached_inventory if m["barcode"] == text]
        # A scanned barcode that exists in stock opens that product directly...
        if any(not m.get("expired") for m in same_barcode):
            self.process_barcode_routing(explicit_barcode=text)
            return
        # ...unless every box of it is expired.
        if same_barcode:
            self.show_all_expired(same_barcode[0]["name"] or text)
            self.search_input.clear()
            return
        if self.live_matches_list.rowCount() > 0:
            target = self.live_matches_list.item(0, 0).data(Qt.UserRole) or {}
            self.process_barcode_routing(explicit_barcode=target.get("barcode"),
                                         medicine_name=target.get("name"))
        else:
            # Not in the cached list: still ask Airtable for this barcode.
            self.process_barcode_routing(explicit_barcode=text)

    def handle_table_row_selection(self, item):
        row = item.row()
        name_item = self.live_matches_list.item(row, 0)
        target = name_item.data(Qt.UserRole) or {}
        if target.get("barcode") or target.get("name"):
            self.process_barcode_routing(explicit_barcode=target.get("barcode"),
                                         medicine_name=target.get("name"))

    def process_barcode_routing(self, explicit_barcode=None, medicine_name=None):
        """
        Load the batches for one product. Products with a real barcode are
        looked up by barcode; products without one by medicine name (from the
        cached stock), so batches of different barcode-less medicines are
        never mixed.
        """
        barcode = str(explicit_barcode or "").strip()
        if not barcode and not medicine_name: return

        self.scanned_barcode = barcode or "NO_BARCODE"
        self.batch_table.setRowCount(0)

        try:
            self.loaded_batches = airtable_api.find_all_batches_by_barcode(barcode) if barcode else []

            if not self.loaded_batches and self.all_cached_inventory:
                wanted_name = str(medicine_name or "").strip().lower()
                for item in self.all_cached_inventory:
                    matches = (item['barcode'] == barcode) if barcode else \
                        (not item['barcode'] and item['name'].strip().lower() == wanted_name)
                    if matches:
                        self.loaded_batches.append({
                            "id": item["id"],
                            "medicine_name": item["name"],
                            "expiry_date": item["expiry"],
                            "current_quantity": item["qty"],
                            "batch_number": item["batch"]
                        })

            if not self.loaded_batches:
                theme.set_status(self.scan_status,
                                 f"No medicine in stock matches: {barcode or medicine_name}", "error")
                self.search_input.clear()
                return
            if all(self.is_expired(b) for b in self.loaded_batches):
                self.show_all_expired(self.loaded_batches[0]["medicine_name"])
                self.loaded_batches = []
                self.search_input.clear()
                return
            theme.clear_status(self.scan_status)
            theme.clear_status(self.dispense_status)
            self.loaded_batches.sort(key=lambda b: str(b["expiry_date"]))
            self.med_name_title.setText(str(self.loaded_batches[0]['medicine_name']))
            self.render_batches()

            self.internal_stack.setCurrentIndex(1)
            self.quantity_input.clear()
            self.quantity_input.setFocus(Qt.OtherFocusReason)

        except Exception as e:
            print(f"Error packing selection grid tables: {e}")

    def show_all_expired(self, name):
        theme.set_status(self.scan_status,
                         f"All stock of {name} is expired and cannot be dispensed.", "error")

    @staticmethod
    def is_expired(batch):
        """True when the batch's expiry date is before today (never dispensable)."""
        left = days_until(batch.get("expiry_date"))
        return left is not None and left < 0

    def render_batches(self):
        """(Re)draw the batch table and totals from self.loaded_batches."""
        self.batch_table.setRowCount(0)

        usable = [b for b in self.loaded_batches if not self.is_expired(b)]
        expired = [b for b in self.loaded_batches if self.is_expired(b)]
        usable_pills = sum(int(b['current_quantity']) for b in usable)
        expired_pills = sum(int(b['current_quantity']) for b in expired)

        summary = f"{usable_pills} pills available in {len(usable)} batch(es)."
        if expired:
            summary += (f" {expired_pills} expired pill(s) in {len(expired)} batch(es) "
                        "are blocked and cannot be dispensed.")
        if usable:
            summary += " Tick batches to choose them yourself, or leave all unticked for automatic FIFO."
        else:
            summary = "No usable stock left: " + summary
        self.total_stock_lbl.setText(summary)
        # Nothing to dispense once only expired boxes are left.
        self.quantity_input.setEnabled(bool(usable))
        self.dispense_btn.setEnabled(bool(usable))

        first_usable_shown = False
        # Usable batches first (in FIFO order) so they are always visible;
        # expired ones go to the bottom for reference only.
        for idx, b in enumerate(usable + expired):
            self.batch_table.insertRow(idx)
            expired_batch = self.is_expired(b)

            chk_widget = QWidget()
            chk_layout = QHBoxLayout(chk_widget)
            chk_layout.setContentsMargins(0, 0, 0, 0)
            chk_layout.setAlignment(Qt.AlignCenter)
            chk = QCheckBox()
            # Expired batches cannot be selected at all.
            chk.setEnabled(not expired_batch)
            if expired_batch:
                chk.setToolTip("Expired - cannot be dispensed")
            chk_layout.addWidget(chk)
            self.batch_table.setCellWidget(idx, 0, chk_widget)

            batch_item = QTableWidgetItem(str(b['batch_number']))
            expiry_item = QTableWidgetItem(str(b['expiry_date']))
            qty_item = QTableWidgetItem(str(b['current_quantity']))
            no_expiry = days_until(b.get('expiry_date')) is None
            if expired_batch:
                status_text, status_colour = "Expired", theme.C_DANGER
            elif no_expiry:
                # Unknown expiry: allowed, but staff must check the box itself.
                status_text, status_colour = "No expiry date - check box", theme.C_WARNING
                raw_expiry = str(b.get('expiry_date') or '').strip()
                if not raw_expiry or raw_expiry.startswith("9999"):
                    expiry_item.setText("-")
            elif not first_usable_shown:
                status_text, status_colour = "Expires first", theme.C_WARNING
                first_usable_shown = True
            else:
                status_text, status_colour = "In stock", theme.C_SUCCESS
            status_item = QTableWidgetItem(status_text)
            status_font = status_item.font()
            status_font.setBold(True)
            status_item.setFont(status_font)
            status_item.setForeground(QColor(status_colour))

            if expired_batch:
                for item in (batch_item, expiry_item, qty_item):
                    item.setForeground(QColor(theme.C_DISABLED_TEXT))

            batch_item.setData(Qt.UserRole, b)

            self.batch_table.setItem(idx, 1, batch_item)
            self.batch_table.setItem(idx, 2, expiry_item)
            self.batch_table.setItem(idx, 3, qty_item)
            self.batch_table.setItem(idx, 4, status_item)

    # =====================================================================
    # 🧠 HYBRID FIFO ALLOCATION ENGINE
    # =====================================================================
    def execute_smart_dispense(self):
        theme.clear_status(self.dispense_status)
        qty_str = self.quantity_input.text().strip()
        if not qty_str or not qty_str.isdigit() or int(qty_str) <= 0:
            theme.set_status(self.dispense_status, "Enter how many pills to give (1 or more).", "error")
            self.quantity_input.setFocus(Qt.OtherFocusReason)
            return

        try:
            requested_qty = int(qty_str)

            selected_batches = []
            for row in range(self.batch_table.rowCount()):
                chk_widget = self.batch_table.cellWidget(row, 0)
                if chk_widget:
                    chk = chk_widget.findChild(QCheckBox)
                    if chk and chk.isChecked():
                        batch_data = self.batch_table.item(row, 1).data(Qt.UserRole)
                        selected_batches.append(batch_data)

            is_explicit_mode = len(selected_batches) > 0

            # Hard safety rule: expired stock is never dispensed.
            expired_selected = [b for b in selected_batches if self.is_expired(b)]
            if expired_selected:
                QMessageBox.critical(
                    self, "Expired Medicine",
                    "These batches are expired and cannot be dispensed:\n\n"
                    + "\n".join(f"• Batch {b['batch_number']} (expired {b['expiry_date']})"
                                for b in expired_selected))
                return

            source = selected_batches if is_explicit_mode else self.loaded_batches
            pool_to_calculate = [b for b in source if not self.is_expired(b)]
            if not pool_to_calculate:
                QMessageBox.critical(self, "Expired Medicine",
                                     "All stock of this medicine is expired. Nothing can be dispensed.")
                return

            total_available_in_pool = sum(int(b["current_quantity"]) for b in pool_to_calculate)
            if requested_qty > total_available_in_pool:
                where = "in the ticked boxes" if is_explicit_mode else "in non-expired stock"
                QMessageBox.critical(self, "Insufficient Stock Count",
                                     f"Requested {requested_qty} pills, but only {total_available_in_pool} "
                                     f"are available {where}.")
                return

            pool_to_calculate.sort(key=lambda x: x["expiry_date"])

            remaining_to_deduct = requested_qty
            allocation_report = []
            execution_plan = []

            for batch in pool_to_calculate:
                if remaining_to_deduct <= 0: break
                current_qty = int(batch["current_quantity"])
                if current_qty <= 0: continue

                if current_qty >= remaining_to_deduct:
                    pills_to_draw = remaining_to_deduct
                    remaining_to_deduct = 0
                else:
                    pills_to_draw = current_qty
                    remaining_to_deduct -= current_qty

                allocation_report.append(f"• Expiry [ {batch['expiry_date']} ] : Take exactly {pills_to_draw} pills.")
                execution_plan.append({"id": batch["id"], "old_qty": current_qty, "drawn": pills_to_draw})

            report_msg = "Medication Allocation Draw Strategy:\n\n" + "\n".join(allocation_report)
            confirm = QMessageBox.question(self, "Confirm Secure Allocation Draw",
                                           report_msg + "\n\nDo you authorize this cloud inventory deduction?",
                                           QMessageBox.Yes | QMessageBox.No)
            if confirm != QMessageBox.Yes: return

            new_counts = {}
            for plan in execution_plan:
                new_qty = plan["old_qty"] - plan["drawn"]
                airtable_api.update_medication_quantity(plan["id"], new_qty)
                new_counts[plan["id"]] = new_qty

            log_note = "Explicit Batch Multi-Select Draw" if is_explicit_mode else "Full-pool Automatic FIFO Draw"
            airtable_api.log_transaction("DISPENSE", self.scanned_barcode, self.user_full_name, requested_qty, log_note)

            # Show the new counts right here (e.g. 90 -> 60) instead of leaving
            # the page. Empty batches drop out of the list.
            for batch in self.loaded_batches:
                if batch["id"] in new_counts:
                    batch["current_quantity"] = new_counts[batch["id"]]
            self.loaded_batches = [b for b in self.loaded_batches if int(b["current_quantity"]) > 0]
            for med in self.all_cached_inventory:
                if med["id"] in new_counts:
                    med["qty"] = new_counts[med["id"]]
            self.all_cached_inventory = [m for m in self.all_cached_inventory if m["qty"] > 0]

            self.quantity_input.clear()
            if self.loaded_batches:
                self.render_batches()
            else:
                self.batch_table.setRowCount(0)
                self.total_stock_lbl.setText("No stock left for this medicine.")

            changes = ", ".join(
                f"batch {b['batch_number']}: {p['old_qty']} → {p['old_qty'] - p['drawn']}"
                for p in execution_plan for b in pool_to_calculate if b["id"] == p["id"])
            theme.set_status(self.dispense_status,
                             f"✓ Dispensed {requested_qty} pills ({changes}).", "success")
            self.quantity_input.setFocus(Qt.OtherFocusReason)

        except ValueError:
            QMessageBox.warning(self, "Data Type Error", "Please enter a valid integer for required count.")

    def clear_page(self):
        theme.clear_status(self.scan_status)
        theme.clear_status(self.dispense_status)
        self.search_input.clear()
        self.quantity_input.clear()
        self.batch_table.setRowCount(0)
        self.scanned_barcode = ""
        self.loaded_batches = []
        self.internal_stack.setCurrentIndex(0)
        # Back to the full list of medicines in stock.
        self.run_live_filter()