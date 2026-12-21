import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QComboBox,
    QFrame, QMessageBox, QHeaderView, QStackedWidget, QListWidget, QListWidgetItem,
    QSizePolicy
)
from PyQt5.QtCore import Qt, QSize, QEvent
from PyQt5.QtGui import QCursor
import airtable_api
import app_theme as theme


class StaffFormPage(QWidget):
    """ واجهة إدخال وتعديل بيانات الموظفين ممتدة بالكامل (Full Screen) ومصممة خصيصاً لشاشات الرازبري العريضة """

    def __init__(self, parent=None, on_close_callback=None):
        super().__init__(parent)
        self.on_close_callback = on_close_callback
        self.user_data = None
        self.current_focused_input = None
        self.init_ui()

    def init_ui(self):
        self.setProperty("role", "page")
        self.setAttribute(Qt.WA_StyledBackground, True)
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(theme.px(24), theme.px(18), theme.px(24), theme.px(18))
        main_layout.setSpacing(theme.px(16))

        # Form card
        form_card, form_layout = theme.make_card()

        self.form_title = theme.make_label("Register New Staff Member", "section")
        form_layout.addWidget(self.form_title)

        self.fullname_input = QLineEdit()
        self.fullname_input.focusInEvent = lambda event: self.handle_input_focus(self.fullname_input, event)

        self.username_input = QLineEdit()
        self.username_input.focusInEvent = lambda event: self.handle_input_focus(self.username_input, event)

        self.password_input = QLineEdit()
        self.password_input.focusInEvent = lambda event: self.handle_input_focus(self.password_input, event)

        self.pincode_input = QLineEdit()
        self.pincode_input.focusInEvent = lambda event: self.handle_input_focus(self.pincode_input, event)

        self.role_combobox = QComboBox()
        self.role_combobox.addItems(["Maneger", "Doctor", "Nurse", "Assistant"])
        self.role_combobox.currentIndexChanged.connect(self.toggle_email_field_visibility)

        # Two columns so the form fits a 1366x768 screen next to the keyboard.
        fields_grid, _ = theme.form_grid([
            ("Full Name", self.fullname_input),
            ("Username", self.username_input),
            ("Password / Key", self.password_input),
            ("System PIN", self.pincode_input),
            ("Privilege Level", self.role_combobox),
        ])

        self.email_container = QWidget()
        email_lay = QVBoxLayout(self.email_container)
        email_lay.setContentsMargins(0, 0, 0, 0)
        email_lay.setSpacing(theme.px(4))
        email_lay.addWidget(theme.make_label("Manager Email (Expiry Alerts)", "field-label"))
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("manager@clinic.com")
        self.email_input.focusInEvent = lambda event: self.handle_input_focus(self.email_input, event)
        email_lay.addWidget(self.email_input)
        fields_grid.addWidget(self.email_container, 2, 1)

        form_layout.addLayout(fields_grid)
        form_layout.addStretch()

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(theme.px(12))
        self.back_btn = QPushButton("Back")
        theme.style(self.back_btn, variant="secondary")
        self.back_btn.clicked.connect(self.handle_back_click)

        self.submit_btn = QPushButton("Save Account")
        theme.style(self.submit_btn, variant="success")
        self.submit_btn.clicked.connect(self.handle_save)

        btn_layout.addWidget(self.back_btn, stretch=1)
        btn_layout.addWidget(self.submit_btn, stretch=2)
        form_layout.addLayout(btn_layout)

        main_layout.addWidget(form_card, stretch=4)

        # Touch keyboard
        kb_card, kb_layout = theme.make_card(margins=(16, 14, 16, 14), role="panel")
        kb_layout.addWidget(theme.make_label("Touch Keyboard", "field-label"))

        rows = [
            ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'],
            ['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p'],
            ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', '-'],
            ['z', 'x', 'c', 'v', 'b', 'n', 'm', '@', '.', '⌫'],
            ['Space', 'Clear']
        ]

        for row in rows:
            row_layout = QHBoxLayout()
            row_layout.setSpacing(theme.px(6))
            for key in row:
                btn = QPushButton(theme.key_label(key))
                btn.setFocusPolicy(Qt.NoFocus)
                theme.style_key(btn, action=key in ['⌫', 'Clear'])
                btn.clicked.connect(lambda checked, k=key: self.handle_key_press(k))
                row_layout.addWidget(btn, stretch=3 if key == 'Space' else 1)
            kb_layout.addLayout(row_layout)
        kb_layout.addStretch()

        main_layout.addWidget(kb_card, stretch=5)

        self.toggle_email_field_visibility()
        self.handle_input_focus(self.fullname_input, None)

    def set_user_data(self, user_data=None):
        self.user_data = user_data
        if user_data:
            self.form_title.setText("Edit Staff Member Account")
            self.fullname_input.setText(str(user_data.get("Full Name", "")))
            self.username_input.setText(str(user_data.get("Username", "")))
            self.password_input.setText(str(user_data.get("Password", "")))
            pin_raw = str(user_data.get("PIN Code", ""))
            self.pincode_input.setText(pin_raw.split(".")[0] if "." in pin_raw else pin_raw)
            self.email_input.setText(str(user_data.get("Email", "")))
            idx = self.role_combobox.findText(str(user_data.get("Role", "Assistant")))
            if idx >= 0: self.role_combobox.setCurrentIndex(idx)
        else:
            self.form_title.setText("Register New Staff Member")
            self.fullname_input.clear()
            self.username_input.clear()
            self.password_input.clear()
            self.pincode_input.clear()
            self.email_input.clear()
            self.role_combobox.setCurrentIndex(0)

        self.toggle_email_field_visibility()
        self.handle_input_focus(self.fullname_input, None)

    def toggle_email_field_visibility(self):
        if self.role_combobox.currentText() == "Maneger":
            self.email_container.show()
        else:
            self.email_input.clear()
            self.email_container.hide()

    def handle_input_focus(self, input_field, event):
        for box in [self.fullname_input, self.username_input, self.password_input, self.pincode_input, self.email_input]:
            theme.set_active(box, False)
        self.current_focused_input = input_field
        if event: super(QLineEdit, input_field).focusInEvent(event)
        theme.set_active(input_field, True)

    def handle_key_press(self, key):
        if not self.current_focused_input: return
        txt = self.current_focused_input.text()
        if key == '⌫':
            self.current_focused_input.setText(txt[:-1])
        elif key == 'Clear':
            self.current_focused_input.clear()
        elif key == 'Space':
            self.current_focused_input.setText(txt + ' ')
        else:
            self.current_focused_input.setText(txt + key)

    def handle_back_click(self):
        if self.on_close_callback: self.on_close_callback(False)

    def handle_save(self):
        fn = self.fullname_input.text().strip()
        un = self.username_input.text().strip()
        ps = self.password_input.text().strip()
        pin = self.pincode_input.text().strip()
        role = self.role_combobox.currentText()
        email = self.email_input.text().strip()

        if not fn or not un or not ps or not pin:
            QMessageBox.warning(self, "Validation Error", "All general fields are mandatory.")
            return

        if role == "Maneger" and not email:
            QMessageBox.critical(self, "Email Required", "Security Alert: Managers MUST provide an email for alerts!")
            return

        try:
            if self.user_data:
                airtable_api.update_user_records(self.user_data.get("record_id"), un, ps, role, pin, fn)
                airtable_api.users_table.update(self.user_data.get("record_id"),
                                                {"Email": email if role == "Maneger" else ""})
            else:
                user_payload = {
                    "Username": str(un), "Password": str(ps), "Role": str(role), "PIN Code": str(pin),
                    "Full Name": str(fn), "Email": str(email) if role == "Maneger" else ""
                }
                airtable_api.users_table.create(user_payload, typecast=True)

            if self.on_close_callback: self.on_close_callback(True)
        except Exception as e:
            QMessageBox.critical(self, "Database Error", str(e))


class UserManagementPage(QWidget):
    """ الواجهة الرئيسية المحدثة المكونة من قطاع الـ Stack للتنقل الكامل بين الجداول والاستمارة """

    def __init__(self, parent=None, on_back_to_menu=None):
        super().__init__(parent)
        self.on_back_to_menu = on_back_to_menu
        self.init_ui()

    def init_ui(self):
        self.outer_stack = QStackedWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.outer_stack)

        # ----------------------------------------------------
        # الصفحة 0: جدول الحسابات الرئيسي (العرض الكامل)
        # ----------------------------------------------------
        self.main_view_widget, view_layout = theme.make_page()

        container, container_layout = theme.make_card()

        header = QHBoxLayout()
        header.addWidget(theme.make_label("Manager Portal", "title"))
        header.addStretch()
        back_btn = QPushButton("Back to Menu")
        theme.style(back_btn, variant="secondary")
        back_btn.clicked.connect(self.on_back_to_menu)
        header.addWidget(back_btn)
        container_layout.addLayout(header)

        navigation_tabs = QHBoxLayout()
        navigation_tabs.setSpacing(theme.px(10))
        self.tab_users_btn = QPushButton("Staff Accounts")
        self.tab_users_btn.setCheckable(True)
        self.tab_users_btn.setChecked(True)
        theme.style(self.tab_users_btn, variant="tab")
        self.tab_users_btn.clicked.connect(lambda: self.switch_admin_tab(0))

        self.tab_meds_btn = QPushButton("Disposal Inventory")
        self.tab_meds_btn.setCheckable(True)
        theme.style(self.tab_meds_btn, variant="tab")
        self.tab_meds_btn.clicked.connect(lambda: self.switch_admin_tab(1))

        self.add_staff_fab = QPushButton("Add New Staff")
        theme.style(self.add_staff_fab, variant="success")
        self.add_staff_fab.clicked.connect(self.navigate_to_add_form)

        navigation_tabs.addWidget(self.tab_users_btn)
        navigation_tabs.addWidget(self.tab_meds_btn)
        navigation_tabs.addStretch()
        navigation_tabs.addWidget(self.add_staff_fab)
        container_layout.addLayout(navigation_tabs)

        self.admin_sub_stack = QStackedWidget()

        self.page_users_widget = QTableWidget()
        self.page_users_widget.setColumnCount(4)
        self.page_users_widget.setHorizontalHeaderLabels(["Username", "Role", "Email Contact", "Actions"])
        self.page_users_widget.setSelectionBehavior(QTableWidget.SelectRows)
        self.page_users_widget.setEditTriggers(QTableWidget.NoEditTriggers)

        header = self.page_users_widget.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        self.page_users_widget.setColumnWidth(3, theme.px(230))
        theme.style_table(self.page_users_widget)
        self.page_users_widget.verticalHeader().setDefaultSectionSize(theme.px(58))
        self.admin_sub_stack.addWidget(self.page_users_widget)

        self.page_meds_list = QListWidget()
        # Rows hold their own widgets (text + Purge button): no item padding,
        # which would otherwise eat into the row and clip the button.
        theme.style(self.page_meds_list, role="widget-list")
        # Re-fit row heights when the list width changes (wrapped text).
        self.page_meds_list.viewport().installEventFilter(self)
        self.admin_sub_stack.addWidget(self.page_meds_list)

        container_layout.addWidget(self.admin_sub_stack, stretch=1)

        self.refresh_hub_btn = QPushButton("Sync Cloud Directory")
        theme.style(self.refresh_hub_btn, variant="secondary")
        self.refresh_hub_btn.clicked.connect(self.sync_current_hub_view)
        container_layout.addWidget(self.refresh_hub_btn)
        view_layout.addWidget(container)

        self.outer_stack.addWidget(self.main_view_widget)

        # ----------------------------------------------------
        # الصفحة 1: صفحة الاستمارة الكاملة (Full Screen Form)
        # ----------------------------------------------------
        self.form_page_widget = StaffFormPage(self, on_close_callback=self.handle_form_callback)
        self.outer_stack.addWidget(self.form_page_widget)

        self.switch_admin_tab(0)

    def navigate_to_add_form(self):
        self.form_page_widget.set_user_data(None)
        self.outer_stack.setCurrentIndex(1)

    def navigate_to_edit_form(self, user_data):
        self.form_page_widget.set_user_data(user_data)
        self.outer_stack.setCurrentIndex(1)

    def handle_form_callback(self, is_saved):
        self.outer_stack.setCurrentIndex(0)
        if is_saved:
            QMessageBox.information(self, "Success", "Database synchronized successfully.")
            self.load_users_data()

    def switch_admin_tab(self, index):
        self.admin_sub_stack.setCurrentIndex(index)
        if index == 0:
            self.tab_users_btn.setChecked(True)
            self.tab_meds_btn.setChecked(False)
            self.add_staff_fab.show()
            self.load_users_data()
        else:
            self.tab_users_btn.setChecked(False)
            self.tab_meds_btn.setChecked(True)
            self.add_staff_fab.hide()
            self.load_inventory_disposal_data()

    def sync_current_hub_view(self):
        if self.admin_sub_stack.currentIndex() == 0:
            self.load_users_data()
        else:
            self.load_inventory_disposal_data()

    def load_users_data(self):
        try:
            users = airtable_api.get_all_users()
            self.page_users_widget.setRowCount(0)
            for row_idx, user_data in enumerate(users):
                self.page_users_widget.insertRow(row_idx)
                role_val = user_data.get("Role", "N/A")
                if isinstance(role_val, list): role_val = role_val[0] if role_val else "N/A"
                email_val = user_data.get("Email", "-") if role_val == "Maneger" else "-"

                u_item = QTableWidgetItem(str(user_data.get("Username", "N/A")))
                r_item = QTableWidgetItem(str(role_val))
                e_item = QTableWidgetItem(str(email_val))

                u_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                r_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                e_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)

                self.page_users_widget.setItem(row_idx, 0, u_item)
                self.page_users_widget.setItem(row_idx, 1, r_item)
                self.page_users_widget.setItem(row_idx, 2, e_item)

                actions_widget = QWidget()
                actions_layout = QHBoxLayout(actions_widget)
                actions_layout.setContentsMargins(theme.px(6), theme.px(4), theme.px(6), theme.px(4))
                actions_layout.setSpacing(theme.px(8))

                edit_btn = QPushButton("Edit")
                theme.style(edit_btn, variant="secondary", size="small")
                edit_btn.clicked.connect(lambda checked, u=user_data: self.navigate_to_edit_form(u))

                del_btn = QPushButton("Delete")
                theme.style(del_btn, variant="danger", size="small")
                del_btn.clicked.connect(lambda checked, u=user_data: self.handle_delete_user(u))

                actions_layout.addWidget(edit_btn)
                actions_layout.addWidget(del_btn)
                actions_layout.addStretch()
                self.page_users_widget.setCellWidget(row_idx, 3, actions_widget)
        except Exception as e:
            print(f"Error table sync: {e}")

    def handle_delete_user(self, user_data):
        username = user_data.get("Username", "Unknown")
        confirm = QMessageBox.question(self, "Delete Staff Account",
                                       f"Are you sure you want to permanently delete staff account '{username}'?",
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            try:
                if airtable_api.delete_user_record(user_data.get("record_id")):
                    QMessageBox.information(self, "Deleted", f"Account '{username}' removed completely.")
                    self.load_users_data()
            except Exception as e:
                QMessageBox.critical(self, "Database Error", str(e))

    def load_inventory_disposal_data(self):
        self.page_meds_list.clear()
        try:
            if not hasattr(airtable_api, 'stock_table') or airtable_api.stock_table is None: return
            records = airtable_api.stock_table.all()

            cached_meds = []
            for r in records:
                fields = r.fields if hasattr(r, 'fields') else r.get('fields', {})
                qty = int(fields.get("Current Pills Count", 0))
                if qty > 0:
                    cached_meds.append({
                        "id": r.id if hasattr(r, 'id') else r.get('id'),
                        "name": fields.get("Medicine Name", "Unknown"),
                        "barcode": fields.get("Barcode", ""),
                        "batch": fields.get("A Batch", "N/A"),
                        "expiry": fields.get("Expiry Date", "9999-12-31"),
                        "qty": qty
                    })
            cached_meds.sort(key=lambda x: x['expiry'])

            for med in cached_meds:
                display_text = f"Exp {med['expiry']}   |   {med['name']}   |   Batch: {med['batch']}   |   Qty: {med['qty']}"
                item = QListWidgetItem()
                self.page_meds_list.addItem(item)

                row_widget = QWidget()
                row_layout = QHBoxLayout(row_widget)
                row_layout.setContentsMargins(theme.px(12), theme.px(8), theme.px(12), theme.px(8))
                row_layout.setSpacing(theme.px(12))

                info_label = theme.make_label(display_text, "row-text")
                # Long medicine names wrap onto a second line instead of
                # pushing the button out of the row or hiding batch/qty.
                info_label.setWordWrap(True)
                info_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                row_layout.addWidget(info_label, 1, Qt.AlignVCenter)

                purge_btn = QPushButton("Purge Record")
                theme.style(purge_btn, variant="danger", size="small")
                purge_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
                purge_btn.clicked.connect(lambda checked, m=med: self.execute_emergency_medicine_purge(m))
                row_layout.addWidget(purge_btn, 0, Qt.AlignVCenter)

                row_widget.info_label = info_label
                row_widget.purge_btn = purge_btn
                self.page_meds_list.setItemWidget(item, row_widget)
            self._fit_disposal_rows()
        except Exception as e:
            print(f"Error inventory sync: {e}")

    def _fit_disposal_rows(self):
        """Give every disposal row room for its (styled) Purge button and its
        possibly wrapped text, so nothing in the row is clipped."""
        lst = self.page_meds_list
        viewport_width = lst.viewport().width()
        for i in range(lst.count()):
            item = lst.item(i)
            row = lst.itemWidget(item)
            if row is None or not hasattr(row, "purge_btn"):
                continue
            # The stylesheet sets the button's min-height, so polish before measuring.
            row.ensurePolished()
            row.purge_btn.ensurePolished()
            row.info_label.ensurePolished()
            layout = row.layout()
            m = layout.contentsMargins()
            btn_hint = row.purge_btn.sizeHint()
            label_width = max(theme.px(120), viewport_width - m.left() - m.right()
                              - layout.spacing() - btn_hint.width())
            text_height = row.info_label.heightForWidth(label_width)
            if text_height < 0:
                text_height = row.info_label.sizeHint().height()
            height = max(btn_hint.height(), text_height) + m.top() + m.bottom()
            height = max(height, theme.px(theme.H_ROW + 12))
            if item.sizeHint().height() != height:
                item.setSizeHint(QSize(0, height))

    def eventFilter(self, obj, event):
        if obj is self.page_meds_list.viewport() and event.type() == QEvent.Resize:
            self._fit_disposal_rows()
        return super().eventFilter(obj, event)

    def execute_emergency_medicine_purge(self, med_data):
        confirm = QMessageBox.critical(self, "Emergency Purge",
                                       f"Are you sure you want to permanently delete batch '{med_data['batch']}' for '{med_data['name']}'?",
                                       QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            try:
                if airtable_api.delete_medication_record(med_data["id"]):
                    airtable_api.log_transaction("ADMIN_PURGE_DELETE", med_data["barcode"], "System Manager",
                                                 med_data["qty"], "Manager Portal Emergency Disposal")
                    QMessageBox.information(self, "Purged", "Batch deleted successfully.")
                    self.load_inventory_disposal_data()
            except Exception as e:
                QMessageBox.critical(self, "Server Error", str(e))
