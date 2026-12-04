"""Tests for the menu (driven by scripted input), the read-only SQL console,
the cleaned-records pager and the dataset refresh. Run from the project folder with:

    python -m unittest discover -s tests -v
"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

# Add the project folder so src modules can be imported.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.algorithm_service import CoOccurrenceGraph
from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.report_exporter import ReportExporter
from src.sql_console import SqlConsole
from src.user_interface import UserInterface
from src.visualisation_service import VisualisationService
from test_system import build_db, cleaned


class Script:
    """Stands in for input(): returns the prepared answers one by one, then ends the session."""

    def __init__(self, answers, transcript):
        self.answers = list(answers)
        self.transcript = transcript

    def __call__(self, prompt=""):
        self.transcript.append(prompt)
        if not self.answers:
            raise EOFError
        answer = self.answers.pop(0)
        self.transcript.append(f"<<{answer}>>")
        return answer


class _Quiet:
    def info(self, message): pass
    def warning(self, message): pass
    def error(self, message): pass


class MenuTestCase(unittest.TestCase):
    def setUp(self):
        self.db = build_db(cleaned())          # 2 baskets, 4 records
        self.tmp = tempfile.TemporaryDirectory()
        self.out_dir = Path(self.tmp.name)
        self.repo = BasketRepository(self.db.conn)
        self.analytics = BasketAnalytics(self.db.conn)
        self.refresh_calls = 0

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, answers, refresh_fn="default"):
        """Run the menu with scripted answers and return everything that was printed."""
        transcript = []
        if refresh_fn == "default":
            refresh_fn = self._fake_refresh
        ui = UserInterface(
            self.repo, self.analytics,
            lambda: CoOccurrenceGraph.from_connection(self.db.conn),
            VisualisationService(self.out_dir), ReportExporter(self.out_dir),
            logger=_Quiet(), search_limit=20,
            input_fn=Script(answers, transcript), output_fn=transcript.append,
            sql_console=SqlConsole(self.db.conn), refresh_fn=refresh_fn)
        ui.run()
        return "\n".join(transcript)

    def _fake_refresh(self):
        self.refresh_calls += 1
        return {"cleaning": {"rows_in": 8, "baskets": 2}, "tables": {"members": 2}}


class MenuTests(MenuTestCase):
    def test_exit_and_end_of_input(self):
        self.assertIn("Goodbye", self.session(["0"]))
        self.assertIn("Goodbye", self.session([]))          # input ends -> clean exit

    def test_view_cleaned_records(self):
        text = self.session(["2", "", "0"])
        self.assertIn("Cleaned records 1-4 of 4", text)
        self.assertIn("1_20150105", text)

    def test_cleaned_records_paging_next_and_previous(self):
        for member in range(100, 120):                              # 20 more records -> 24 in total
            self.repo.add_purchase(member, "2015-03-01", "bread")
        text = self.session(["2", "n", "p", "", "0"])
        self.assertIn("Cleaned records 16-24 of 24", text)          # 'n' moved to page 2
        self.assertEqual(text.count("Cleaned records 1-15 of 24"), 2)   # first view + back via 'p'
        text = self.session(["2", "n", "n", "", "0"])
        self.assertIn("this is the last page", text)                # cannot go past the end

    def test_search_filters_through_the_menu(self):
        # Search menu: 1 member, 2 item, 3 date range, 4 basket ID, 5 month, 6 year, 7 basket size
        self.assertIn("whole milk x2", self.session(["3", "1", "1", "0", "0"]))
        self.assertIn("butter", self.session(["3", "2", "butter", "0", "0"]))
        self.assertIn("whole milk x2", self.session(["3", "3", "05-01-2015", "06-01-2015", "0", "0"]))
        self.assertIn("whole milk x2", self.session(["3", "5", "2015-01", "0", "0"]))
        self.assertIn("whole milk x2", self.session(["3", "6", "2015", "0", "0"]))
        self.assertIn("whole milk x2", self.session(["3", "7", "2", "0", "0"]))
        self.assertIn("(no results)", self.session(["3", "5", "2020-01", "0", "0"]))
        self.assertIn("(no results)", self.session(["3", "7", "5", "0", "0"]))

    def test_invalid_filter_input_is_rejected_and_asked_again(self):
        text = self.session(["3", "5", "01-2015", "2015-01", "0", "0"])
        self.assertIn("Month must look like", text)
        self.assertIn("whole milk x2", text)
        text = self.session(["3", "6", "15", "2015", "0", "0"])
        self.assertIn("Year must be a four-digit", text)
        text = self.session(["3", "3", "banana", "05-01-2015", "06-01-2015", "0", "0"])
        self.assertIn("Date must look like", text)

    def test_export_filtered_baskets_writes_every_match(self):
        for day in range(1, 26):                                    # 25 baskets for one member
            self.repo.add_purchase(50, f"2015-03-{day:02d}", "bread")
        text = self.session(["11", "2", "1", "50", "0"])
        self.assertIn("Wrote 25 baskets", text)                     # more than the 20-row screen limit
        with open(self.out_dir / "filtered_baskets.csv", newline="", encoding="utf-8") as f:
            self.assertEqual(len(list(csv.DictReader(f))), 25)

    def test_sql_example_and_custom_query(self):
        text = self.session(["7", "1", "1", "2", "SELECT COUNT(*) AS n FROM transactions", "0", "0"])
        self.assertIn("SQL: SELECT i.item_name", text)         # example query is shown
        self.assertIn("bread", text)
        self.assertRegex(text, r"(?m)^  n\n  -\n  2$")          # custom query result: n = 2

    def test_sql_console_refuses_changes(self):
        text = self.session(["7", "2", "DELETE FROM items", "2", "SELECT 1; DROP TABLE items",
                             "2", "pragma query_only = OFF", "0", "0"])
        self.assertIn("Only SELECT queries are allowed", text)
        self.assertIn("Only one SQL statement", text)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0], 3)

    def test_add_update_delete_flow(self):
        self.session(["4", "9", "10-02-2015", "bread", "2", "0"])            # create (new member)
        tx = self.repo.find_by_member(9)[0]["transaction_id"]
        self.assertEqual(self.repo.get_basket(tx)["lines"], [{"item_name": "bread", "quantity": 2}])

        self.session(["5", str(tx), "1", "bread", "7", "0"])                 # update quantity
        self.assertEqual(self.repo.get_basket(tx)["lines"][0]["quantity"], 7)

        self.session(["6", str(tx), "2", "n", "0"])                          # delete, say no
        self.assertIsNotNone(self.repo.get_basket(tx))
        self.session(["6", str(tx), "2", "y", "0"])                          # delete, say yes
        self.assertIsNone(self.repo.get_basket(tx))

    def test_add_unknown_item_needs_confirmation(self):
        self.session(["4", "9", "10-02-2015", "caviar", "n", "0"])           # decline new item
        self.assertFalse(self.repo.item_exists("caviar"))
        self.session(["4", "9", "10-02-2015", "caviar", "y", "1", "0"])      # accept new item
        self.assertTrue(self.repo.item_exists("caviar"))

    def test_refresh_dataset(self):
        text = self.session(["1", "y", "0"])
        self.assertEqual(self.refresh_calls, 1)
        self.assertIn("Dataset refreshed", text)
        self.session(["1", "n", "0"])                                        # cancelled
        self.assertEqual(self.refresh_calls, 1)

    def test_refresh_failure_is_reported(self):
        def broken():
            raise FileNotFoundError("Dataset not found")
        text = self.session(["1", "y", "0"], refresh_fn=broken)
        self.assertIn("Could not refresh the dataset", text)
        self.assertIn("Goodbye", text)

    def test_related_items_analytics_charts_export(self):
        text = self.session(["9", "1", "bread", "0", "0"])
        self.assertIn("whole milk", text)
        self.assertIn("Confidence", text)
        self.session(["8", "1", "0", "0"])
        self.session(["10", "n", "0"])                                       # 'n' = do not open a browser
        self.assertTrue((self.out_dir / "dashboard.html").exists())
        self.session(["11", "1", "0"])                                       # standard analytics reports
        self.assertTrue((self.out_dir / "analytics_summary.txt").exists())


class SqlConsoleTests(unittest.TestCase):
    def setUp(self):
        self.db = build_db(cleaned())
        self.console = SqlConsole(self.db.conn, max_rows=2)

    def test_run_select(self):
        columns, rows, truncated = self.console.run("SELECT item_name FROM items ORDER BY item_name;")
        self.assertEqual(columns, ["item_name"])
        self.assertEqual([r["item_name"] for r in rows], ["bread", "butter"])
        self.assertTrue(truncated)                                # 3 items, limit is 2

    def test_all_examples_run(self):
        for title, query in self.console.examples():
            columns, rows, _ = self.console.run(query)
            self.assertTrue(columns, title)

    def test_refuses_anything_but_one_select(self):
        for bad in ["", "   ", "DELETE FROM items", "UPDATE items SET item_name='x'",
                    "DROP TABLE items", "SELECT 1; SELECT 2", "PRAGMA table_info(items)",
                    "INSERT INTO members VALUES (5)", "SELECT * FROM items; DROP TABLE items",
                    "WITH x AS (SELECT 1) DELETE FROM items", "x" * 3000]:
            with self.assertRaises(ValueError, msg=bad[:30]):
                self.console.run(bad)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0], 3)

    def test_sql_errors_become_value_errors_and_writes_work_afterwards(self):
        with self.assertRaises(ValueError):
            self.console.run("SELECT * FROM no_such_table")
        self.assertEqual(self.db.conn.execute("PRAGMA query_only").fetchone()[0], 0)  # switched back off
        self.db.conn.execute("INSERT INTO members(member_id) VALUES (77)")            # app can still write
        self.db.conn.commit()

    def test_explain_and_duplicate_column_names(self):
        columns, rows, _ = self.console.run("EXPLAIN QUERY PLAN SELECT * FROM transactions WHERE member_id = 1")
        self.assertIn("detail", columns)
        columns, _, _ = self.console.run("SELECT 1 AS a, 2 AS a")
        self.assertEqual(columns, ["a", "a_2"])


class RecordsAndSummaryTests(unittest.TestCase):
    def setUp(self):
        self.db = build_db(cleaned())
        self.repo = BasketRepository(self.db.conn)

    def test_records_paging(self):
        self.assertEqual(self.repo.count_records(), 4)
        page1 = self.repo.list_records(2, 0)
        page2 = self.repo.list_records(2, 2)
        self.assertEqual([(r["member_id"], r["item_name"]) for r in page1],
                         [(1, "bread"), (1, "whole milk")])
        self.assertEqual([(r["member_id"], r["item_name"]) for r in page2],
                         [(2, "bread"), (2, "butter")])
        self.assertEqual(page1[0]["basket_id"], "1_20150105")
        self.assertEqual(page1[1]["quantity"], 2)

    def test_summary_has_total_records(self):
        self.assertEqual(BasketAnalytics(self.db.conn).summary()["total_records"], 4)


if __name__ == "__main__":
    unittest.main()
