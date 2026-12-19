from datetime import datetime

DT_FORMAT = "%Y-%m-%dT%H:%M"   # format used by <input type="datetime-local">


def now():
    # one place for "current time" so every quiz rule uses the same clock
    return datetime.now()


def parse_dt(value):
    """Turn the text from a datetime-local input into a datetime.
    Returns None for an empty value and raises ValueError for a bad one."""
    value = (value or "").strip()
    if not value:
        return None
    return datetime.strptime(value, DT_FORMAT)


def to_int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def to_float(value, default=None):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def fmt_dt(value):
    return value.strftime("%d %b %Y, %H:%M") if value else "-"


def input_dt(value):
    return value.strftime(DT_FORMAT) if value else ""


def csv_safe(value):
    """Cells that start with = + - @ can run as formulas in Excel, so we put a quote before them."""
    text = "" if value is None else str(value)
    if text and text[0] in "=+-@\t\r":
        return "'" + text
    return text
