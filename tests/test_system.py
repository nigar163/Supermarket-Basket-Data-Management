"""Unit tests (standard library unittest). Run from the project folder with:

    python -m unittest discover -s tests -v
"""
# csv reads exported CSV files during exporter tests.
import csv
# sqlite3 creates database connections and tests database errors.
import sqlite3
# sys lets the test add the project folder to Python's import path.
import sys
# tempfile creates temporary folders that are removed after tests.
import tempfile
# unittest provides the test classes and assert methods.
import unittest
# date is used to check cleaner date values.
from datetime import date
# Path is used to build and inspect temporary file paths.
from pathlib import Path

# Add the project folder so src modules can be imported.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Import every application class used in the tests.
from src.algorithm_service import CoOccurrenceGraph
from src.basket_analytics import BasketAnalytics
from src.basket_repository import BasketRepository
from src.data_cleaner import DataCleaner
from src.data_loader import DataLoader
from src.database_manager import DatabaseManager
from src.report_exporter import ReportExporter
from src.validators import (ValidationError, parse_date, parse_date_range,
                            parse_item_name, parse_member_id, parse_month,
                            parse_quantity, parse_year)

RAW = [
    # This is the raw test data copied as Python dictionaries.
    {"Member_number": "1", "Date": "05-01-2015", "itemDescription": "Whole Milk"},
    {"Member_number": "1", "Date": "05-01-2015", "itemDescription": "whole milk "},   # repeat -> qty 2
    {"Member_number": "1", "Date": "05-01-2015", "itemDescription": "bread"},
    {"Member_number": "2", "Date": "06-01-2015", "itemDescription": "bread"},
    {"Member_number": "2", "Date": "06-01-2015", "itemDescription": "butter"},
    {"Member_number": "3", "Date": "31-02-2015", "itemDescription": "bread"},       # invalid date
    {"Member_number": "abc", "Date": "01-01-2015", "itemDescription": "bread"},      # bad member
    {"Member_number": "4", "Date": "01-01-2015", "itemDescription": ""},             # missing item
]


def build_db(records):
    # Make an in-memory database so no test files are changed.
    db = DatabaseManager(":memory:")
    # Create the four required tables.
    db.create_tables()
    # Insert the supplied cleaned records.
    db.load_records(records)
    # Return the database manager for use in assertions.
    return db


def cleaned():
    # Use the standard cleaner to turn RAW into valid test records.
    return DataCleaner().clean(RAW)


class DataLoaderTests(unittest.TestCase):
    def test_missing_file(self):
        # A missing file should raise FileNotFoundError.
        with self.assertRaises(FileNotFoundError):
            DataLoader("no_such_file.csv", ["a"]).load()

    def test_missing_column(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            p.write_text("Member_number,Date\n1,01-01-2015\n")
            with self.assertRaises(ValueError):
                DataLoader(p, ["Member_number", "Date", "itemDescription"]).load()

    def test_loads_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            p.write_text("Member_number,Date,itemDescription\n1,01-01-2015,milk\n")
            rows = DataLoader(p, ["Member_number", "Date", "itemDescription"]).load()
            self.assertEqual(rows, [{"Member_number": "1", "Date": "01-01-2015",
                                     "itemDescription": "milk"}])


class DataCleanerTests(unittest.TestCase):
    def setUp(self):
        # Create and run the cleaner once for every cleaner test.
        self.cleaner = DataCleaner("%d-%m-%Y")
        self.records = self.cleaner.clean(RAW)
        self.report = self.cleaner.report

    def test_drops_invalid_rows(self):
        self.assertEqual(self.report["rows_dropped_missing"], 1)
        self.assertEqual(self.report["rows_dropped_invalid_date"], 1)
        self.assertEqual(self.report["rows_dropped_bad_member"], 1)

    def test_duplicates_become_quantity(self):
        milk = [r for r in self.records if r["itemDescription"] == "whole milk"]
        self.assertEqual(len(milk), 1)
        self.assertEqual(milk[0]["quantity"], 2)
        self.assertEqual(self.report["exact_duplicate_rows"], 1)

    def test_names_standardised(self):
        self.assertTrue(all(r["itemDescription"] == r["itemDescription"].strip().lower()
                            for r in self.records))

    def test_large_member_numbers_keep_integer_precision(self):
        member = 9007199254740993
        records = self.cleaner.clean([
            {"Member_number": str(member), "Date": "05-01-2015",
             "itemDescription": "bread"}
        ])
        self.assertEqual(records[0]["Member_number"], member)

    def test_dates_are_day_first(self):
        first = [r for r in self.records if r["Member_number"] == 1][0]
        self.assertEqual(first["Date"], date(2015, 1, 5))   # 5 January, not 1 May

    def test_basket_id_and_counts(self):
        self.assertEqual({r["basket_id"] for r in self.records}, {"1_20150105", "2_20150106"})
        self.assertEqual(self.report["baskets"], 2)
        self.assertEqual(self.report["total_units"], 5)


class ValidatorTests(unittest.TestCase):
    def test_member(self):
        self.assertEqual(parse_member_id(" 1808 "), 1808)
        for bad in ("abc", "0", "-3", "1.5", "", str(10 ** 10)):
            with self.assertRaises(ValidationError):
                parse_member_id(bad)

    def test_quantity(self):
        self.assertEqual(parse_quantity("3"), 3)
        with self.assertRaises(ValidationError):
            parse_quantity("101")

    def test_item(self):
        self.assertEqual(parse_item_name("  Whole Milk "), "whole milk")
        with self.assertRaises(ValidationError):
            parse_item_name("   ")

    def test_dates(self):
        self.assertEqual(parse_date("25-12-2015"), "2015-12-25")
        self.assertEqual(parse_date("2015-12-25"), "2015-12-25")
        with self.assertRaises(ValidationError):
            parse_date("31-02-2015")
        with self.assertRaises(ValidationError):
            parse_date_range("02-01-2015", "01-01-2015")

    def test_month_and_year_filters(self):
        self.assertEqual(parse_month("2015-01"), "2015-01")
        self.assertEqual(parse_year("2015"), 2015)
        with self.assertRaises(ValidationError):
            parse_month("01-2015")
        with self.assertRaises(ValidationError):
            parse_month("2015-1")
        with self.assertRaises(ValidationError):
            parse_year("15")


class DatabaseTests(unittest.TestCase):
    def test_table_counts(self):
        counts = build_db(cleaned()).table_counts()
        self.assertEqual(counts["members"], 2)
        self.assertEqual(counts["items"], 3)
        self.assertEqual(counts["transactions"], 2)
        self.assertEqual(counts["basket_items"], 4)
        self.assertEqual(counts["total_units"], 5)

    def test_reload_is_idempotent(self):
        db = build_db(cleaned())
        db.load_records(cleaned())
        self.assertEqual(db.table_counts()["basket_items"], 4)

    def test_foreign_keys_enforced(self):
        db = build_db(cleaned())
        with self.assertRaises(sqlite3.IntegrityError):
            db.conn.execute("INSERT INTO transactions(member_id, purchase_date) "
                            "VALUES (999, '2015-01-01')")

    def test_indexes_exist(self):
        db = build_db(cleaned())
        names = {r[0] for r in db.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertTrue({"idx_tx_member", "idx_tx_date", "idx_bi_item"} <= names)


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.db = build_db(cleaned())
        self.repo = BasketRepository(self.db.conn)

    def test_search(self):
        self.assertEqual(len(self.repo.find_by_member(1)), 1)
        self.assertEqual(len(self.repo.find_by_item("bread")), 2)
        self.assertEqual(len(self.repo.find_by_date_range("2015-01-06", "2015-01-31")), 1)
        self.assertEqual(self.repo.find_by_member(999), [])

    def test_month_year_and_basket_size_filters(self):
        self.assertEqual(len(self.repo.find_by_month("2015-01")), 2)
        self.assertEqual(len(self.repo.find_by_year(2015)), 2)
        self.assertEqual(len(self.repo.find_by_basket_size(2)), 2)
        self.assertEqual(self.repo.find_by_month("2020-01"), [])

    def test_create_new_basket_and_merge(self):
        tx = self.repo.add_purchase(1, "2015-02-01", "bread", 2)
        self.assertEqual(self.repo.get_basket(tx)["lines"][0]["quantity"], 2)
        self.repo.add_purchase(1, "2015-02-01", "bread", 3)       # same basket, same item
        self.assertEqual(self.repo.get_basket(tx)["lines"][0]["quantity"], 5)

    def test_create_new_member_and_unknown_item(self):
        with self.assertRaises(LookupError):
            self.repo.add_purchase(50, "2015-02-01", "caviar")
        self.repo.add_purchase(50, "2015-02-01", "caviar", allow_new_item=True)
        self.assertTrue(self.repo.member_exists(50))
        self.assertTrue(self.repo.item_exists("caviar"))

    def test_update(self):
        tx = self.repo.find_by_member(2)[0]["transaction_id"]
        self.repo.update_quantity(tx, "bread", 4)
        self.assertIn({"item_name": "bread", "quantity": 4}, self.repo.get_basket(tx)["lines"])
        self.repo.replace_item(tx, "bread", "butter")              # merges quantities
        self.assertEqual(self.repo.get_basket(tx)["lines"], [{"item_name": "butter", "quantity": 5}])
        with self.assertRaises(LookupError):
            self.repo.update_quantity(tx, "whole milk", 1)

    def test_update_date_conflict(self):
        self.repo.add_purchase(1, "2015-03-01", "bread")
        tx = self.repo.find_by_member(1)[0]["transaction_id"]
        with self.assertRaises(ValueError):
            self.repo.update_basket_date(tx, "2015-01-05" if tx != 1 else "2015-03-01")

    def test_delete(self):
        tx = self.repo.find_by_member(2)[0]["transaction_id"]
        self.assertFalse(self.repo.remove_item(tx, "bread"))
        self.assertTrue(self.repo.remove_item(tx, "butter"))       # basket now empty -> gone
        self.assertIsNone(self.repo.get_basket(tx))
        tx1 = self.repo.find_by_member(1)[0]["transaction_id"]
        self.repo.delete_basket(tx1)
        self.assertIsNone(self.repo.get_basket(tx1))
        with self.assertRaises(LookupError):
            self.repo.delete_basket(tx1)

    def test_sql_injection_is_inert(self):
        self.assertEqual(self.repo.find_by_item("x'; DROP TABLE items; --"), [])
        self.assertEqual(self.db.table_counts()["items"], 3)

    def test_suggest_items(self):
        self.assertIn("bread", self.repo.suggest_items("bred"))


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.a = BasketAnalytics(build_db(cleaned()).conn)

    def test_summary(self):
        s = self.a.summary()
        self.assertEqual((s["total_baskets"], s["active_members"], s["distinct_items_sold"]),
                         (2, 2, 3))
        self.assertEqual(s["total_units"], 5)
        self.assertEqual(s["avg_items_per_basket"], 2.0)

    def test_rankings(self):
        top = self.a.top_items(2)
        # bread (1+1 units) and whole milk (2 units) tie, so the alphabetical tie-break applies
        self.assertEqual([r["item_name"] for r in top], ["bread", "whole milk"])
        self.assertEqual(top[0]["units"], 2)
        self.assertEqual(self.a.least_items(1)[0]["item_name"], "butter")
        self.assertEqual(self.a.most_active_members(5)[0]["baskets"], 1)
        self.assertEqual(self.a.basket_size_distribution(), [{"basket_size": 2, "baskets": 2}])
        self.assertEqual(self.a.baskets_per_month(), [{"month": "2015-01", "baskets": 2}])

    def test_weekdays_always_seven(self):
        days = self.a.busiest_weekdays()
        self.assertEqual(len(days), 7)
        self.assertEqual(sum(d["baskets"] for d in days), 2)


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.g = CoOccurrenceGraph()
        for basket in (["a", "b", "c"], ["a", "b"], ["a", "c"], ["d"]):
            self.g.add_basket(basket)

    def test_structure(self):
        self.assertEqual(self.g.number_of_nodes(), 4)
        self.assertEqual(self.g.number_of_edges(), 3)
        self.assertEqual(self.g.weight("a", "b"), 2)
        self.assertEqual(self.g.weight("b", "a"), 2)          # undirected
        self.assertEqual(self.g.weight("a", "d"), 0)

    def test_duplicates_in_basket_count_once(self):
        g = CoOccurrenceGraph()
        g.add_basket(["x", "x", "y"])
        self.assertEqual(g.weight("x", "y"), 1)

    def test_related_items(self):
        rel = self.g.related_items("b", k=5)
        self.assertEqual(rel[0]["item"], "a")
        self.assertAlmostEqual(rel[0]["confidence"], 1.0)     # every b basket has a
        self.assertAlmostEqual(rel[0]["lift"], 1.0 / (3 / 4))  # a is in 3 of 4 baskets
        self.assertEqual(self.g.related_items("d"), [])
        self.assertEqual(self.g.related_items("zzz"), [])

    def test_top_pairs_and_recommend(self):
        self.assertEqual(self.g.top_pairs(1)[0]["together"], 2)
        rec = self.g.recommend(["b"], k=3)
        self.assertEqual([r["item"] for r in rec], ["a", "c"])
        self.assertNotIn("b", [r["item"] for r in rec])

    def test_from_connection(self):
        g = CoOccurrenceGraph.from_connection(build_db(cleaned()).conn)
        self.assertEqual(g.basket_count, 2)
        self.assertEqual(g.weight("bread", "butter"), 1)


class ExporterTests(unittest.TestCase):
    def test_export_csv_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            ex = ReportExporter(d)
            p = ex.export_csv("t", [{"a": 1, "b": "x"}])
            with open(p, newline="") as f:
                self.assertEqual(list(csv.DictReader(f)), [{"a": "1", "b": "x"}])
            self.assertTrue(ex.export_summary({"total_baskets": 2}).read_text().count("2") >= 1)

    def test_export_all(self):
        db = build_db(cleaned())
        with tempfile.TemporaryDirectory() as d:
            paths = ReportExporter(d).export_all(BasketAnalytics(db.conn),
                                                 CoOccurrenceGraph.from_connection(db.conn))
            self.assertEqual(len(paths), 8)
            self.assertTrue(all(p.exists() for p in paths))


if __name__ == "__main__":
    unittest.main()
