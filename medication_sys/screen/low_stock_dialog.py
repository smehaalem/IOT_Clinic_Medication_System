import os
import sys

_MED_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ROOT_DIR = os.path.dirname(_MED_DIR)
for _path in (_MED_DIR, _ROOT_DIR):
    if _path not in sys.path:
        sys.path.append(_path)

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QPushButton
)
from PyQt5.QtCore import Qt

import app_theme as theme
from inventory_check import fetch_low_stock_medicines


class LowStockReportDialog(QDialog):
    """
    Low Stock Inventory Report.

    Shows the same data as inventory_check.show_low_stock_table() - medicines
    whose 'Total Valid Quantity' is below 'Minimum Required' in the Medicines
    Catalog - in the application's own window style.
    """

    COLUMNS = (("Barcode", "Barcode"), ("Name", "Medicine Name"), ("Quantity", "Valid Quantity"))

    def __init__(self, parent=None, data=None):
        super().__init__(parent)
        self.setWindowTitle("Low Stock Inventory Report")
        theme.prepare_dialog(self)
        self.resize(theme.px(760), theme.px(520))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(theme.px(24), theme.px(20), theme.px(24), theme.px(20))
        layout.setSpacing(theme.px(12))

        layout.addWidget(theme.make_label("Low Stock Report", "title"))
        layout.addWidget(theme.make_label(
            "Medicines whose valid quantity is below the minimum required in the catalog.",
            "subtitle", word_wrap=True
        ))

        self.status = theme.make_status_label()
        layout.addWidget(self.status)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels([title for _, title in self.COLUMNS])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        theme.style_table(self.table)
        # Cells are centred in this report, so centre the headers too.
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignCenter)
        layout.addWidget(self.table, stretch=1)

        buttons = QHBoxLayout()
        buttons.addStretch()
        close_btn = QPushButton("Close Report")
        theme.style(close_btn, variant="secondary")
        close_btn.setMinimumWidth(theme.px(180))
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

        self.load(fetch_low_stock_medicines() if data is None else data)

    @staticmethod
    def _display(value):
        """Display text: 18 not 18.0, 'Prednisone' not ['Prednisone'],
        the barcode not {'text': ...} (display only)."""
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return theme.clean_display(value)

    def load(self, data):
        self.table.setRowCount(0)
        for row, item in enumerate(data or []):
            self.table.insertRow(row)
            for column, (key, _) in enumerate(self.COLUMNS):
                cell = QTableWidgetItem(self._display(item.get(key, "")))
                cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, column, cell)

        count = self.table.rowCount()
        if count:
            theme.set_status(self.status, f"{count} medicine(s) below the minimum required.", "error")
        else:
            # fetch_low_stock_medicines() also returns [] when Airtable is unreachable,
            # so this message does not claim stock is fine.
            theme.set_status(self.status, "No low-stock medicines found.", "muted")
