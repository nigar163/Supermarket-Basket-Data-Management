"""Runs the load, clean and database steps."""
# csv is needed to write the cleaned CSV file.
import csv
# sqlite3 is used to check whether the database is ready.
import sqlite3
# Path helps combine folder names and file names.
from pathlib import Path

from .activity_logger import NullLogger
from .data_cleaner import DataCleaner
from .data_loader import DataLoader
from .database_manager import DatabaseManager

CLEANED_FIELDS = ["Member_number", "Date", "itemDescription", "quantity", "basket_id"]


class DataPipeline:
    def __init__(self, cfg, base_dir, logger=None):
        # Save the configuration dictionary for later use.
        self.cfg = cfg
        # Use base_dir as the folder containing project data.
        base = Path(base_dir)
        # Build the raw CSV path from the configuration.
        self.raw_csv = base / cfg["raw_csv"]
        # Build the cleaned CSV path from the configuration.
        self.cleaned_csv = base / cfg["cleaned_csv"]
        # Build the database path from the configuration.
        self.db_path = base / cfg["database"]
        # Use a real logger or a do-nothing logger.
        self.log = logger or NullLogger()

    def database_ready(self):
        """True if the database file exists and already holds baskets."""
        # A database file that does not exist is not ready.
        if not self.db_path.exists():
            return False
        try:
            # Open a connection just to check the transaction table.
            conn = sqlite3.connect(self.db_path)
            try:
                # Count existing transactions.
                return conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] > 0
            finally:
                # Always close the temporary connection.
                conn.close()
        except sqlite3.Error:
            # Invalid or broken databases are treated as not ready.
            return False

    def _save_cleaned_csv(self, records):
        # Create the cleaned data folder if it is missing.
        self.cleaned_csv.parent.mkdir(parents=True, exist_ok=True)
        # Open the cleaned CSV file for writing.
        with open(self.cleaned_csv, "w", newline="", encoding="utf-8") as f:
            # Create a CSV writer with the selected column order.
            writer = csv.DictWriter(f, fieldnames=CLEANED_FIELDS, lineterminator="\n")
            # Write the header line first.
            writer.writeheader()
            for record in records:
                # Convert dates to ISO text before CSV output.
                writer.writerow({**record, "Date": record["Date"].isoformat()})

    def run(self):
        """Rebuild everything from the raw CSV. Returns a dictionary of results."""
        # Stop if the source CSV was not found.
        if not self.raw_csv.exists():
            raise FileNotFoundError(f"Dataset not found. Put the CSV at: {self.raw_csv}")

        raw = DataLoader(self.raw_csv, self.cfg["required_columns"]).load()
        cleaner = DataCleaner(self.cfg["date_format"])
        records = cleaner.clean(raw)
        self._save_cleaned_csv(records)

        db = DatabaseManager(self.db_path)
        db.reset()
        db.load_records(records)
        tables = db.table_counts()
        db.close()

        self.log.info(f"PIPELINE loaded {len(raw)} raw rows -> {tables}")
        self.log.info(f"PIPELINE cleaning report: {cleaner.report}")
        return {"raw_rows": len(raw), "cleaning": cleaner.report, "tables": tables}
