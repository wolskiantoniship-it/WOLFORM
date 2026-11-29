"""Self-check of the database logic. Run: .venv\\Scripts\\python test_db.py"""
import sqlite3
import tempfile
from pathlib import Path
from db import Database, money

db = Database(":memory:")  # temporary DB in RAM, nothing touches wolform.db

assert db.add_client("Kowalski")
assert db.add_client("Kowalski") is False  # client names are unique
assert db.add_client("Nowak")
kowalski, nowak = (c["id"] for c in db.clients())
cat = db.categories()[0]["id"]
assert len(db.categories()) == 5


def order(client_id, received, status=0, po_id=None):
    return {"client_id": client_id, "tool_name": "T", "title": "", "received_date": received,
            "start_date": received, "due_date": received, "priority": 1, "status": status, "po_id": po_id}


# numbering: one counter for the whole firm, 5 digits
a = db.save_order(None, order(kowalski, "2026-01-15"), [(cat, "blacha", 12345)])
b = db.save_order(None, order(nowak, "2026-02-03"), [(cat, "", 500)])
c = db.save_order(None, order(kowalski, "2026-02-20", status=2), [])
assert [db.get_order(i)[0]["number"] for i in (a, b, c)] == ["00001", "00002", "00003"]

# editing replaces the cost estimate lines, total is summed in SQL
db.save_order(a, {**order(kowalski, "2026-01-15"), "tool_name": "T2"}, [(cat, "", 100), (cat, "", 250)])
o, items = db.get_order(a)
assert o["tool_name"] == "T2" and len(items) == 2
assert next(r for r in db.orders() if r["id"] == a)["total_gr"] == 350

# finished orders hidden unless asked; month filter
assert c not in [r["id"] for r in db.orders()]
assert [r["id"] for r in db.orders(show_finished=True, month="2026-02")] == [b, c]
assert db.totals_by_category("2026-01")[0]["total_gr"] == 350
assert db.totals_by_category()[0]["total_gr"] == 850

# purchase orders: added on their own (dated automatically), zlecenia linked to them later
po = db.save_purchase_order(None, {"email_text": "Zamawiam", "attachment": ""})
assert db.get_purchase_order(po)["numbers"] is None  # nothing linked yet
db.save_order(a, order(kowalski, "2026-01-15", po_id=po), [])
db.save_order(b, order(nowak, "2026-02-03", po_id=po), [])
linked = db.get_purchase_order(po)
assert sorted(linked["numbers"].split(", ")) == ["00001", "00002"]  # one zamówienie, two zlecenia
assert sorted(linked["clients"].split(",")) == ["Kowalski", "Nowak"]
db.save_order(b, order(nowak, "2026-02-03", po_id=None), [])  # unlink
assert db.get_purchase_order(po)["numbers"] == "00001"
assert db.purchase_orders(month="1999-01") == []
assert db.months()[0] == db.get_purchase_order(po)["received_date"][:7]  # today's month is newest

# archiving a client keeps its orders
db.archive_client(kowalski)
assert [cl["name"] for cl in db.clients()] == ["Nowak"]
assert db.get_order(a)[0]["client"] == "Kowalski"

with tempfile.TemporaryDirectory() as tmp:
    # an unknown-format database file is refused instead of crashing later
    unknown = Path(tmp) / "unknown.db"
    con = sqlite3.connect(unknown)
    con.execute("CREATE TABLE clients (id INTEGER)")
    con.close()
    try:
        Database(unknown)
        raise AssertionError("unknown database should be refused")
    except RuntimeError:
        pass

    # a v1 file (link stored on the zamówienie) is upgraded to v2 (link stored on the zlecenie)
    v1 = Path(tmp) / "v1.db"
    con = sqlite3.connect(v1)
    con.executescript("""
        CREATE TABLE clients (id INTEGER PRIMARY KEY, name TEXT, active INTEGER DEFAULT 1);
        CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, number TEXT, client_id INTEGER, tool_name TEXT,
            title TEXT, received_date TEXT, start_date TEXT, due_date TEXT, priority INTEGER, status INTEGER);
        CREATE TABLE quote_items (id INTEGER PRIMARY KEY, order_id INTEGER, category_id INTEGER,
            description TEXT, amount_gr INTEGER);
        CREATE TABLE purchase_orders (id INTEGER PRIMARY KEY, order_id INTEGER, received_date TEXT,
            email_text TEXT, attachment TEXT);
        INSERT INTO clients VALUES (1, 'Kowalski', 1);
        INSERT INTO orders VALUES (1, '00001', 1, 'T', '', '2026-11-01', '2026-11-01', '2026-11-09', 1, 0);
        INSERT INTO orders VALUES (2, '00002', 1, 'T', '', '2026-11-01', '2026-11-01', '2026-11-09', 1, 0);
        INSERT INTO purchase_orders VALUES (7, 2, '2026-11-02', 'mail', '');
        PRAGMA user_version = 1;""")
    con.close()
    upgraded = Database(v1)
    assert upgraded.con.execute("PRAGMA user_version").fetchone()[0] == 2
    assert [o["po_id"] for o in upgraded.orders()] == [None, 7]  # the old link survived, reversed
    assert upgraded.get_purchase_order(7)["email_text"] == "mail"
    assert (Path(tmp) / "v1.backup_before_upgrade.db").exists()  # backup made before upgrading
    upgraded.con.close()

assert money(12345) == "123,45 zł"
assert money(123456789) == "1 234 567,89 zł"
print("OK - all checks passed")
