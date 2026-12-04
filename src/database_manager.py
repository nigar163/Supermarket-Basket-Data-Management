"""Creates the database and puts cleaned records into it."""
# sqlite3 is used to create and query the database.
import sqlite3
# Path is used to create the database folder.
from pathlib import Path

# This SQL string creates all tables and indexes.
SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    member_id INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS items (
    item_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    item_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id      INTEGER NOT NULL,
    purchase_date  TEXT NOT NULL,
    UNIQUE (member_id, purchase_date),
    FOREIGN KEY (member_id) REFERENCES members(member_id)
);

CREATE TABLE IF NOT EXISTS basket_items (
    transaction_id INTEGER NOT NULL,
    item_id        INTEGER NOT NULL,
    quantity       INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    PRIMARY KEY (transaction_id, item_id),
    FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id),
    FOREIGN KEY (item_id) REFERENCES items(item_id)
);

CREATE INDEX IF NOT EXISTS idx_tx_member ON transactions(member_id);
CREATE INDEX IF NOT EXISTS idx_tx_date   ON transactions(purchase_date);
CREATE INDEX IF NOT EXISTS idx_bi_item   ON basket_items(item_id);
"""


class DatabaseManager:
    def __init__(self, db_path):
        # Save the database path as a Path object.
        self.db_path = Path(db_path)
        # Make the parent folder if it is missing.
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # Open the SQLite database.
        self.conn = sqlite3.connect(self.db_path)
        # Turn on foreign-key checking.
        self.conn.execute("PRAGMA foreign_keys = ON")

    def create_tables(self):
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def reset(self):
        """Delete old tables and make fresh empty tables."""
        # Delete dependent tables before their parent tables.
        for table in ("basket_items", "transactions", "items", "members"):
            self.conn.execute(f"DROP TABLE IF EXISTS {table}")
        self.conn.commit()
        self.create_tables()

    def load_records(self, records):
        """Put cleaned records into the database."""
        cur = self.conn.cursor()

        members = sorted({r["Member_number"] for r in records})
        items = sorted({r["itemDescription"] for r in records})
        baskets = sorted({(r["Member_number"], r["Date"].isoformat()) for r in records})

        cur.executemany(
            "INSERT OR IGNORE INTO members(member_id) VALUES (?)",
            [(m,) for m in members],
        )
        cur.executemany(
            "INSERT OR IGNORE INTO items(item_name) VALUES (?)",
            [(name,) for name in items],
        )
        cur.executemany(
            "INSERT OR IGNORE INTO transactions(member_id, purchase_date) VALUES (?, ?)",
            baskets,
        )

        item_ids = dict(cur.execute("SELECT item_name, item_id FROM items"))
        tx_ids = {
            (m, d): t
            for t, m, d in cur.execute(
                "SELECT transaction_id, member_id, purchase_date FROM transactions"
            )
        }

        rows = [
            (
                tx_ids[(r["Member_number"], r["Date"].isoformat())],
                item_ids[r["itemDescription"]],
                r["quantity"],
            )
            for r in records
        ]
        cur.executemany(
            "INSERT OR IGNORE INTO basket_items(transaction_id, item_id, quantity) VALUES (?, ?, ?)",
            rows,
        )
        self.conn.commit()

    def table_counts(self):
        counts = {}
        for table in ("members", "items", "transactions", "basket_items"):
            counts[table] = self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        counts["total_units"] = self.conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM basket_items"
        ).fetchone()[0]
        return counts

    def close(self):
        self.conn.close()
