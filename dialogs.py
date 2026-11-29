"""Popup windows: name lists (clients, categories), order editor, purchase order window."""
from pathlib import Path
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QTableWidget, QTableWidgetItem, QListWidget,
    QListWidgetItem, QLineEdit, QPlainTextEdit, QPushButton, QComboBox, QDateEdit, QDoubleSpinBox,
    QLabel, QMessageBox, QDialogButtonBox, QHeaderView, QFileDialog)
from db import PRIORITIES, STATUSES, money

ID_ROLE = Qt.ItemDataRole.UserRole  # hidden slot in a table/list cell where we keep the DB id


# ---------- small helpers ----------
def date_edit(days_from_today=0):
    edit = QDateEdit(QDate.currentDate().addDays(days_from_today))
    edit.setCalendarPopup(True)  # click -> calendar
    return edit


def iso(edit):
    """QDateEdit -> 'YYYY-MM-DD' text for the database."""
    return edit.date().toString(Qt.DateFormat.ISODate)


def from_iso(text):
    return QDate.fromString(text, Qt.DateFormat.ISODate)


def preview(text, length=150):
    """Whole mail in one short line: split() eats newlines and repeated spaces."""
    return " ".join(text.split())[:length]


def po_label(po):
    """How a zamówienie is shown in lists: '#3 · 2026-11-29 · Dzień dobry, zamawiamy...'"""
    return f"#{po['id']} · {po['received_date']} · {preview(po['email_text'], 60) or po['attachment']}"


def save_cancel_buttons(dialog):
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.save)
    buttons.rejected.connect(dialog.reject)
    return buttons


class NameListDialog(QDialog):
    """List of names + 'add' field + optional 'remove' button. Used for clients and categories.
    load/add/remove are FUNCTIONS passed in (like function pointers in C++)."""

    def __init__(self, title, load, add, remove=None, parent=None):
        super().__init__(parent)  # call QDialog's own constructor first
        self.load, self.add_func, self.remove_func = load, add, remove
        self.setWindowTitle(title)
        self.resize(400, 400)

        self.list = QListWidget()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Nowa nazwa")
        add_btn = QPushButton("Dodaj")
        add_btn.clicked.connect(self.add)          # signal -> slot: clicking calls self.add
        self.name.returnPressed.connect(self.add)  # Enter works too

        form = QHBoxLayout()
        form.addWidget(self.name)
        form.addWidget(add_btn)
        layout = QVBoxLayout(self)  # passing self = this layout belongs to the dialog
        layout.addWidget(self.list)
        layout.addLayout(form)
        if remove:
            remove_btn = QPushButton("Usuń zaznaczone")
            remove_btn.clicked.connect(self.remove)
            layout.addWidget(remove_btn)
        self.refresh()

    def refresh(self):
        self.list.clear()
        for row in self.load():
            item = QListWidgetItem(row["name"])
            item.setData(ID_ROLE, row["id"])
            self.list.addItem(item)

    def add(self):
        name = self.name.text().strip()
        if not name:
            return
        if not self.add_func(name):
            QMessageBox.warning(self, "Błąd", f"„{name}” już jest na liście.")
            return
        self.name.clear()
        self.refresh()

    def remove(self):
        item = self.list.currentItem()
        if item is None:
            return
        answer = QMessageBox.question(
            self, "Usuń", f"Usunąć „{item.text()}” z listy?\nIstniejące zlecenia się nie zmienią.")
        if answer == QMessageBox.StandardButton.Yes:
            self.remove_func(item.data(ID_ROLE))
            self.refresh()


class OrderDialog(QDialog):
    """Create (order_id=None) or edit an order (zlecenie) together with its cost estimate."""

    def __init__(self, db, order_id=None, parent=None):
        super().__init__(parent)
        self.db = db
        self.order_id = order_id
        self.categories = db.categories()
        self.setWindowTitle("Nowe zlecenie" if order_id is None else "Edycja zlecenia")
        self.resize(750, 650)

        # --- order fields ---
        self.number = QLabel("(nadany przy zapisie)")
        self.client = QComboBox()
        for c in db.clients():
            self.client.addItem(c["name"], c["id"])  # 2nd arg = hidden data (the DB id)
        self.tool_name = QLineEdit()
        self.title = QLineEdit()
        self.received = date_edit()
        self.start = date_edit()
        self.due = date_edit(14)
        self.priority = QComboBox()
        self.priority.addItems(PRIORITIES)
        self.priority.setCurrentIndex(1)
        self.status = QComboBox()
        self.status.addItems(STATUSES)
        self.po = QComboBox()  # link to the client's zamówienie (optional, can be set later)
        self.po.addItem("(brak — można połączyć później)", None)
        for po in db.purchase_orders():
            self.po.addItem(po_label(po), po["id"])

        form = QFormLayout()
        form.addRow("Numer:", self.number)
        form.addRow("Zamówienie:", self.po)
        form.addRow("Klient:", self.client)
        form.addRow("Nazwa wewn. narzędzia:", self.tool_name)
        form.addRow("Opis (opcjonalnie):", self.title)
        form.addRow("Przyjęcie zlecenia:", self.received)
        form.addRow("Rozpoczęcie prac:", self.start)
        form.addRow("Planowane zakończenie:", self.due)
        form.addRow("Priorytet:", self.priority)
        form.addRow("Status:", self.status)

        # --- cost estimate lines: category | description | amount ---
        self.items = QTableWidget(0, 3)
        self.items.setHorizontalHeaderLabels(["Kategoria", "Opis", "Kwota [zł]"])
        self.items.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.items.setColumnWidth(0, 190)
        self.items.setColumnWidth(2, 150)  # room for amounts like 100 000,00
        add_btn = QPushButton("+ Pozycja")
        # lambda: 'clicked' sends a True/False argument; without lambda it would land in category_id
        add_btn.clicked.connect(lambda: self.add_item_row())
        del_btn = QPushButton("− Usuń pozycję")
        del_btn.clicked.connect(self.remove_item_row)
        self.total = QLabel()
        item_buttons = QHBoxLayout()
        item_buttons.addWidget(add_btn)
        item_buttons.addWidget(del_btn)
        item_buttons.addStretch()
        item_buttons.addWidget(self.total)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("Kosztorys:"))
        layout.addWidget(self.items)
        layout.addLayout(item_buttons)
        layout.addWidget(save_cancel_buttons(self))

        if order_id is None:
            for c in self.categories:  # start with one row per category
                self.add_item_row(c["id"])
        else:
            self.load()
        self.update_total()

    def load(self):
        order, items = self.db.get_order(self.order_id)
        self.number.setText(order["number"])
        if self.client.findData(order["client_id"]) < 0:  # archived client: still show it here
            self.client.addItem(order["client"], order["client_id"])
        self.client.setCurrentIndex(self.client.findData(order["client_id"]))
        self.tool_name.setText(order["tool_name"])
        self.title.setText(order["title"])
        self.received.setDate(from_iso(order["received_date"]))
        self.start.setDate(from_iso(order["start_date"]))
        self.due.setDate(from_iso(order["due_date"]))
        self.priority.setCurrentIndex(order["priority"])
        self.status.setCurrentIndex(order["status"])
        if order["po_id"] is not None:
            self.po.setCurrentIndex(self.po.findData(order["po_id"]))
        for item in items:
            self.add_item_row(item["category_id"], item["description"], item["amount_gr"])

    def add_item_row(self, category_id=None, description="", amount_gr=0):
        row = self.items.rowCount()
        self.items.insertRow(row)
        category = QComboBox()
        for c in self.categories:
            category.addItem(c["name"], c["id"])
        if category_id is not None:
            category.setCurrentIndex(category.findData(category_id))
        amount = QDoubleSpinBox()
        amount.setRange(0, 100_000_000)
        amount.setDecimals(2)
        amount.setValue(amount_gr / 100)
        amount.valueChanged.connect(self.update_total)
        self.items.setCellWidget(row, 0, category)  # a widget living inside a table cell
        self.items.setItem(row, 1, QTableWidgetItem(description))
        self.items.setCellWidget(row, 2, amount)

    def remove_item_row(self):
        row = self.items.currentRow()
        if row < 0:
            row = self.items.rowCount() - 1  # nothing selected -> remove the last row
        if row >= 0:
            self.items.removeRow(row)
            self.update_total()

    def collect_items(self):
        """Read the table -> [(category_id, description, amount_gr), ...]; skips empty rows."""
        result = []
        for row in range(self.items.rowCount()):
            category_id = self.items.cellWidget(row, 0).currentData()
            description = self.items.item(row, 1).text().strip()
            amount_gr = round(self.items.cellWidget(row, 2).value() * 100)  # zł (float) -> grosze (int)
            if amount_gr or description:
                result.append((category_id, description, amount_gr))
        return result

    def update_total(self, *_):  # *_ swallows the value the signal sends - we don't need it
        self.total.setText(f"Razem: {money(sum(item[2] for item in self.collect_items()))}")

    def save(self):
        tool_name = self.tool_name.text().strip()
        if not tool_name:
            QMessageBox.warning(self, "Brak danych", "Wpisz nazwę wewnętrzną narzędzia.")
            return
        if self.due.date() < self.start.date():
            QMessageBox.warning(self, "Zły termin", "Planowane zakończenie jest przed rozpoczęciem prac.")
            return
        data = {
            "client_id": self.client.currentData(),
            "tool_name": tool_name,
            "title": self.title.text().strip(),
            "received_date": iso(self.received),
            "start_date": iso(self.start),
            "due_date": iso(self.due),
            "priority": self.priority.currentIndex(),
            "status": self.status.currentIndex(),
            "po_id": self.po.currentData(),  # None when "(brak)" is selected
        }
        self.db.save_order(self.order_id, data, self.collect_items())
        self.accept()  # close the dialog with result "Accepted"


class PurchaseOrderDialog(QDialog):
    """Client's order (zamówienie): paste the e-mail text and/or drop a PDF.
    Zlecenia are linked to it from the zlecenie window (field "Zamówienie")."""

    def __init__(self, db, po_id=None, parent=None):
        super().__init__(parent)
        self.db = db
        self.po_id = po_id
        self.attachment = ""   # stored PDF name (inside the attachments folder)
        self.new_file = None   # PDF picked/dropped in this window, copied only when saving
        self.setWindowTitle("Nowe zamówienie" if po_id is None else f"Zamówienie #{po_id}")
        self.resize(650, 500)
        self.setAcceptDrops(True)  # the whole window accepts a dropped PDF

        self.linked = QLabel("Zlecenia: brak — połączysz je w oknie zlecenia (pole „Zamówienie”)")
        self.email = QPlainTextEdit()
        self.email.setPlaceholderText("Wklej tutaj treść maila z zamówieniem (Ctrl+V)…")
        self.email.setAcceptDrops(False)  # dropped files go to the window, not into the text
        self.file_label = QLabel("Brak PDF — przeciągnij plik na to okno albo kliknij „Wybierz PDF…”")
        pick_btn = QPushButton("Wybierz PDF…")
        pick_btn.clicked.connect(self.pick_file)
        file_row = QHBoxLayout()
        file_row.addWidget(self.file_label, stretch=1)
        file_row.addWidget(pick_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(self.linked)
        layout.addWidget(QLabel("Treść maila:"))
        layout.addWidget(self.email)
        layout.addLayout(file_row)
        layout.addWidget(save_cancel_buttons(self))
        if po_id is not None:
            self.load()

    def load(self):
        po = self.db.get_purchase_order(self.po_id)
        if po["numbers"]:
            self.linked.setText(f"Zlecenia: {po['numbers']}")
        self.email.setPlainText(po["email_text"])
        self.attachment = po["attachment"]
        if self.attachment:
            self.file_label.setText(f"PDF: {self.attachment}")

    def set_file(self, path):
        self.new_file = path
        self.file_label.setText(f"PDF: {Path(path).name}")

    def pick_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "PDF zamówienia", "", "PDF (*.pdf)")
        if path:
            self.set_file(path)

    # Qt calls these two methods by itself during drag & drop (we override QDialog's versions)
    def dragEnterEvent(self, event):
        if any(url.toLocalFile().lower().endswith(".pdf") for url in event.mimeData().urls()):
            event.acceptProposedAction()  # shows the "drop allowed" cursor

    def dropEvent(self, event):
        pdfs = [url.toLocalFile() for url in event.mimeData().urls() if url.toLocalFile().lower().endswith(".pdf")]
        self.set_file(pdfs[0])

    def save(self):
        email_text = self.email.toPlainText().strip()
        if not email_text and not self.new_file and not self.attachment:
            QMessageBox.warning(self, "Brak danych", "Wklej treść maila albo dodaj plik PDF.")
            return
        if self.new_file:
            self.attachment = self.db.store_attachment(self.new_file)
        self.db.save_purchase_order(self.po_id, {
            "email_text": email_text,
            "attachment": self.attachment,
        })
        self.accept()
