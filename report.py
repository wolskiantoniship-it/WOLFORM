"""PDF report: cost estimate per category (chart) + list of orders. Real statistics: to be defined."""
from datetime import date
from PySide6.QtCharts import QChart, QHorizontalBarSeries, QBarSet, QBarCategoryAxis, QValueAxis
from PySide6.QtCore import Qt, QRectF, QMarginsF
from PySide6.QtGui import QPainter, QPdfWriter, QPageSize, QPageLayout, QFont
from PySide6.QtWidgets import QGraphicsScene
from db import STATUSES, money

ROW_H = 18
# (header, x position, max width) of each column in the order list
COLS = [("Numer", 0, 50), ("Klient", 55, 145), ("Narzędzie", 205, 215), ("Termin", 425, 75), ("Status", 505, 80)]


def category_chart(db, month, width, height):
    rows = db.totals_by_category(month)
    bars = QBarSet("Wartość [zł]")
    bars.append([row["total_gr"] / 100 for row in rows])
    series = QHorizontalBarSeries()  # horizontal bars: long category names fit on the left
    series.append(bars)
    chart = QChart()
    chart.setTitle("Kosztorys wg kategorii [zł]")
    chart.addSeries(series)
    categories = QBarCategoryAxis()
    categories.append([row["name"] for row in rows])
    chart.addAxis(categories, Qt.AlignmentFlag.AlignLeft)
    series.attachAxis(categories)
    values = QValueAxis()
    values.setLabelFormat("%.0f")
    values.setMin(0)
    chart.addAxis(values, Qt.AlignmentFlag.AlignBottom)
    series.attachAxis(values)
    chart.legend().hide()
    chart.resize(width, height)
    return chart


def export_pdf(db, path, month=None, label="wszystkie miesiące"):
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    writer.setResolution(96)  # 1 unit = 1 screen pixel, page ≈ 680 x 1010 inside the margins
    width = writer.width()

    painter = QPainter(writer)  # painter = "pen" that draws on the PDF page
    painter.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
    painter.drawText(0, 25, f"Wolform — raport: {label}")
    painter.setFont(QFont("Segoe UI", 8))
    painter.drawText(0, 45, f"wygenerowano {date.today():%d.%m.%Y}")

    # chart drawn as vectors (sharp at any zoom): put it in a scene and render the scene
    scene = QGraphicsScene()
    scene.addItem(category_chart(db, month, width, 320))
    scene.render(painter, QRectF(0, 60, width, 320), QRectF(0, 0, width, 320))

    # order list
    y = 420
    painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    for text, x, _ in COLS:
        painter.drawText(x, y, text)
    painter.drawText(QRectF(0, y - 13, width, ROW_H), Qt.AlignmentFlag.AlignRight, "Kosztorys")
    painter.setFont(QFont("Segoe UI", 9))
    total = 0
    for o in db.orders(show_finished=True, month=month):
        y += ROW_H
        if y > writer.height() - ROW_H:  # page full -> next page
            writer.newPage()
            y = 20
        values = [o["number"], o["client"], o["tool_name"], o["due_date"], STATUSES[o["status"]]]
        for text, (_, x, max_w) in zip(values, COLS):
            # elidedText cuts text that is too long and adds "…"
            painter.drawText(x, y, painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max_w))
        painter.drawText(QRectF(0, y - 13, width, ROW_H), Qt.AlignmentFlag.AlignRight, money(o["total_gr"]))
        total += o["total_gr"]
    painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    painter.drawText(QRectF(0, y + ROW_H - 13, width, ROW_H), Qt.AlignmentFlag.AlignRight, f"Razem: {money(total)}")
    painter.end()  # finishes and closes the PDF file
