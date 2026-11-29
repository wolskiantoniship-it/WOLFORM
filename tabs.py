"""The two tabs of the main window: Zlecenia (orders) and Zamówienia (client orders: e-mail / PDF)."""
import os
from datetime import date
from pathlib import Path
from PySide6.QtCore import QUrl, QProcess
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QComboBox, QCheckBox, QLabel, QTableWidget,
    QTableWidgetItem, QAbstractItemView, QHeaderView, QMessageBox)
from db import PRIORITIES, STATUSES, DONE, money
from dialogs import OrderDialog, PurchaseOrderDialog, ID_ROLE, preview

# Light background colors, so black text stays readable.
GREEN, YELLOW, ORANGE, RED, BLUE, GRAY = "#d9f2d9", "#fff2b3", "#ffe0b3", "#f8c8c8", "#cfe2ff", "#e0e0e0"
PRIORITY_COLORS = [GREEN, YELLOW, RED]   # Niski, Średni, Wysoki
STATUS_COLORS = [BLUE, ORANGE, GRAY]     # Nowe, W realizacji, Zakończone

# Sumatra installs per-user (AppData\Local) or for all users (Program Files)
SUMATRA_PATHS = [Path(os.environ.get(var, "")) / "SumatraPDF" / "SumatraPDF.exe"
                 for var in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)")]


def open_pdf(path):
    """Open a PDF in Sumatra PDF; if Sumatra is not installed, use the system's default viewer."""
    sumatra = next((p for p in SUMATRA_PATHS if p.exists()), None)
    if sumatra:
        QProcess.startDetached(str(sumatra), [str(path)])  # detached = keeps running on its own
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def deadline_color(due_iso, status):
    if status == DONE:
        return GRAY
    days_left = (date.fromisoformat(due_iso) - date.today()).days
    if days_left < 0:
        return RED      # overdue
    if days_left <= 3:
        return ORANGE   # due soon
    return GREEN        # on track


def add_buttons(layout, buttons):
    """buttons = [(text, function), ...] -> QPushButtons added to the layout."""
    for text, slot in buttons:
        button = QPushButton(text)
        button.clicked.connect(slot)
        layout.addWidget(button)


def make_table(columns, stretch_column):
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)  # edit only via dialogs
    table.verticalHeader().hide()
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)  # takes the free space
    return table


def fill_row(table, row, record_id, values, color=None):
    for col, value in enumerate(values):
        item = QTableWidgetItem(value)
        if color:
            item.setBackground(QColor(color))
            item.setForeground(QColor("black"))  # stays readable in Windows dark mode too
        table.setItem(row, col, item)
    table.item(row, 0).setData(ID_ROLE, record_id)  # hide the DB id in the first cell


def selected_id(table):
    row = table.currentRow()
    return table.item(row, 0).data(ID_ROLE) if row >= 0 else None


class OrdersTab(QWidget):
    COLUMNS = ["Numer", "Klient", "Narzędzie", "Opis", "Przyjęte", "Start", "Termin",
               "Priorytet", "Status", "Zamówienie", "Kosztorys"]

    def __init__(self, db, on_change):
        super().__init__()
        self.db = db
        self.on_change = on_change  # MainWindow's function: "data changed, refresh everything"
        self.month = None           # set by MainWindow: 'YYYY-MM', or None = all months

        bar = QHBoxLayout()
        add_buttons(bar, [("Nowe zlecenie", self.new_order), ("Edytuj", self.edit_order)])
        bar.addStretch()  # empty space pushes the next widgets to the right
        bar.addWidget(QLabel("Kolory wg:"))
        self.color_mode = QComboBox()
        self.color_mode.addItems(["priorytetu", "statusu", "terminu"])
        self.color_mode.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.color_mode)
        self.show_done = QCheckBox("Pokaż zakończone")
        self.show_done.toggled.connect(self.refresh)
        bar.addWidget(self.show_done)

        self.table = make_table(self.COLUMNS, stretch_column=3)
        self.table.cellDoubleClicked.connect(self.edit_order)
        layout = QVBoxLayout(self)
        layout.addLayout(bar)
        layout.addWidget(self.table)

    def refresh(self, *_):  # *_ swallows the arguments signals send - not needed here
        orders = self.db.orders(self.show_done.isChecked(), self.month)
        mode = self.color_mode.currentIndex()
        self.table.setRowCount(len(orders))
        for row, o in enumerate(orders):
            if mode == 0:
                color = PRIORITY_COLORS[o["priority"]]
            elif mode == 1:
                color = STATUS_COLORS[o["status"]]
            else:
                color = deadline_color(o["due_date"], o["status"])
            fill_row(self.table, row, o["id"], [
                o["number"], o["client"], o["tool_name"], o["title"], o["received_date"],
                o["start_date"], o["due_date"], PRIORITIES[o["priority"]], STATUSES[o["status"]],
                f"#{o['po_id']}" if o["po_id"] else "", money(o["total_gr"])], color)

    def new_order(self):
        if not self.db.clients():
            QMessageBox.information(self, "Brak klientów", "Najpierw dodaj klienta (przycisk Klienci).")
            return
        if OrderDialog(self.db, None, self).exec():  # exec() waits until the dialog closes
            self.on_change()

    def edit_order(self, *_):
        order_id = selected_id(self.table)
        if order_id is None:
            QMessageBox.information(self, "Edycja", "Zaznacz zlecenie na liście.")
            return
        if OrderDialog(self.db, order_id, self).exec():
            self.on_change()


class PurchaseOrdersTab(QWidget):
    COLUMNS = ["Nr", "Data", "Zlecenia", "Klient", "PDF", "Treść maila"]

    def __init__(self, db, on_change):
        super().__init__()
        self.db = db
        self.on_change = on_change
        self.month = None

        bar = QHBoxLayout()
        add_buttons(bar, [("Nowe zamówienie", self.new_po), ("Pokaż / edytuj", self.edit_po),
                          ("Otwórz PDF", self.open_po_pdf)])
        bar.addStretch()
        self.table = make_table(self.COLUMNS, stretch_column=5)
        self.table.cellDoubleClicked.connect(self.edit_po)
        layout = QVBoxLayout(self)
        layout.addLayout(bar)
        layout.addWidget(self.table)

    def refresh(self, *_):
        rows = self.db.purchase_orders(self.month)
        self.table.setRowCount(len(rows))
        for row, p in enumerate(rows):
            fill_row(self.table, row, p["id"], [
                f"#{p['id']}", p["received_date"], p["numbers"] or "— brak —", p["clients"] or "",
                "tak" if p["attachment"] else "", preview(p["email_text"])])

    def new_po(self):
        if PurchaseOrderDialog(self.db, None, self).exec():
            self.on_change()

    def edit_po(self, *_):
        po_id = selected_id(self.table)
        if po_id is None:
            QMessageBox.information(self, "Zamówienie", "Zaznacz zamówienie na liście.")
            return
        if PurchaseOrderDialog(self.db, po_id, self).exec():
            self.on_change()

    def open_po_pdf(self):
        po_id = selected_id(self.table)
        if po_id is None:
            QMessageBox.information(self, "Zamówienie", "Zaznacz zamówienie na liście.")
            return
        name = self.db.get_purchase_order(po_id)["attachment"]
        path = self.db.files_dir / name
        if not name or not path.exists():
            QMessageBox.information(self, "Brak PDF", "To zamówienie nie ma pliku PDF.")
            return
        open_pdf(path)
