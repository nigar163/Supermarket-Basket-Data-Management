"""SqlConsole: lets the user run read-only SQL queries from the menu.

Safety (two layers):
  1. Only a single SELECT / WITH / EXPLAIN QUERY PLAN SELECT statement is accepted.
  2. SQLite's own `PRAGMA query_only` switch is turned on while the query runs, so
     even a query that slipped past layer 1 could not change the data.
"""
import re
import sqlite3

from .activity_logger import NullLogger

MAX_QUERY_LENGTH = 2000
ALLOWED_START = re.compile(r"^\s*(select|with|explain\s+query\s+plan\s+select)\b", re.IGNORECASE)
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|reindex)\b",
    re.IGNORECASE)

# Titles and SQL shown in the "example queries" menu (the same ideas as sql/example_queries.sql).
EXAMPLE_QUERIES = [
    ("Top 10 items by units purchased",
     "SELECT i.item_name, SUM(b.quantity) AS units, COUNT(*) AS baskets "
     "FROM basket_items b JOIN items i ON i.item_id = b.item_id "
     "GROUP BY i.item_id ORDER BY units DESC, i.item_name LIMIT 10"),
    ("10 least purchased items",
     "SELECT i.item_name, SUM(b.quantity) AS units "
     "FROM basket_items b JOIN items i ON i.item_id = b.item_id "
     "GROUP BY i.item_id ORDER BY units ASC, i.item_name LIMIT 10"),
    ("Most active members (baskets per member)",
     "SELECT member_id, COUNT(*) AS baskets FROM transactions "
     "GROUP BY member_id ORDER BY baskets DESC, member_id LIMIT 10"),
    ("Monthly basket activity",
     "SELECT substr(purchase_date, 1, 7) AS month, COUNT(*) AS baskets "
     "FROM transactions GROUP BY month ORDER BY month"),
    ("Basket size distribution (different items per basket)",
     "SELECT size AS basket_size, COUNT(*) AS baskets FROM ("
     "SELECT transaction_id, COUNT(*) AS size FROM basket_items GROUP BY transaction_id) "
     "GROUP BY size ORDER BY size"),
    ("Baskets with 6 or more different items",
     "SELECT transaction_id, COUNT(*) AS different_items FROM basket_items "
     "GROUP BY transaction_id HAVING COUNT(*) >= 6 "
     "ORDER BY different_items DESC, transaction_id LIMIT 10"),
    ("Item pairs bought together most often (self-join)",
     "SELECT a.item_name AS item_a, c.item_name AS item_b, COUNT(*) AS baskets_together "
     "FROM basket_items x JOIN basket_items y "
     "ON x.transaction_id = y.transaction_id AND x.item_id < y.item_id "
     "JOIN items a ON a.item_id = x.item_id JOIN items c ON c.item_id = y.item_id "
     "GROUP BY x.item_id, y.item_id ORDER BY baskets_together DESC LIMIT 10"),
    ("Customers who bought whole milk also bought...",
     "SELECT i.item_name, COUNT(*) AS baskets_together FROM basket_items m "
     "JOIN items mi ON mi.item_id = m.item_id AND mi.item_name = 'whole milk' "
     "JOIN basket_items o ON o.transaction_id = m.transaction_id AND o.item_id <> m.item_id "
     "JOIN items i ON i.item_id = o.item_id "
     "GROUP BY i.item_id ORDER BY baskets_together DESC LIMIT 5"),
    ("Index check: how SQLite searches by member (EXPLAIN QUERY PLAN)",
     "EXPLAIN QUERY PLAN SELECT * FROM transactions WHERE member_id = 1808"),
]


class SqlConsole:
    def __init__(self, conn, logger=None, max_rows=50):
        self.conn = conn
        self.log = logger or NullLogger()
        self.max_rows = max_rows

    @staticmethod
    def examples():
        return EXAMPLE_QUERIES

    @staticmethod
    def validate(sql):
        """Return the cleaned query, or raise ValueError explaining why it is refused."""
        query = str(sql).strip().rstrip(";").strip()
        if not query:
            raise ValueError("The query is empty.")
        if len(query) > MAX_QUERY_LENGTH:
            raise ValueError(f"The query is too long (maximum {MAX_QUERY_LENGTH} characters).")
        if ";" in query:
            raise ValueError("Only one SQL statement at a time is allowed.")
        if not ALLOWED_START.match(query):
            raise ValueError("Only SELECT queries are allowed here.")
        if FORBIDDEN.search(query):
            raise ValueError("This console is read-only: it cannot change data or the schema.")
        return query

    def run(self, sql):
        """Run a read-only query. Returns (column names, rows as dictionaries, was_truncated)."""
        query = self.validate(sql)
        self.conn.execute("PRAGMA query_only = ON")
        try:
            cursor = self.conn.execute(query)
            columns = self._unique([d[0] for d in cursor.description or []])
            fetched = cursor.fetchmany(self.max_rows + 1)
            cursor.close()
        except sqlite3.Error as err:
            self.log.warning(f"SQL rejected: {query} ({err})")
            raise ValueError(f"SQL error: {err}") from None
        finally:
            self.conn.execute("PRAGMA query_only = OFF")
        truncated = len(fetched) > self.max_rows
        rows = [dict(zip(columns, row)) for row in fetched[:self.max_rows]]
        self.log.info(f"SQL ran: {query} -> {len(rows)} row(s)")
        return columns, rows, truncated

    @staticmethod
    def _unique(names):
        """Make duplicate column names unique (a, a_2, ...) so no value is lost."""
        seen, result = {}, []
        for name in names:
            seen[name] = seen.get(name, 0) + 1
            result.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
        return result
