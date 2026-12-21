import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QMessageBox, QStackedWidget, QDateEdit, QSpinBox,
    QDialog, QListWidget, QListWidgetItem, QComboBox
)

from PyQt5.QtCore import Qt, QDate, QEvent
from PyQt5.QtGui import QCursor
import airtable_api
import app_theme as theme


class BatchSelectionDialog(QDialog):
    """ نافذة منبثقة ذكية تخير المستخدم بين تعديل دفعة قديمة أو إضافة دفعة جديدة """

    def __init__(self, batches, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Product Batches Detected")
        self.setMinimumWidth(theme.px(620))
        self.selected_batch = None
        self.action_type = None  # "edit" or "new"

        layout = QVBoxLayout(self)
        layout.setSpacing(theme.px(12))
        layout.setContentsMargins(theme.px(24), theme.px(20), theme.px(24), theme.px(20))

        layout.addWidget(theme.make_label("Multiple Batches Found", "title"))
        layout.addWidget(theme.make_label(
            "We found existing batches for this medicine.\nSelect a batch to EDIT or choose to create a NEW one:",
            "subtitle", word_wrap=True
        ))

        self.list_widget = QListWidget()
        self.list_widget.setMinimumHeight(theme.px(220))

        for b in batches:
            item_text = f"Batch: {b['batch_number']}   |   Exp: {b['expiry_date']}   |   {b['current_quantity']} pills"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, b)
            self.list_widget.addItem(item)
        layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(theme.px(12))

        edit_btn = QPushButton("Edit Selected")
        theme.style(edit_btn, variant="secondary")
        edit_btn.clicked.connect(self.on_edit_clicked)

        new_batch_btn = QPushButton("Create New Batch")
        theme.style(new_batch_btn, variant="success")
        new_batch_btn.clicked.connect(self.on_new_clicked)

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
    Modern Restock Controller supporting BOTH Barcode Scanning and Medicine Name Verification.
    """

    def __init__(self, parent=None, on_back_to_menu=None):
        super().__init__(parent)
        self.on_back_to_menu = on_back_to_menu
        self.current_user_record_id = None
        self.current_focused_input = None
        self.existing_record_id = None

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
        main_layout = QHBoxLayout()
        main_layout.setSpacing(theme.px(16))
        page_layout.addLayout(main_layout, stretch=1)

        left_card, left_layout = theme.make_card()

        header_layout = QHBoxLayout()
        title = theme.make_label("Stock Ingestion", "title")

        back_btn = QPushButton("Back to Menu")
        theme.style(back_btn, variant="secondary")
        back_btn.clicked.connect(self.clear_all_fields)
        back_btn.clicked.connect(self.on_back_to_menu)
        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(back_btn)
        left_layout.addLayout(header_layout)
        left_layout.addWidget(theme.make_label(
            "Scan a product barcode, or search by medicine name for products without one.",
            "subtitle", word_wrap=True
        ))

        left_layout.addSpacing(theme.px(6))

        # Verification type: barcode or medicine name (for products without a barcode)
        left_layout.addWidget(theme.make_label("Verification Method", "field-label"))
        self.verification_mode_combo = QComboBox()
        self.verification_mode_combo.addItems(["Search by Barcode", "Search by Medicine Name"])
        self.verification_mode_combo.currentIndexChanged.connect(self.update_scan_placeholder)
        left_layout.addWidget(self.verification_mode_combo)

        self.input_label = theme.make_label("Scan Product Barcode Identity:", "field-label")
        left_layout.addWidget(self.input_label)

        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("Scan barcode or enter digits manually...")
        self.barcode_input.focusInEvent = lambda event: self.handle_input_focus(self.barcode_input, event)
        self.barcode_input.returnPressed.connect(self.check_input_source)
        left_layout.addWidget(self.barcode_input)

        left_layout.addSpacing(theme.px(4))
        search_btn = QPushButton("Verify Cloud && Smart Fill")
        theme.style(search_btn)
        search_btn.clicked.connect(self.check_input_source)
        left_layout.addWidget(search_btn)
        left_layout.addStretch()

        main_layout.addWidget(left_card, stretch=5)

        # Numeric entry pad
        self.kb_card, kb_layout = theme.make_card(margins=(16, 14, 16, 14), role="panel")
        kb_layout.addWidget(theme.make_label("Entry Pad", "field-label"))

        num_grid = QVBoxLayout()
        num_grid.setSpacing(theme.px(6))
        rows = [['1', '2', '3'], ['4', '5', '6'], ['7', '8', '9'], ['Clear', '0', '⌫', '🔽']]
        for row in rows:
            r_lay = QHBoxLayout()
            r_lay.setSpacing(theme.px(6))
            for k in row:
                btn = QPushButton(theme.key_label(k))
                btn.setFocusPolicy(Qt.NoFocus)
                theme.style_key(btn, action=k in ['Clear', '⌫', '🔽'])
                btn.clicked.connect(lambda checked, key=k: self.handle_key_press(key))
                r_lay.addWidget(btn)
            num_grid.addLayout(r_lay)
        kb_layout.addLayout(num_grid)
        kb_layout.addStretch()

        main_layout.addWidget(self.kb_card, stretch=4)
        self.kb_card.hide()
        self.barcode_input.installEventFilter(self)

        self.internal_stack.addWidget(page)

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
        main_layout = QHBoxLayout()
        main_layout.setSpacing(theme.px(16))
        page_layout.addLayout(main_layout, stretch=1)

        form_card, form_layout = theme.make_card()

        self.form_title = theme.make_label("Register New Medication Stock", "section")
        form_layout.addWidget(self.form_title)

        self.name_input = QLineEdit()
        self.name_input.focusInEvent = lambda event: self.handle_input_focus(self.name_input, event)

        self.category_input = QLineEdit()
        self.category_input.focusInEvent = lambda event: self.handle_input_focus(self.category_input, event)

        self.ingredient_input = QLineEdit()
        self.ingredient_input.focusInEvent = lambda event: self.handle_input_focus(self.ingredient_input, event)

        self.dosage_input = QLineEdit()
        self.dosage_input.focusInEvent = lambda event: self.handle_input_focus(self.dosage_input, event)

        self.batch_input = QLineEdit()
        self.batch_input.focusInEvent = lambda event: self.handle_input_focus(self.batch_input, event)

        self.expiry_input = QDateEdit()
        self.expiry_input.setCalendarPopup(True)
        self.expiry_input.setDate(QDate.currentDate())
        self.expiry_input.focusInEvent = lambda event: self.handle_input_focus(self.expiry_input, event)

        self.quantity_input = QSpinBox()
        self.quantity_input.setRange(1, 5000)
        self.quantity_input.focusInEvent = lambda event: self.handle_input_focus(self.quantity_input, event)

        # Two columns so the whole form fits a 1366x768 screen without scrolling.
        fields_grid, _ = theme.form_grid([
            ("Medicine Name", self.name_input),
            ("Category", self.category_input),
            ("Active Pharmaceutical Ingredient", self.ingredient_input),
            ("Dosage Strength (mg/ml)", self.dosage_input),
            ("Batch Number / Serial", self.batch_input),
            ("Product Expiry Date", self.expiry_input),
            ("Pills Count (Quantity)", self.quantity_input),
        ])
        form_layout.addLayout(fields_grid)
        form_layout.addStretch()

        actions = QHBoxLayout()
        actions.setSpacing(theme.px(12))

        cancel_btn = QPushButton("Cancel && Go Back")
        theme.style(cancel_btn, variant="secondary")
        cancel_btn.clicked.connect(lambda: self.internal_stack.setCurrentIndex(0))

        self.submit_med_btn = QPushButton("Commit New Stock to Cloud")
        theme.style(self.submit_med_btn, variant="success")
        self.submit_med_btn.clicked.connect(self.save_medication)

        actions.addWidget(cancel_btn, stretch=1)
        actions.addWidget(self.submit_med_btn, stretch=2)
        form_layout.addLayout(actions)

        main_layout.addWidget(form_card, stretch=5)

        self.kb_full_card, kb_full_card_layout = theme.make_card(margins=(16, 14, 16, 14), role="panel")
        kb_full_card_layout.addWidget(theme.make_label("Touch Keyboard", "field-label"))

        keyboard_widget = QWidget()
        keyboard_lay = QVBoxLayout(keyboard_widget)
        keyboard_lay.setContentsMargins(0, 0, 0, 0)
        keyboard_lay.setSpacing(theme.px(6))

        rows = [
            ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'],
            ['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p'],
            ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', '-'],
            ['z', 'x', 'c', 'v', 'b', 'n', 'm', ' ', 'Clear', '⌫', '🔽']
        ]
        for row in rows:
            r_lay = QHBoxLayout()
            r_lay.setSpacing(theme.px(6))
            for key in row:
                btn = QPushButton(theme.key_label(key))
                btn.setFocusPolicy(Qt.NoFocus)
                theme.style_key(btn, action=key in ['Clear', '⌫', '🔽', ' '])
                btn.clicked.connect(lambda checked, k=key: self.handle_key_press(k))
                r_lay.addWidget(btn)
            keyboard_lay.addLayout(r_lay)
        kb_full_card_layout.addWidget(keyboard_widget)
        kb_full_card_layout.addStretch()

        main_layout.addWidget(self.kb_full_card, stretch=5)
        self.kb_full_card.hide()

        self.name_input.installEventFilter(self)
        self.category_input.installEventFilter(self)
        self.ingredient_input.installEventFilter(self)
        self.dosage_input.installEventFilter(self)
        self.batch_input.installEventFilter(self)
        self.expiry_input.installEventFilter(self)
        self.quantity_input.installEventFilter(self)

        self.internal_stack.addWidget(page)

    def handle_input_focus(self, input_field, event):
        for box in [self.barcode_input, self.name_input, self.category_input, self.ingredient_input, self.dosage_input,
                    self.batch_input, self.expiry_input, self.quantity_input]:
            theme.set_active(box, False)

        self.current_focused_input = input_field

        if event:
            if isinstance(input_field, QLineEdit):
                super(QLineEdit, input_field).focusInEvent(event)
            elif isinstance(input_field, QSpinBox):
                super(QSpinBox, input_field).focusInEvent(event)
            elif isinstance(input_field, QDateEdit):
                super(QDateEdit, input_field).focusInEvent(event)

        theme.set_active(input_field, True)

    def eventFilter(self, obj, event):
        if event.type() in [QEvent.MouseButtonPress, QEvent.MouseButtonRelease]:
            if obj == self.barcode_input:
                self.kb_card.show()
            elif obj in [self.name_input, self.category_input, self.ingredient_input, self.dosage_input,
                         self.batch_input, self.expiry_input, self.quantity_input]:
                if hasattr(obj, 'isEnabled') and not obj.isEnabled():
                    return super().eventFilter(obj, event)
                self.kb_full_card.show()
        return super().eventFilter(obj, event)

    def handle_key_press(self, key):
        if not self.current_focused_input: return

        if key == '🔽':
            if self.internal_stack.currentIndex() == 0:
                self.kb_card.hide()
            else:
                self.kb_full_card.hide()
            return

        if isinstance(self.current_focused_input, QSpinBox):
            current_val = str(self.current_focused_input.value())
            if key == '⌫':
                new_val = current_val[:-1]
                self.current_focused_input.setValue(int(new_val) if new_val and new_val != '-' else 1)
            elif key == 'Clear':
                self.current_focused_input.setValue(1)
            elif key.isdigit():
                if current_val == "1" and key != "0":
                    self.current_focused_input.setValue(int(key))
                else:
                    self.current_focused_input.setValue(int(current_val + key))

        elif isinstance(self.current_focused_input, QLineEdit):
            current_text = self.current_focused_input.text()
            if key == '⌫':
                self.current_focused_input.setText(current_text[:-1])
            elif key == 'Clear':
                self.current_focused_input.clear()
            else:
                self.current_focused_input.setText(current_text + key)

        self.current_focused_input.setFocus(Qt.OtherFocusReason)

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

    def check_by_medicine_name(self, med_name):
        """ فحص ذكي في Airtable عن طريق اسم الدواء وملء البيانات تلقائياً """
        try:
            self.kb_card.hide()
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

                        self.name_input.setText(str(fields.get("Medicine Name", "")))
                        self.name_input.setEnabled(True)
                        self.category_input.setText(str(fields.get("Category", "")))
                        self.category_input.setEnabled(True)
                        self.ingredient_input.setText(str(fields.get("Active Ingredient", "")))
                        self.dosage_input.setText(str(fields.get("Dosage", "")))
                        self.dosage_input.setEnabled(True)

                        self.batch_input.setText(str(selected.get("batch_number", "")))
                        self.batch_input.setEnabled(True)
                        self.expiry_input.setDate(QDate.fromString(selected.get("expiry_date", ""), "yyyy-MM-dd"))
                        self.quantity_input.setValue(int(selected.get("current_quantity", 1)))

                        self.form_title.setText("Edit / Correct Batch Details")
                        self.submit_med_btn.setText("Update Existing Batch Record")
                        self.internal_stack.setCurrentIndex(1)
                        self.handle_input_focus(self.quantity_input, None)

                    elif dialog.action_type == "new":
                        self.existing_record_id = None
                        first_batch = existing_batches[0]

                        self.name_input.setText(str(first_batch.get("medicine_name", "")))
                        self.name_input.setEnabled(False)

                        record = airtable_api.stock_table.get(first_batch["id"])
                        fields = record.get('fields', {})

                        self.category_input.setText(str(fields.get("Category", "")))
                        self.category_input.setEnabled(False)
                        self.ingredient_input.setText(str(fields.get("Active Ingredient", "")))
                        self.ingredient_input.setEnabled(False)
                        self.dosage_input.setText(str(fields.get("Dosage", "")))
                        self.dosage_input.setEnabled(False)

                        self.batch_input.clear()
                        self.batch_input.setEnabled(True)
                        self.expiry_input.setDate(QDate.currentDate())
                        self.quantity_input.setValue(1)

                        self.form_title.setText("Register New Product Batch (Smart Fill)")
                        self.submit_med_btn.setText("Commit New Stock to Cloud")
                        self.internal_stack.setCurrentIndex(1)
                        self.handle_input_focus(self.batch_input, None)
            else:
                # إذا كان الدواء جديد كلياً وبدون باركود
                self.existing_record_id = None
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
                self.handle_input_focus(self.category_input, None)

        except Exception as e:
            print(f"Error checking medicine name: {e}")

    def check_barcode(self, explicit_barcode=None):
        barcode = explicit_barcode or self.barcode_input.text().strip()
        try:
            self.kb_card.hide()
            existing_batches = airtable_api.find_all_batches_by_barcode(barcode)

            if existing_batches:
                dialog = BatchSelectionDialog(existing_batches, self)
                if dialog.exec_() == QDialog.Accepted:
                    if dialog.action_type == "edit":
                        selected = dialog.selected_batch
                        self.existing_record_id = selected["id"]

                        record = airtable_api.stock_table.get(self.existing_record_id)
                        fields = record.get('fields', {})

                        self.name_input.setText(str(fields.get("Medicine Name", "")))
                        self.name_input.setEnabled(True)
                        self.category_input.setText(str(fields.get("Category", "")))
                        self.category_input.setEnabled(True)
                        self.ingredient_input.setText(str(fields.get("Active Ingredient", "")))
                        self.dosage_input.setText(str(fields.get("Dosage", "")))
                        self.dosage_input.setEnabled(True)

                        self.batch_input.setText(str(selected.get("batch_number", "")))
                        self.batch_input.setEnabled(True)
                        self.expiry_input.setDate(QDate.fromString(selected.get("expiry_date", ""), "yyyy-MM-dd"))
                        self.quantity_input.setValue(int(selected.get("current_quantity", 1)))

                        self.form_title.setText("Edit / Correct Batch Details")
                        self.submit_med_btn.setText("Update Existing Batch Record")
                        self.internal_stack.setCurrentIndex(1)
                        self.handle_input_focus(self.quantity_input, None)

                    elif dialog.action_type == "new":
                        self.existing_record_id = None
                        first_batch = existing_batches[0]

                        self.name_input.setText(str(first_batch.get("medicine_name", "")))
                        self.name_input.setEnabled(False)

                        record = airtable_api.stock_table.get(first_batch["id"])
                        fields = record.get('fields', {})

                        self.category_input.setText(str(fields.get("Category", "")))
                        self.category_input.setEnabled(False)
                        self.ingredient_input.setText(str(fields.get("Active Ingredient", "")))
                        self.ingredient_input.setEnabled(False)
                        self.dosage_input.setText(str(fields.get("Dosage", "")))
                        self.dosage_input.setEnabled(False)

                        self.batch_input.clear()
                        self.batch_input.setEnabled(True)
                        self.expiry_input.setDate(QDate.currentDate())
                        self.quantity_input.setValue(1)

                        self.form_title.setText("Register New Product Batch (Smart Fill)")
                        self.submit_med_btn.setText("Commit New Stock to Cloud")
                        self.internal_stack.setCurrentIndex(1)
                        self.handle_input_focus(self.batch_input, None)
            else:
                self.existing_record_id = None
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
                self.handle_input_focus(self.name_input, None)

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

    def clear_all_fields(self):
        self.barcode_input.clear()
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

        if hasattr(self, 'kb_card'): self.kb_card.hide()
        if hasattr(self, 'kb_full_card'): self.kb_full_card.hide()

        self.handle_input_focus(self.barcode_input, None)