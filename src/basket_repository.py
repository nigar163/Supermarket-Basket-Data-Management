"""Functions for searching and changing baskets."""
# difflib finds close spelling matches for item names.
import difflib
# sqlite3 is imported to catch database integrity errors.
import sqlite3

from .activity_logger import NullLogger

# This SELECT joins basket, member and item information.
BASKET_SELECT = """
SELECT t.transaction_id, t.member_id, t.purchase_date,
       GROUP_CONCAT(CASE WHEN b.quantity > 1
                         THEN i.item_name || ' x' || b.quantity
                         ELSE i.item_name END, ', ') AS items,
       SUM(b.quantity) AS units
FROM transactions t
JOIN basket_items b ON b.transaction_id = t.transaction_id
JOIN items i ON i.item_id = b.item_id
"""
BASKET_TAIL = """
GROUP BY t.transaction_id
ORDER BY t.purchase_date DESC, t.transaction_id DESC
LIMIT ?
"""

# Insert a basket item, or increase its quantity if it already exists.
UPSERT_LINE = """
INSERT INTO basket_items(transaction_id, item_id, quantity) VALUES (?, ?, ?)
ON CONFLICT(transaction_id, item_id)
DO UPDATE SET quantity = quantity + excluded.quantity
"""


class BasketRepository:
    def __init__(self, conn, logger=None):
        # Keep the SQLite connection for all future queries.
        self.conn = conn
        # Save a real logger or use the do-nothing logger.
        self.log = logger or NullLogger()

    # Helper functions
    @staticmethod
    def _rows(cursor):
        # Read SQL result column names.
        names = [d[0] for d in cursor.description]
        # Convert each row to a dictionary.
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def _item_id(self, item_name):
        row = self.conn.execute(
            "SELECT item_id FROM items WHERE item_name = ?", (item_name,)
        ).fetchone()
        return row[0] if row else None

    # Read functions
    def get_basket(self, transaction_id):
        """Return one basket with its item lines, or None if it does not exist."""
        # First read the basket header fields.
        header = self._rows(self.conn.execute(
            "SELECT transaction_id, member_id, purchase_date "
            "FROM transactions WHERE transaction_id = ?", (transaction_id,)))
        if not header:
            return None
        basket = header[0]
        basket["lines"] = self._rows(self.conn.execute(
            "SELECT i.item_name, b.quantity FROM basket_items b "
            "JOIN items i ON i.item_id = b.item_id "
            "WHERE b.transaction_id = ? ORDER BY i.item_name", (transaction_id,)))
        return basket

    def find_by_member(self, member_id, limit=20):
        # Add a member filter to the common basket SELECT.
        sql = BASKET_SELECT + " WHERE t.member_id = ? " + BASKET_TAIL
        return self._rows(self.conn.execute(sql, (member_id, limit)))

    def find_by_item(self, item_name, limit=20):
        # Find all baskets containing at least one matching item.
        sql = BASKET_SELECT + """
            WHERE t.transaction_id IN (
                SELECT b2.transaction_id FROM basket_items b2
                JOIN items i2 ON i2.item_id = b2.item_id
                WHERE i2.item_name = ?) """ + BASKET_TAIL
        return self._rows(self.conn.execute(sql, (item_name, limit)))

    def find_by_date_range(self, start_iso, end_iso, limit=20):
        # Match purchase dates between the two inclusive ISO dates.
        sql = BASKET_SELECT + " WHERE t.purchase_date BETWEEN ? AND ? " + BASKET_TAIL
        return self._rows(self.conn.execute(sql, (start_iso, end_iso, limit)))

    def find_by_month(self, month, limit=20):
        """Return baskets for a yyyy-mm month."""
        sql = BASKET_SELECT + " WHERE substr(t.purchase_date, 1, 7) = ? " + BASKET_TAIL
        return self._rows(self.conn.execute(sql, (month, limit)))

    def find_by_year(self, year, limit=20):
        """Return baskets for a four-digit year."""
        sql = BASKET_SELECT + " WHERE substr(t.purchase_date, 1, 4) = ? " + BASKET_TAIL
        return self._rows(self.conn.execute(sql, (str(year), limit)))

    def find_by_basket_size(self, basket_size, limit=20):
        """Return baskets containing an exact number of distinct items."""
        sql = BASKET_SELECT + """
            WHERE t.transaction_id IN (
                SELECT transaction_id
                FROM basket_items
                GROUP BY transaction_id
                HAVING COUNT(*) = ?)
        """ + BASKET_TAIL
        return self._rows(self.conn.execute(sql, (basket_size, limit)))

    def count_records(self):
        # One record = one item line inside one basket.
        return self.conn.execute("SELECT COUNT(*) FROM basket_items").fetchone()[0]

    def list_records(self, limit=15, offset=0):
        """Cleaned records in the same order as data/cleaned_baskets.csv (for paging)."""
        sql = """
            SELECT t.member_id, t.purchase_date, i.item_name, b.quantity,
                   t.member_id || '_' || replace(t.purchase_date, '-', '') AS basket_id
            FROM basket_items b
            JOIN transactions t ON t.transaction_id = b.transaction_id
            JOIN items i ON i.item_id = b.item_id
            ORDER BY t.purchase_date, t.member_id, i.item_name
            LIMIT ? OFFSET ?"""
        return self._rows(self.conn.execute(sql, (limit, offset)))

    def member_exists(self, member_id):
        return self.conn.execute(
            "SELECT 1 FROM members WHERE member_id = ?", (member_id,)
        ).fetchone() is not None

    def item_exists(self, item_name):
        return self._item_id(item_name) is not None

    def list_items(self):
        return [r[0] for r in self.conn.execute(
            "SELECT item_name FROM items ORDER BY item_name")]

    def suggest_items(self, text, n=3):
        """Closest existing item names to what the user typed (helps with typos)."""
        return difflib.get_close_matches(text, self.list_items(), n=n, cutoff=0.6)

    # Create functions
    def add_purchase(self, member_id, date_iso, item_name, quantity=1, allow_new_item=False):
        """Add an item to the member's basket for that date (creating it if needed).

        If the item is already in that basket, the quantity is increased.
        Unknown items are rejected unless allow_new_item is True (stops typos
        silently creating new products).
        """
        item_id = self._item_id(item_name)
        if item_id is None and not allow_new_item:
            raise LookupError(f"Unknown item: {item_name}")
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO members(member_id) VALUES (?)", (member_id,))
            if item_id is None:
                item_id = self.conn.execute(
                    "INSERT INTO items(item_name) VALUES (?)", (item_name,)).lastrowid
            self.conn.execute(
                "INSERT OR IGNORE INTO transactions(member_id, purchase_date) VALUES (?, ?)",
                (member_id, date_iso))
            tx_id = self.conn.execute(
                "SELECT transaction_id FROM transactions "
                "WHERE member_id = ? AND purchase_date = ?",
                (member_id, date_iso)).fetchone()[0]
            self.conn.execute(UPSERT_LINE, (tx_id, item_id, quantity))
        self.log.info(f"CREATE basket={tx_id} member={member_id} date={date_iso} "
                      f"item={item_name} qty={quantity}")
        return tx_id

    # Update functions
    def update_quantity(self, transaction_id, item_name, new_quantity):
        with self.conn:
            cur = self.conn.execute(
                "UPDATE basket_items SET quantity = ? WHERE transaction_id = ? "
                "AND item_id = (SELECT item_id FROM items WHERE item_name = ?)",
                (new_quantity, transaction_id, item_name))
        if cur.rowcount == 0:
            raise LookupError("That item is not in that basket.")
        self.log.info(f"UPDATE basket={transaction_id} item={item_name} qty={new_quantity}")

    def replace_item(self, transaction_id, old_item, new_item):
        """Swap one item for another in a basket (quantities merge if both exist)."""
        old_id, new_id = self._item_id(old_item), self._item_id(new_item)
        if new_id is None:
            raise LookupError(f"Unknown item: {new_item}")
        with self.conn:
            row = None if old_id is None else self.conn.execute(
                "SELECT quantity FROM basket_items WHERE transaction_id = ? AND item_id = ?",
                (transaction_id, old_id)).fetchone()
            if row is None:
                raise LookupError("The item to replace is not in that basket.")
            if old_id != new_id:
                self.conn.execute(
                    "DELETE FROM basket_items WHERE transaction_id = ? AND item_id = ?",
                    (transaction_id, old_id))
                self.conn.execute(UPSERT_LINE, (transaction_id, new_id, row[0]))
        self.log.info(f"UPDATE basket={transaction_id} replaced {old_item} -> {new_item}")

    def update_basket_date(self, transaction_id, new_date_iso):
        try:
            with self.conn:
                cur = self.conn.execute(
                    "UPDATE transactions SET purchase_date = ? WHERE transaction_id = ?",
                    (new_date_iso, transaction_id))
        except sqlite3.IntegrityError:
            raise ValueError("That member already has a basket on that date.") from None
        if cur.rowcount == 0:
            raise LookupError("Basket not found.")
        self.log.info(f"UPDATE basket={transaction_id} date={new_date_iso}")

    # Delete functions
    def remove_item(self, transaction_id, item_name):
        """Remove one item from a basket. Returns True if the basket became empty
        and was deleted as well."""
        basket_deleted = False
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM basket_items WHERE transaction_id = ? "
                "AND item_id = (SELECT item_id FROM items WHERE item_name = ?)",
                (transaction_id, item_name))
            if cur.rowcount == 0:
                raise LookupError("That item is not in that basket.")
            left = self.conn.execute(
                "SELECT COUNT(*) FROM basket_items WHERE transaction_id = ?",
                (transaction_id,)).fetchone()[0]
            if left == 0:
                self.conn.execute(
                    "DELETE FROM transactions WHERE transaction_id = ?", (transaction_id,))
                basket_deleted = True
        self.log.info(f"DELETE basket={transaction_id} item={item_name} "
                      f"basket_deleted={basket_deleted}")
        return basket_deleted

    def delete_basket(self, transaction_id):
        with self.conn:
            self.conn.execute(
                "DELETE FROM basket_items WHERE transaction_id = ?", (transaction_id,))
            cur = self.conn.execute(
                "DELETE FROM transactions WHERE transaction_id = ?", (transaction_id,))
        if cur.rowcount == 0:
            raise LookupError("Basket not found.")
        self.log.info(f"DELETE basket={transaction_id} (whole basket)")
