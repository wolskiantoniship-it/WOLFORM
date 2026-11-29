"""Wolform - main window: top bar + tabs Zlecenia / Zamówienia. Start: start.bat"""
import sys
from datetime import date
from pathlib import Path
from PySide6.QtCore import QTranslator, QLibraryInfo
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QTabWidget,
    QFileDialog, QMessageBox)
from db import Database
from dialogs import NameListDialog
from report import export_pdf
from tabs import OrdersTab, PurchaseOrdersTab, add_buttons, open_pdf

VERSION = "1.0"
HERE = Path(__file__).parent  # folder of this file
MONTH_NAMES = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec",
               "sierpień", "wrzesień", "październik", "listopad", "grudzień"]


class MainWindow(QMainWindow):  # MainWindow inherits everything QMainWindow can do
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle(f"Wolform {VERSION}")
        self.resize(1300, 650)

        # --- top bar: admin actions + month filter (applies to both tabs and the report) ---
        bar = QHBoxLayout()
        add_buttons(bar, [("Klienci", self.open_clients), ("Kategorie kosztorysu", self.open_categories),
                          ("Raport PDF", self.make_report)])
        bar.addStretch()
        bar.addWidget(QLabel("Miesiąc:"))
        self.month_box = QComboBox()
        self.month_box.currentIndexChanged.connect(self.refresh_all)
        bar.addWidget(self.month_box)

        self.orders_tab = OrdersTab(db, self.refresh_all)  # pass OUR function to the tab
        self.po_tab = PurchaseOrdersTab(db, self.refresh_all)
        tabs = QTabWidget()
        tabs.addTab(self.orders_tab, "Zlecenia")
        tabs.addTab(self.po_tab, "Zamówienia")

        layout = QVBoxLayout()
        layout.addLayout(bar)
        layout.addWidget(tabs)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.refresh_all()

    def refresh_all(self, *_):
        """Rebuild the month list (new data may add a month), then refresh both tabs."""
        current = self.month_box.currentData()
        self.month_box.blockSignals(True)  # otherwise clear()/addItem() would call refresh_all again
        self.month_box.clear()
        self.month_box.addItem("Wszystkie", None)
        for month in self.db.months():  # 'YYYY-MM'
            year, number = month.split("-")
            self.month_box.addItem(f"{MONTH_NAMES[int(number) - 1]} {year}", month)
        self.month_box.setCurrentIndex(max(0, self.month_box.findData(current)))
        self.month_box.blockSignals(False)

        for tab in (self.orders_tab, self.po_tab):
            tab.month = self.month_box.currentData()
            tab.refresh()

    def open_clients(self):
        NameListDialog("Klienci", self.db.clients, self.db.add_client, self.db.archive_client, self).exec()
        self.refresh_all()

    def open_categories(self):
        NameListDialog("Kategorie kosztorysu", self.db.categories, self.db.add_category, parent=self).exec()

    def make_report(self):
        month = self.month_box.currentData()
        label = self.month_box.currentText() if month else "wszystkie miesiące"
        path, _ = QFileDialog.getSaveFileName(
            self, "Zapisz raport", f"raport_{month or date.today()}.pdf", "PDF (*.pdf)")
        if path:
            export_pdf(self.db, path, month, label)
            open_pdf(path)


def main():
    if sys.platform == "win32":
        import ctypes
        # Own taskbar group -> Windows shows OUR icon instead of the generic Python one
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Wolform.ERP")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(HERE / "icon.png")))  # QIcon reads .png, .ico, .svg...
    translator = QTranslator()  # Qt's own Polish texts: Zachowaj/Anuluj, Tak/Nie...
    translator.load("qtbase_pl", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
    app.installTranslator(translator)

    try:
        db = Database(HERE / "wolform.db")  # DB file next to main.py
    except RuntimeError as error:  # e.g. database file from an older version
        QMessageBox.critical(None, "Wolform", str(error))
        return 1
    window = MainWindow(db)
    window.show()
    return app.exec()  # event loop: waits for clicks until the window closes


if __name__ == "__main__":  # runs only when started directly, not when imported
    sys.exit(main())
