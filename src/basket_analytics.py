"""Gets analytics numbers from the database."""

WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


class BasketAnalytics:
    def __init__(self, conn):
        # Save the database connection supplied by the program.
        self.conn = conn

    @staticmethod
    def _rows(cursor):
        # Use the SQL column names as dictionary keys.
        names = [d[0] for d in cursor.description]
        # Convert every returned row into a normal Python dictionary.
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def summary(self):
        """Headline numbers for the whole dataset."""
        # Run several SQL counts and date lookups in one query.
        baskets, members, items, lines, units, first, last = self.conn.execute("""
            SELECT (SELECT COUNT(*) FROM transactions),
                   (SELECT COUNT(DISTINCT member_id) FROM transactions),
                   (SELECT COUNT(DISTINCT item_id) FROM basket_items),
                   (SELECT COUNT(*) FROM basket_items),
                   (SELECT COALESCE(SUM(quantity), 0) FROM basket_items),
                   (SELECT MIN(purchase_date) FROM transactions),
                   (SELECT MAX(purchase_date) FROM transactions)""").fetchone()
        return {
            "total_records": lines,
            "total_baskets": baskets,
            "active_members": members,
            "distinct_items_sold": items,
            "total_units": units,
            "first_purchase": first or "n/a",
            "last_purchase": last or "n/a",
            "avg_items_per_basket": round(lines / baskets, 2) if baskets else 0,
            "avg_units_per_basket": round(units / baskets, 2) if baskets else 0,
        }

    def top_items(self, n=10):
        # Sum unit quantities and order by the largest totals first.
        return self._rows(self.conn.execute("""
            SELECT i.item_name, SUM(b.quantity) AS units, COUNT(*) AS baskets
            FROM basket_items b JOIN items i ON i.item_id = b.item_id
            GROUP BY i.item_id
            ORDER BY units DESC, i.item_name LIMIT ?""", (n,)))

    def least_items(self, n=10):
        # Sum unit quantities and order by the smallest totals first.
        return self._rows(self.conn.execute("""
            SELECT i.item_name, SUM(b.quantity) AS units, COUNT(*) AS baskets
            FROM basket_items b JOIN items i ON i.item_id = b.item_id
            GROUP BY i.item_id
            ORDER BY units ASC, i.item_name LIMIT ?""", (n,)))

    def most_active_members(self, n=10):
        # Count baskets and units for each member.
        return self._rows(self.conn.execute("""
            SELECT t.member_id, COUNT(DISTINCT t.transaction_id) AS baskets,
                   SUM(b.quantity) AS units
            FROM transactions t JOIN basket_items b ON b.transaction_id = t.transaction_id
            GROUP BY t.member_id
            ORDER BY baskets DESC, units DESC, t.member_id LIMIT ?""", (n,)))

    def basket_size_distribution(self):
        """How many baskets contain 1, 2, 3 ... different items."""
        return self._rows(self.conn.execute("""
            SELECT size AS basket_size, COUNT(*) AS baskets FROM (
                SELECT transaction_id, COUNT(*) AS size
                FROM basket_items GROUP BY transaction_id)
            GROUP BY size ORDER BY size"""))

    def baskets_per_month(self):
        # Take yyyy-mm from the purchase date and group by month.
        return self._rows(self.conn.execute("""
            SELECT substr(purchase_date, 1, 7) AS month, COUNT(*) AS baskets
            FROM transactions GROUP BY month ORDER BY month"""))

    def busiest_weekdays(self):
        """Baskets per day of week, Monday first."""
        rows = self.conn.execute("""
            SELECT CAST(strftime('%w', purchase_date) AS INTEGER) AS d, COUNT(*)
            FROM transactions GROUP BY d""").fetchall()
        counts = {d: n for d, n in rows}
        order = [1, 2, 3, 4, 5, 6, 0]
        return [{"weekday": WEEKDAYS[d], "baskets": counts.get(d, 0)} for d in order]
