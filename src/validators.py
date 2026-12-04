"""Checks values entered by the user."""
# datetime parses and validates date text.
from datetime import datetime
import re

# Each format is tried when the user enters a date.
DATE_FORMATS = ("%d-%m-%Y", "%Y-%m-%d")
MAX_QUANTITY = 100
MAX_ITEM_LENGTH = 60
MAX_ID = 10 ** 9


class ValidationError(ValueError):
    """Raised when a piece of user input is not acceptable."""


def parse_positive_int(text, label="Number"):
    try:
        value = int(str(text).strip())
    except ValueError:
        raise ValidationError(f"{label} must be a whole number.") from None
    if value <= 0:
        raise ValidationError(f"{label} must be greater than zero.")
    if value > MAX_ID:
        raise ValidationError(f"{label} is too large.")
    return value


def parse_member_id(text):
    return parse_positive_int(text, "Member number")


def parse_quantity(text):
    value = parse_positive_int(text, "Quantity")
    if value > MAX_QUANTITY:
        raise ValidationError(f"Quantity cannot be more than {MAX_QUANTITY}.")
    return value


def parse_item_name(text):
    name = str(text).strip().lower()
    if not name:
        raise ValidationError("Item name cannot be empty.")
    if len(name) > MAX_ITEM_LENGTH:
        raise ValidationError(f"Item name must be {MAX_ITEM_LENGTH} characters or fewer.")
    return name


def parse_date(text):
    """Accept dd-mm-yyyy or yyyy-mm-dd and return an ISO date string (yyyy-mm-dd)."""
    cleaned = str(text).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValidationError("Date must look like 25-12-2015 (day-month-year).")


def parse_month(text):
    """Validate and return a yyyy-mm month."""
    cleaned = str(text).strip()
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}", cleaned) is None:
        raise ValidationError("Month must look like 2015-01.")
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m").date()
    except ValueError:
        raise ValidationError("Month must look like 2015-01.") from None
    return parsed.strftime("%Y-%m")


def parse_year(text):
    """Validate and return a four-digit year."""
    cleaned = str(text).strip()
    try:
        year = int(cleaned)
    except ValueError:
        raise ValidationError("Year must be a four-digit whole number.") from None
    if year < 1000 or year > 9999:
        raise ValidationError("Year must be a four-digit whole number.")
    return year


def parse_date_range(start_text, end_text):
    start, end = parse_date(start_text), parse_date(end_text)
    if start > end:
        raise ValidationError("The start date must not be after the end date.")
    return start, end
