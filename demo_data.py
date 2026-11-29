"""Fills an EMPTY database with sample data for a demo.
Run once: .venv\\Scripts\\python demo_data.py   (optional argument: path to another .db file)"""
import sys
from datetime import date, timedelta
from pathlib import Path
from db import Database

db = Database(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("wolform.db"))
if db.orders(show_finished=True):
    raise SystemExit("Baza ma już zlecenia - nic nie dodaję.")

for name in ["Kowalski Meble", "Nowak Budownictwo", "Wiśniewski Serwis"]:
    db.add_client(name)
client = {c["name"]: c["id"] for c in db.clients()}
category = {c["name"]: c["id"] for c in db.categories()}
today = date.today()


def day(offset):
    return str(today + timedelta(offset))  # 'YYYY-MM-DD'


# zamówienia first (the "parent"); zlecenia are linked to them below
po = [db.save_purchase_order(None, {"attachment": "", "email_text": text}) for text in [
    "Dzień dobry,\nzamawiamy wykrojnik WK-12 oraz tłocznik T-40 zgodnie z ofertą.\nPozdrawiamy, Kowalski Meble",
    "Dzień dobry,\nproszę o wykonanie przyrządu spawalniczego PS-3.\nNowak Budownictwo",
    "Dzień dobry,\nzapytanie o termin wykonania formy F-09.\nWiśniewski Serwis",  # no zlecenie yet
]]

# client, tool, received/start/due (days from today), priority, status, zamówienie, cost estimate in zł
SAMPLES = [
    ("Kowalski Meble", "Wykrojnik WK-12", -45, -40, -2, 2, 1, po[0], {"Obróbka mechaniczna": 8400, "Montaż": 1200, "Zakupy": 2300}),
    ("Nowak Budownictwo", "Przyrząd spawalniczy PS-3", -38, -30, 25, 2, 1, po[1], {"Obróbka mechaniczna": 22000, "Kooperacja zewnętrzna": 9500, "Transport": 800}),
    ("Wiśniewski Serwis", "Forma wtryskowa F-07", -50, -45, -10, 0, 2, None, {"Obróbka mechaniczna": 15600, "Zakupy": 4100}),
    ("Kowalski Meble", "Tłocznik T-40", -8, -5, 2, 1, 1, po[0], {"Obróbka mechaniczna": 5100, "Montaż": 900, "Transport": 250}),
    ("Nowak Budownictwo", "Uchwyt obróbkowy U-2", -2, 0, 14, 0, 0, None, {"Zakupy": 1600, "Montaż": 700}),
]
for client_name, tool, received, start, due, priority, status, po_id, quote in SAMPLES:
    db.save_order(None, {
        "client_id": client[client_name], "tool_name": tool, "title": "",
        "received_date": day(received), "start_date": day(start), "due_date": day(due),
        "priority": priority, "status": status, "po_id": po_id,
    }, [(category[name], "", zl * 100) for name, zl in quote.items()])
print("Dodano dane demo.")
