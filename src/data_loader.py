"""Loads rows from a CSV file."""
# csv provides tools for reading CSV files.
import csv
# Path makes file paths easier to work with.
from pathlib import Path


class DataLoader:
    def __init__(self, csv_path, required_columns):
        # Store the CSV path for later use.
        self.csv_path = Path(csv_path)
        # Copy the required column names into a list.
        self.required_columns = list(required_columns)

    def load(self):
        """Return the rows from the CSV as dictionaries."""
        # Stop immediately if the supplied file is missing.
        if not self.csv_path.exists():
            raise FileNotFoundError(f"Dataset not found: {self.csv_path}")

        # Open the file with UTF-8-SIG support for a possible BOM.
        with open(self.csv_path, newline="", encoding="utf-8-sig") as f:
            # Read the header and all rows as dictionaries.
            reader = csv.DictReader(f)
            # Get the actual column names from the CSV header.
            columns = reader.fieldnames or []
            # Find required columns that are not present.
            missing = [c for c in self.required_columns if c not in columns]
            # Reject the file if any required column is absent.
            if missing:
                raise ValueError(f"Missing required column(s): {missing}")
            # Return only the required fields from every row.
            return [{c: row.get(c) for c in self.required_columns} for row in reader]
