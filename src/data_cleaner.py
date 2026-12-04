"""Basic functions for cleaning the basket data."""
# Counter lets us count each member, date and item combination.
from collections import Counter
# datetime is used to read and validate dates.
from datetime import datetime
from decimal import Decimal, InvalidOperation

# These are the columns that must have a value.
COLUMNS = ("Member_number", "Date", "itemDescription")


def _is_missing(value):
    # None and strings containing only spaces are considered missing.
    return value is None or str(value).strip() == ""


def _parse_member(value):
    """Return the member number as an int, or None if it is not a whole number."""
    try:
        # Decimal accepts whole-number text without losing large integer precision.
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        # Text that cannot become a number is invalid.
        return None
    # A whole number may be returned as an integer.
    return int(number) if number.is_finite() and number == number.to_integral_value() else None


class DataCleaner:
    def __init__(self, date_format="%d-%m-%Y"):
        # Save the date pattern supplied by the caller.
        self.date_format = date_format
        # The report starts empty until clean() is called.
        self.report = {}

    def clean(self, rows):
        """Clean a list of rows and return the valid rows."""
        report = {"rows_in": len(rows)}

        # Check for missing values
        report["missing_values"] = {
            c: sum(1 for r in rows if _is_missing(r.get(c))) for c in COLUMNS
        }
        complete = [r for r in rows if not any(_is_missing(r.get(c)) for c in COLUMNS)]
        report["rows_dropped_missing"] = len(rows) - len(complete)

        bad_member = names_fixed = bad_date = 0
        counts = Counter()      # (member, date, item) -> quantity
        valid_rows = 0

        for row in complete:
            # Member numbers must be whole numbers
            member = _parse_member(row["Member_number"])
            if member is None:
                bad_member += 1
                continue

            # Make item names the same format
            raw_name = str(row["itemDescription"])
            item = raw_name.strip().lower()
            if raw_name != item:
                names_fixed += 1
            if item == "":
                continue

            # Read dates in day-month-year format
            try:
                date = datetime.strptime(str(row["Date"]).strip(), self.date_format).date()
            except ValueError:
                bad_date += 1
                continue

            counts[(member, date, item)] += 1
            valid_rows += 1

        report["rows_dropped_bad_member"] = bad_member
        report["item_names_standardised"] = names_fixed
        report["rows_dropped_invalid_date"] = bad_date

        # Count repeated rows as quantities
        report["exact_duplicate_rows"] = valid_rows - len(counts)

        # Make a basket id and sort the records
        ordered = sorted(counts.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2]))
        records = [
            {
                "Member_number": member,
                "Date": date,
                "itemDescription": item,
                "quantity": quantity,
                "basket_id": f"{member}_{date:%Y%m%d}",
            }
            for (member, date, item), quantity in ordered
        ]

        report["rows_out"] = len(records)
        report["total_units"] = sum(r["quantity"] for r in records)
        report["baskets"] = len({r["basket_id"] for r in records})
        self.report = report
        return records
