import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QPushButton, QMessageBox, QStackedWidget, QDateEdit, QSpinBox,
    QDialog, QListWidget, QListWidgetItem, QComboBox, QTableWidget,
    QTableWidgetItem, QHeaderView
)

from PyQt5.QtCore import Qt, QDate
import airtable_api
import app_theme as theme


class BatchSelectionDialog(QDialog):
    """ نافذة منبثقة ذكية تخير المستخدم بين تعديل دفعة قديمة أو إضافة دفعة جديدة """

    def __init__(self, batches, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Product Batches Detected")
        theme.prepare_dialog(self)
        self.setMinimumWidth(theme.px(620))
        self.selected_batch = None
        self.action_type = None  # "edit" or "new"

        layout = QVBoxLayout(self)
        layout.setSpacing(theme.px(12))
        layout.setContentsMargins(theme.px(24), theme.px(20), theme.px(24), theme.px(20))

        layout.addWidget(theme.make_label("Multiple Batches Found", "title"))
        layout.addWidget(theme.make_label(
            "This medicine already has batches in stock. Tap a batch and press Edit "
            "(or double-tap it), or create a new batch.",
            "subtitle", word_wrap=True
        ))

        self.list_widget = QListWidget()
        self.list_widget.setMinimumHeight(theme.px(180))
        self.list_widget.itemDoubleClicked.connect(lambda _item: self.on_edit_clicked())

        for b in batches:
            item_text = f"Batch: {b['batch_number']}   |   Exp: {b['expiry_date']}   |   {b['current_quantity']} pills"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, b)
            self.list_widget.addItem(item)
        layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(theme.px(12))

        cancel_btn = QPushButton("Cancel")
        theme.style(cancel_btn, variant="secondary")
        cancel_btn.clicked.connect(self.reject)

        edit_btn = QPushButton("Edit Selected")
        theme.style(edit_btn, variant="secondary")
        edit_btn.clicked.connect(self.on_edit_clicked)

        new_batch_btn = QPushButton("Create New Batch")
        theme.style(new_batch_btn, variant="success")
        new_batch_btn.clicked.connect(self.on_new_clicked)

        btn_layout.addWidget(cancel_btn)
        btn_layout.addWidget(edit_btn)
        btn_layout.addWidget(new_batch_btn)
        layout.addLayout(btn_layout)

    def on_edit_clicked(self):
        current_item = self.list_widget.currentItem()
        if not current_item:
            QMessageBox.warning(self, "Selection Required", "Please select a batch from the list to edit.")
            return
        self.selected_batch = current_item.data(Qt.UserRole)
        self.action_type = "edit"
        self.accept()

    def on_new_clicked(self):
        self.action_type = "new"
        self.accept()


class MedicationManagementPage(QWidget):
    """
    Restock controller supporting BOTH barcode scanning and medicine-name verification.

    The scan page lists the medicines already in stock and filters them as
    the user types or scans; the input has focus whenever the page opens.
    """

    def __init__(self, parent=None, on_back_to_menu=None):
        super().__init__(parent)
        self.on_back_to_menu = on_back_to_menu
        self.current_user_record_id = None
        self.existing_record_id = None
        self.known_medicines = []

        self.internal_stack = QStackedWidget(self)

        self.init_scan_page()  # Index 0
        self.init_form_page()  # Index 1

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.internal_stack)

        self.internal_stack.setCurrentIndex(0)

    def set_current_user(self, user_record_id):
        self.current_user_record_id = user_record_id

    def init_scan_page(self):
        page, page_layout = theme.make_page()

        left_card, left_layout = theme.make_card()

        header_layout = QHBoxLayout()
        title, _, _ = theme.make_title_block(
            "Add / Restock Medicine", "Scan a barcode, search by name, or tap a medicine below.",
            "plus-box")

        back_btn = QPushButton("Back to Menu")
        theme.style(back_btn, variant="secondary")
        back_btn.clicked.connect(lambda: self.clear_all_fields(refresh=False))
        back_btn.clicked.connect(self.on_back_to_menu)
        header_layout.addWidget(title, 1)
        header_layout.addWidget(back_btn, 0, Qt.AlignTop)
        left_layout.addLayout(header_layout)

        # Verification type: barcode or medicine name (for products without a barcode)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(theme.px(12))
        mode_row.addWidget(theme.make_label("Verification Method", "field-label"))
        self.verification_mode_combo = QComboBox()
        self.verification_mode_combo.addItems(["Search by Barcode", "Search by Medicine Name"])
        self.verification_mode_combo.currentIndexChanged.connect(self.update_scan_placeholder)
        mode_row.addWidget(self.verification_mode_combo, stretch=1)
        left_layout.addLayout(mode_row)

        self.input_label = theme.make_label("Scan Product Barcode Identity:", "field-label")
        left_layout.addWidget(self.input_label)

        input_row = QHBoxLayout()
        input_row.setSpacing(theme.px(12))
        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("Scan barcode or enter digits manually...")
        theme.add_search_icon(self.barcode_input, "scan")
        self.barcode_input.returnPressed.connect(self.check_input_source)
        self.barcode_input.textChanged.connect(self.filter_known_medicines)
        input_row.addWidget(self.barcode_input, stretch=1)

        search_btn = QPushButton("Verify Cloud && Smart Fill")
        theme.style(search_btn)
        search_btn.clicked.connect(self.check_input_source)
        input_row.addWidget(search_btn)
        left_layout.addLayout(input_row)

        # Medicines already in stock, filtered live by the input above.
        self.known_table = QTableWidget(0, 3)
        self.known_table.setHorizontalHeaderLabels(["Medicine Name", "Strength", "Barcode"])
        self.known_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.known_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.known_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.known_table.setVerticalScrollMode(QTableWidget.ScrollPerPixel)
        self.known_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        theme.style_table(self.known_table)
        self.known_table.itemClicked.connect(self.handle_known_medicine_selected)
        left_layout.addWidget(self.known_table, stretch=1)

        page_layout.addWidget(left_card, stretch=1)
        self.internal_stack.addWidget(page)

        # The barcode box doubles as the scanner input: focused and cleared
        # whenever this page is shown; stray clicks return focus to it.
        self.scanner_guard = theme.ScannerFocusGuard(page, self.barcode_input)

    def refresh_known_medicines(self):
        """Load one row per product currently in the stock table."""
        self.known_medicines = []
        try:
            if getattr(airtable_api, 'stock_table', None) is None:
                return
            seen = {}
            for r in airtable_api.stock_table.all():
                fields = r.fields if hasattr(r, 'fields') else r.get('fields', {})
                name = airtable_api.safe_extract(fields.get("Medicine Name"), str)
                if not name:
                    continue
                barcode = airtable_api.clean_barcode_value(
                    fields.get("Barcode lookup") or fields.get("Barcode"))
                key = barcode or "name:" + name.strip().lower()
                details = {
                    "name": name,
                    "barcode": barcode,
                    "dosage": airtable_api.safe_extract(fields.get("Dosage"), str),
                    "category": airtable_api.safe_extract(
                        fields.get("Category") or fields.get("A Category"), str),
                    "ingredient": airtable_api.safe_extract(fields.get("Active Ingredient"), str),
                }
                if key in seen:
                    # Fill any detail the first record was missing.
                    existing = seen[key]
                    for field_name, value in details.items():
                        if value and not existing.get(field_name):
                            existing[field_name] = value
                    continue
                seen[key] = details
                self.known_medicines.append(details)
            self.known_medicines.sort(key=lambda m: m["name"].lower())
        except Exception as e:
            print(f"Error loading known medicines: {e}")
        finally:
            self.filter_known_medicines()

    def filter_known_medicines(self):
        query = self.barcode_input.text().strip().lower()
        self.known_table.setRowCount(0)
        for med in self.known_medicines:
            if query and query not in med["name"].lower() and query not in med["barcode"].lower():
                continue
            row = self.known_table.rowCount()
            self.known_table.insertRow(row)
            name_item = QTableWidgetItem(med["name"])
            name_item.setData(Qt.UserRole, med)
            self.known_table.setItem(row, 0, name_item)
            self.known_table.setItem(row, 1, QTableWidgetItem(med["dosage"]))
            self.known_table.setItem(row, 2, QTableWidgetItem(med["barcode"] or "No barcode"))

    def handle_known_medicine_selected(self, item):
        med = self.known_table.item(item.row(), 0).data(Qt.UserRole)
        if not med:
            return
        # Tapping a known medicine means "restock it": open the new-batch
        # form directly with the fixed product details filled and locked.
        if med["barcode"]:
            self.verification_mode_combo.setCurrentIndex(0)
            self.barcode_input.setText(med["barcode"])
        else:
            self.verification_mode_combo.setCurrentIndex(1)
            self.barcode_input.setText(med["name"])
        self.open_restock_form(med)

    def find_known_medicine(self, barcode="", name=""):
        """Product details from the loaded list, by barcode or (no barcode) by name."""
        barcode = str(barcode or "").strip()
        wanted = str(name or "").strip().lower()
        for med in self.known_medicines:
            if barcode and med["barcode"] == barcode:
                return med
            if not barcode and wanted and med["name"].strip().lower() == wanted:
                return med
        return None

    def open_restock_form(self, med):
        """
        New batch of an existing medicine: name, barcode, category, ingredient
        and strength are copied and locked; only batch number, expiry date and
        pill count are entered.
        """
        self.existing_record_id = None
        for widget, value in (
            (self.name_input, med.get("name", "")),
            (self.barcode_display, med.get("barcode") or "No barcode"),
            (self.category_input, med.get("category", "")),
            (self.ingredient_input, med.get("ingredient", "")),
            (self.dosage_input, med.get("dosage", "")),
        ):
            widget.setText(str(value or ""))
            widget.setEnabled(False)

        self.batch_input.clear()
        self.batch_input.setEnabled(True)
        self.expiry_input.setDate(QDate.currentDate())
        self.quantity_input.setValue(1)

        self.form_title.setText(f"Restock: {med.get('name', '')}  (enter batch, expiry and pills)")
        self.submit_med_btn.setText("Add New Batch to Stock")
        self.internal_stack.setCurrentIndex(1)
        self.focus_field(self.batch_input)

    def update_scan_placeholder(self):
        """ يغير التعليمات والنصوص بناءً على خيار المستخدم (اسم أو باركود) """
        if self.verification_mode_combo.currentIndex() == 0:
            self.input_label.setText("Scan Product Barcode Identity:")
            self.barcode_input.setPlaceholderText("Scan barcode or enter digits manually...")
        else:
            self.input_label.setText("Enter Medicine Name:")
            self.barcode_input.setPlaceholderText("Type medication name (e.g., Paracetamol)...")

    def init_form_page(self):
        page, page_layout = theme.make_page()

        # Navigation in the header so it is always visible.
        cancel_btn = QPushButton("Cancel && Go Back")
        theme.style(cancel_btn, variant="secondary")
        cancel_btn.clicked.connect(lambda: self.internal_stack.setCurrentIndex(0))

        header, self.form_title, _ = theme.make_header(
            "Register New Medication Stock", left=cancel_btn
        )
        page_layout.addLayout(header)

        form_card, form_layout = theme.make_card()

        self.name_input = QLineEdit()
        self.category_input = QLineEdit()
        self.ingredient_input = QLineEdit()
        self.dosage_input = QLineEdit()
        self.batch_input = QLineEdit()
        self.batch_input.setPlaceholderText("Batch number printed on the box")
        # Shown for reference; the barcode itself comes from the scan/search box.
        self.barcode_display = QLineEdit()
        self.barcode_display.setReadOnly(True)

        self.expiry_input = QDateEdit()
        self.expiry_input.setCalendarPopup(True)
        self.expiry_input.setDate(QDate.currentDate())

        self.quantity_input = QSpinBox()
        self.quantity_input.setRange(1, 5000)

        # Two columns so the whole form fits without scrolling.
        fields_grid, _ = theme.form_grid([
            ("Medicine Name", self.name_input),
            ("Barcode", self.barcode_display),
            ("Category", self.category_input),
            ("Active Pharmaceutical Ingredient", self.ingredient_input),
            ("Dosage Strength (mg/ml)", self.dosage_input),
            ("Batch Number / Serial", self.batch_input),
            ("Product Expiry Date", self.expiry_input),
            ("Pills Count (Quantity)", self.quantity_input),
        ])
        form_layout.addLayout(fields_grid)
        self.batch_input.returnPressed.connect(lambda: self.focus_field(self.expiry_input))
        form_layout.addStretch()

        self.submit_med_btn = QPushButton("Commit New Stock to Cloud")
        theme.style(self.submit_med_btn, variant="success")
        self.submit_med_btn.clicked.connect(self.save_medication)
        form_layout.addWidget(self.submit_med_btn)

        page_layout.addWidget(form_card, stretch=1)
        self.internal_stack.addWidget(page)

    @staticmethod
    def focus_field(widget):
        widget.setFocus(Qt.OtherFocusReason)
        if isinstance(widget, QSpinBox):
            widget.selectAll()

    def check_input_source(self):
        """ يوجه عملية الفحص إما عن طريق الباركود أو عن طريق اسم الدواء الصريح """
        search_val = self.barcode_input.text().strip()
        if not search_val:
            QMessageBox.warning(self, "Error", "Please enter search information first.")
            return

        # إذا اخترنا البحث بالباركود
        if self.verification_mode_combo.currentIndex() == 0:
            self.check_barcode(explicit_barcode=search_val)
        else:
            # إذا اخترنا البحث باسم الدواء لعدم وجود غلاف باركود
            self.check_by_medicine_name(med_name=search_val)

    def _details_for_new_batch(self, batch):
        """Product details for a new batch, from the list or the batch's record."""
        barcode = self.barcode_input.text().strip() if self.verification_mode_combo.currentIndex() == 0 else ""
        known = self.find_known_medicine(barcode, batch.get("medicine_name", ""))
        if known:
            return known
        fields = {}
        try:
            record = airtable_api.stock_table.get(batch["id"]) or {}
            fields = record.get("fields", {}) if isinstance(record, dict) else dict(record.fields or {})
        except Exception as e:
            print(f"Could not read batch details: {e}")
        return {
            "name": airtable_api.safe_extract(fields.get("Medicine Name") or batch.get("medicine_name"), str),
            "barcode": barcode,
            "category": airtable_api.safe_extract(fields.get("Category") or fields.get("A Category"), str),
            "ingredient": airtable_api.safe_extract(fields.get("Active Ingredient"), str),
            "dosage": airtable_api.safe_extract(fields.get("Dosage"), str),
        }

    def check_by_medicine_name(self, med_name):
        """ فحص ذكي في Airtable عن طريق اسم الدواء وملء البيانات تلقائياً """
        try:
            formula = f"LOWER({{Medicine Name}}) = LOWER('{med_name}')"
            records = airtable_api.stock_table.all(formula=formula)

            # تفريغ البيانات القديمة المجهزة كـ Fallback
            existing_batches = []
            for r in records:
                fields = r.fields if hasattr(r, 'fields') else r.get('fields', {})
                existing_batches.append({
                    "id": r.id if hasattr(r, 'id') else r.get('id'),
                    "medicine_name": fields.get("Medicine Name", "Unknown"),
                    "expiry_date": fields.get("Expiry Date", ""),
                    "current_quantity": fields.get("Current Pills Count", 0),
                    "batch_number": fields.get("A Batch", "N/A")
                })

            if existing_batches:
                dialog = BatchSelectionDialog(existing_batches, self)
                if dialog.exec_() == QDialog.Accepted:
                    if dialog.action_type == "edit":
                        selected = dialog.selected_batch
                        self.existing_record_id = selected["id"]

                        record = airtable_api.stock_table.get(self.existing_record_id)
                        fields = record.get('fields', {})

                        self.barcode_display.setText(
                            airtable_api.extract_real_barcode(fields) or "No barcode")
                        self.name_input.setText(str(fields.get("Medicine Name", "")))
                        self.name_input.setEnabled(True)
                        self.category_input.setText(str(fields.get("Category") or fields.get("A Category") or ""))
                        self.category_input.setEnabled(True)
                        self.ingredient_input.setText(str(fields.get("Active Ingredient", "")))
                        self.ingredient_input.setEnabled(True)
                        self.dosage_input.setText(str(fields.get("Dosage", "")))
                        self.dosage_input.setEnabled(True)

                        self.batch_input.setText(str(selected.get("batch_number", "")))
                        self.batch_input.setEnabled(True)
                        self.expiry_input.setDate(QDate.fromString(selected.get("expiry_date", ""), "yyyy-MM-dd"))
                        self.quantity_input.setValue(int(selected.get("current_quantity", 1)))

                        self.form_title.setText("Edit / Correct Batch Details")
                        self.submit_med_btn.setText("Update Existing Batch Record")
                        self.internal_stack.setCurrentIndex(1)
                        self.focus_field(self.quantity_input)

                    elif dialog.action_type == "new":
                        self.open_restock_form(self._details_for_new_batch(existing_batches[0]))
            else:
                # إذا كان الدواء جديد كلياً وبدون باركود
                self.existing_record_id = None
                self.barcode_display.setText("No barcode")
                self.name_input.setText(med_name)
                self.name_input.setEnabled(True)
                self.category_input.clear()
                self.category_input.setEnabled(True)
                self.ingredient_input.clear()
                self.ingredient_input.setEnabled(True)
                self.dosage_input.clear()
                self.dosage_input.setEnabled(True)
                self.batch_input.clear()
                self.batch_input.setEnabled(True)
                self.expiry_input.setDate(QDate.currentDate())
                self.quantity_input.setValue(1)

                self.form_title.setText("Ingest New Medicine Type")
                self.submit_med_btn.setText("Commit New Stock to Cloud")
                self.internal_stack.setCurrentIndex(1)
                self.focus_field(self.category_input)

        except Exception as e:
            print(f"Error checking medicine name: {e}")

    def check_barcode(self, explicit_barcode=None):
        barcode = explicit_barcode or self.barcode_input.text().strip()
        try:
            existing_batches = airtable_api.find_all_batches_by_barcode(barcode)

            if existing_batches:
                dialog = BatchSelectionDialog(existing_batches, self)
                if dialog.exec_() == QDialog.Accepted:
                    if dialog.action_type == "edit":
                        selected = dialog.selected_batch
                        self.existing_record_id = selected["id"]

                        record = airtable_api.stock_table.get(self.existing_record_id)
                        fields = record.get('fields', {})

                        self.barcode_display.setText(
                            airtable_api.extract_real_barcode(fields) or "No barcode")
                        self.name_input.setText(str(fields.get("Medicine Name", "")))
                        self.name_input.setEnabled(True)
                        self.category_input.setText(str(fields.get("Category") or fields.get("A Category") or ""))
                        self.category_input.setEnabled(True)
                        self.ingredient_input.setText(str(fields.get("Active Ingredient", "")))
                        self.ingredient_input.setEnabled(True)
                        self.dosage_input.setText(str(fields.get("Dosage", "")))
                        self.dosage_input.setEnabled(True)

                        self.batch_input.setText(str(selected.get("batch_number", "")))
                        self.batch_input.setEnabled(True)
                        self.expiry_input.setDate(QDate.fromString(selected.get("expiry_date", ""), "yyyy-MM-dd"))
                        self.quantity_input.setValue(int(selected.get("current_quantity", 1)))

                        self.form_title.setText("Edit / Correct Batch Details")
                        self.submit_med_btn.setText("Update Existing Batch Record")
                        self.internal_stack.setCurrentIndex(1)
                        self.focus_field(self.quantity_input)

                    elif dialog.action_type == "new":
                        self.open_restock_form(self._details_for_new_batch(existing_batches[0]))
            elif self.find_known_medicine(barcode=barcode):
                # Known product whose batches are all empty: still a restock.
                self.open_restock_form(self.find_known_medicine(barcode=barcode))
            else:
                self.existing_record_id = None
                self.barcode_display.setText(barcode)
                self.name_input.clear()
                self.name_input.setEnabled(True)
                self.category_input.clear()
                self.category_input.setEnabled(True)
                self.ingredient_input.clear()
                self.ingredient_input.setEnabled(True)
                self.dosage_input.clear()
                self.dosage_input.setEnabled(True)
                self.batch_input.clear()
                self.batch_input.setEnabled(True)
                self.expiry_input.setDate(QDate.currentDate())
                self.quantity_input.setValue(1)

                self.form_title.setText("Ingest New Medicine")
                self.submit_med_btn.setText("Commit New Stock to Cloud")
                self.internal_stack.setCurrentIndex(1)
                self.focus_field(self.name_input)

        except Exception as e:
            print(f"Error during check barcode: {e}")

    def save_medication(self):
        # في حال لم يكن هناك باركود (دواء ورقي)، نضع قيمة افتراضية "NO_BARCODE" لمنع الأخطاء البرمجية
        barcode = self.barcode_input.text().strip() if self.verification_mode_combo.currentIndex() == 0 else "NO_BARCODE"
        name = self.name_input.text().strip()
        ingredient = self.ingredient_input.text().strip()
        cat = self.category_input.text().strip()
        dosage = self.dosage_input.text().strip()
        batch = self.batch_input.text().strip()

        clean_expiry_str = self.expiry_input.date().toString("yyyy-MM-dd")
        qty = self.quantity_input.value()

        if not name or not batch:
            QMessageBox.warning(self, "Input Error", "Medicine Name and Batch Number are mandatory fields.")
            return

        selected_date = datetime.strptime(clean_expiry_str, "%Y-%m-%d").date()
        if selected_date < datetime.now().date():
            QMessageBox.critical(self, "Expired Medication", "Cannot ingest stock that is already expired.")
            return

        try:
            if self.existing_record_id:
                record = airtable_api.update_medication_full_fields(
                    self.existing_record_id, name, barcode, ingredient,
                    dosage, clean_expiry_str, qty, batch, cat
                )
                if record:
                    QMessageBox.information(self, "Updated", f"Batch record for '{name}' overwritten successfully!")
                    self.clear_all_fields()
            else:
                record = airtable_api.add_new_medication(
                    name, barcode, ingredient, dosage, clean_expiry_str, qty, qty, batch, cat,
                    user_record_id=self.current_user_record_id
                )
                if record:
                    QMessageBox.information(self, "Success", f"Stock batch for '{name}' synced to cloud repository!")
                    self.clear_all_fields()
        except Exception as e:
            QMessageBox.critical(self, "Server Error", f"Sync process failed:\n{str(e)}")

    def json(self):
        return {}

    def clear_all_fields(self, refresh=True):
        self.barcode_input.clear()
        self.barcode_display.clear()
        self.name_input.clear()
        self.name_input.setEnabled(True)
        self.ingredient_input.clear()
        self.ingredient_input.setEnabled(True)
        self.category_input.clear()
        self.category_input.setEnabled(True)
        self.dosage_input.clear()
        self.dosage_input.setEnabled(True)
        self.batch_input.clear()
        self.batch_input.setEnabled(True)
        self.expiry_input.setDate(QDate.currentDate())
        self.quantity_input.setValue(1)
        self.existing_record_id = None
        self.verification_mode_combo.setCurrentIndex(0)
        self.internal_stack.setCurrentIndex(0)
        if refresh:
            self.refresh_known_medicines()
        self.scanner_guard.focus_scanner()