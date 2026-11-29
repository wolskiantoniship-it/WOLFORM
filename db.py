"""Database layer. ALL SQL and file storage live in this file, so moving from the local SQLite file
to a PostgreSQL server later touches only this file."""
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

# Stored in the DB as the list index (0, 1, 2...), shown in the UI as text.
PRIORITIES = ["Niski", "Średni", "Wysoki"]
STATUSES = ["Nowe", "W realizacji", "Zakończone"]
DONE = STATUSES.index("Zakończone")
DEFAULT_CATEGORIES = ["Obróbka mechaniczna", "Montaż", "Zakupy", "Transport", "Kooperacja zewnętrzna"]
SCHEMA_VERSION = 2  # bump when the schema changes, and add a migration step in Database.__init__

SCHEMA = """
CREATE TABLE clients (
    id     INTEGER PRIMARY KEY,
    name   TEXT NOT NULL UNIQUE,
    active INTEGER NOT NULL DEFAULT 1    -- 0 = archived ("deleted") client
);
CREATE TABLE categories (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE orders (                    -- zlecenia
    id            INTEGER PRIMARY KEY,
    number        TEXT NOT NULL UNIQUE,  -- 00001
    client_id     INTEGER NOT NULL REFERENCES clients(id),
    tool_name     TEXT NOT NULL,         -- internal tool name
    title         TEXT NOT NULL DEFAULT '',
    received_date TEXT NOT NULL,         -- ISO text 'YYYY-MM-DD' sorts and compares correctly
    start_date    TEXT NOT NULL,
    due_date      TEXT NOT NULL,
    priority      INTEGER NOT NULL,      -- index into PRIORITIES
    status        INTEGER NOT NULL,      -- index into STATUSES
    po_id         INTEGER REFERENCES purchase_orders(id)  -- zamówienie it belongs to; NULL = not linked yet
);
CREATE TABLE quote_items (               -- kosztorys lines
    id          INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    description TEXT NOT NULL DEFAULT '',
    amount_gr   INTEGER NOT NULL         -- money in grosze (1 zł = 100 gr): integers, never float
);
CREATE TABLE purchase_orders (           -- zamówienia: client's order (pasted e-mail or PDF)
    id            INTEGER PRIMARY KEY,
    received_date TEXT NOT NULL,         -- filled automatically with the day it was added
    email_text    TEXT NOT NULL DEFAULT '',
    attachment    TEXT NOT NULL DEFAULT ''  -- PDF file name inside the attachments folder
);
"""

# v1 -> v2: the link is reversed. v1: zamówienie -> zlecenie. v2: zlecenie -> zamówienie (one PO, many orders).
MIGRATE_1_TO_2 = """
BEGIN;
ALTER TABLE orders ADD COLUMN po_id INTEGER REFERENCES purchase_orders(id);
UPDATE orders SET po_id = (SELECT MAX(p.id) FROM purchase_orders p WHERE p.order_id = orders.id);
-- SQLite can't drop a column used in a foreign key, so: new table, copy rows, swap
CREATE TABLE purchase_orders_new (
    id            INTEGER PRIMARY KEY,
    received_date TEXT NOT NULL,
    email_text    TEXT NOT NULL DEFAULT '',
    attachment    TEXT NOT NULL DEFAULT ''
);
INSERT INTO purchase_orders_new SELECT id, received_date, email_text, attachment FROM purchase_orders;
DROP TABLE purchase_orders;
ALTER TABLE purchase_orders_new RENAME TO purchase_orders;
PRAGMA user_version = 2;
COMMIT;
"""

# Shared start of every purchase-order query: linked order numbers + clients glued into one text
PO_SELECT = """
    SELECT p.*, GROUP_CONCAT(o.number, ', ') AS numbers, GROUP_CONCAT(DISTINCT c.name) AS clients
    FROM purchase_orders p
    LEFT JOIN orders o ON o.po_id = p.id
    LEFT JOIN clients c ON c.id = o.client_id"""

# "? IS NULL OR ..." = filter is off when month is None. substr(date, 1, 7) = 'YYYY-MM'
MONTH_FILTER = "(? IS NULL OR substr({col}, 1, 7) = ?)"


def money(gr):
    """123456 -> '1 234,56 zł' (Polish format)."""
    return f"{gr / 100:,.2f} zł".replace(",", " ").replace(".", ",")


class Database:
    # ponytail: local SQLite file = one user at a time. Multi-user -> PostgreSQL on the server PC.
    def __init__(self, path):
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row            # rows behave like dicts: row["name"]
        self.con.execute("PRAGMA foreign_keys = ON")  # SQLite ignores REFERENCES unless this is on
        self.files_dir = Path(path).parent / "zalaczniki"

        version = self.con.execute("PRAGMA user_version").fetchone()[0]  # number stored inside the file
        is_empty = self.con.execute("SELECT 1 FROM sqlite_master").fetchone() is None
        if is_empty:
            self.con.executescript(SCHEMA + f"PRAGMA user_version = {SCHEMA_VERSION};")
            with self.con:
                self.con.executemany("INSERT INTO categories(name) VALUES (?)",
                                     [(name,) for name in DEFAULT_CATEGORIES])
        else:
            if version == 1:
                self._migrate(path, MIGRATE_1_TO_2)
                version = 2
            # next schema change: "if version == 2: self._migrate(path, MIGRATE_2_TO_3); version = 3"
            if version != SCHEMA_VERSION:
                self.con.close()
                raise RuntimeError(f"Plik bazy {path} ma wersję {version}, a program wymaga wersji {SCHEMA_VERSION}.")

    def _migrate(self, path, script):
        """Upgrade an old database file in place. Makes a backup copy first - never lose data."""
        if Path(path).exists():
            shutil.copy2(path, Path(path).with_suffix(".backup_before_upgrade.db"))
        self.con.execute("PRAGMA foreign_keys = OFF")  # we rebuild tables that other tables point to
        try:
            self.con.executescript(script)  # BEGIN ... COMMIT inside = all steps or none
        except sqlite3.Error:
            self.con.rollback()
            raise
        self.con.execute("PRAGMA foreign_keys = ON")

    def _insert_unique(self, sql, params):
        """Run an INSERT; return False (instead of crashing) when a UNIQUE value already exists."""
        try:
            with self.con:  # 'with' = transaction: commit on success, rollback on error
                self.con.execute(sql, params)
            return True
        except sqlite3.IntegrityError:
            return False

    # ---------- clients ----------
    def clients(self):
        """Active clients only - archived ones are hidden from lists."""
        return self.con.execute("SELECT * FROM clients WHERE active = 1 ORDER BY name").fetchall()

    def add_client(self, name):
        return self._insert_unique("INSERT INTO clients(name) VALUES (?)", (name,))

    def archive_client(self, client_id):
        # Soft delete: the client disappears from lists, but its orders keep their history.
        with self.con:
            self.con.execute("UPDATE clients SET active = 0 WHERE id = ?", (client_id,))

    # ---------- cost estimate categories ----------
    def categories(self):
        return self.con.execute("SELECT * FROM categories ORDER BY id").fetchall()

    def add_category(self, name):
        return self._insert_unique("INSERT INTO categories(name) VALUES (?)", (name,))

    # ---------- orders (zlecenia) ----------
    def next_order_number(self):
        """One counter for the whole firm: 00001, 00002, ..."""
        last = self.con.execute("SELECT MAX(CAST(number AS INTEGER)) FROM orders").fetchone()[0]
        return f"{(last or 0) + 1:05d}"  # :05d = pad with zeros to 5 digits

    def months(self):
        """Months ('YYYY-MM') that have any order or purchase order, newest first."""
        rows = self.con.execute("""
            SELECT substr(received_date, 1, 7) AS m FROM orders
            UNION
            SELECT substr(received_date, 1, 7) FROM purchase_orders
            ORDER BY m DESC""").fetchall()
        return [row["m"] for row in rows]

    def orders(self, show_finished=False, month=None):
        """Rows for the order table, with the cost estimate total summed by the database."""
        return self.con.execute(f"""
            SELECT o.id, o.number, c.name AS client, o.tool_name, o.title, o.received_date,
                   o.start_date, o.due_date, o.priority, o.status, o.po_id,
                   COALESCE(SUM(q.amount_gr), 0) AS total_gr
            FROM orders o
            JOIN clients c ON c.id = o.client_id
            LEFT JOIN quote_items q ON q.order_id = o.id
            WHERE (? OR o.status != ?) AND {MONTH_FILTER.format(col="o.received_date")}
            GROUP BY o.id
            ORDER BY o.due_date""", (show_finished, DONE, month, month)).fetchall()

    def get_order(self, order_id):
        order = self.con.execute("""
            SELECT o.*, c.name AS client
            FROM orders o JOIN clients c ON c.id = o.client_id
            WHERE o.id = ?""", (order_id,)).fetchone()
        items = self.con.execute(
            "SELECT * FROM quote_items WHERE order_id = ? ORDER BY id", (order_id,)).fetchall()
        return order, items

    def save_order(self, order_id, data, items):
        """order_id=None creates a new order.
        data = dict with keys: client_id, tool_name, title, received_date, start_date, due_date,
                               priority, status, po_id (None = not linked to a zamówienie)
        items = [(category_id, description, amount_gr), ...]"""
        with self.con:  # one transaction: order AND its items are saved together, or nothing is
            if order_id is None:
                # :name placeholders are filled from the dict by key
                cur = self.con.execute("""
                    INSERT INTO orders(number, client_id, tool_name, title, received_date,
                                       start_date, due_date, priority, status, po_id)
                    VALUES (:number, :client_id, :tool_name, :title, :received_date,
                            :start_date, :due_date, :priority, :status, :po_id)""",
                    {**data, "number": self.next_order_number()})  # {**a, k: v} = copy of dict a + one key
                order_id = cur.lastrowid
            else:
                self.con.execute("""
                    UPDATE orders SET client_id = :client_id, tool_name = :tool_name, title = :title,
                        received_date = :received_date, start_date = :start_date, due_date = :due_date,
                        priority = :priority, status = :status, po_id = :po_id
                    WHERE id = :id""", {**data, "id": order_id})
                self.con.execute("DELETE FROM quote_items WHERE order_id = ?", (order_id,))
            self.con.executemany("""
                INSERT INTO quote_items(order_id, category_id, description, amount_gr)
                VALUES (?, ?, ?, ?)""", [(order_id, *item) for item in items])
        return order_id

    # ---------- purchase orders (zamówienia) ----------
    def purchase_orders(self, month=None):
        """Zamówienia, newest first, each with its linked order numbers (or NULL if none yet)."""
        return self.con.execute(f"""{PO_SELECT}
            WHERE {MONTH_FILTER.format(col="p.received_date")}
            GROUP BY p.id
            ORDER BY p.received_date DESC, p.id DESC""", (month, month)).fetchall()

    def get_purchase_order(self, po_id):
        return self.con.execute(f"{PO_SELECT} WHERE p.id = ? GROUP BY p.id", (po_id,)).fetchone()

    def save_purchase_order(self, po_id, data):
        """po_id=None creates a new one (dated today). data keys: email_text, attachment"""
        with self.con:
            if po_id is None:
                cur = self.con.execute("""
                    INSERT INTO purchase_orders(received_date, email_text, attachment)
                    VALUES (date('now', 'localtime'), :email_text, :attachment)""", data)
                return cur.lastrowid
            self.con.execute("""
                UPDATE purchase_orders SET email_text = :email_text, attachment = :attachment
                WHERE id = :id""", {**data, "id": po_id})
            return po_id

    def store_attachment(self, source):
        """COPY a PDF into the attachments folder (the original stays). Returns the stored name."""
        self.files_dir.mkdir(exist_ok=True)
        name = f"{datetime.now():%Y%m%d_%H%M%S}_{Path(source).name}"  # time prefix = no name clashes
        shutil.copy2(source, self.files_dir / name)
        return name

    # ---------- statistics ----------
    def totals_by_category(self, month=None):
        return self.con.execute(f"""
            SELECT c.name, COALESCE(SUM(q.amount_gr), 0) AS total_gr
            FROM categories c
            LEFT JOIN quote_items q ON q.category_id = c.id AND q.order_id IN
                (SELECT id FROM orders o WHERE {MONTH_FILTER.format(col="o.received_date")})
            GROUP BY c.id ORDER BY c.id""", (month, month)).fetchall()
