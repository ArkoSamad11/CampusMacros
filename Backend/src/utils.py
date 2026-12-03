"""Date and time helpers. Cornell dining runs on Ithaca time, not the server's time zone."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

ITHACA = ZoneInfo("America/New_York")


def now_in_ithaca():
    return datetime.now(ITHACA)


def today():
    return now_in_ithaca().date().isoformat()


def parse_date(text):
    """
    Returns a YYYY-MM-DD string, or today's date when `text` is empty.
    Raises ValueError for anything that is not a real date.
    """
    if not text:
        return today()
    return date.fromisoformat(text).isoformat()


def clock_time(timestamp):
    return datetime.fromtimestamp(timestamp, ITHACA).strftime("%I:%M %p").lstrip("0")
