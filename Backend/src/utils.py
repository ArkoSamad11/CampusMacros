# date and time helpers, since Cornell dining runs on Ithaca time instead of the server's time zone

from datetime import date, datetime
from zoneinfo import ZoneInfo

ITHACA = ZoneInfo("America/New_York")


def now_in_ithaca():
    # returns the current date and time in Ithaca
    return datetime.now(ITHACA)


def today():
    # returns today's date in Ithaca as YYYY-MM-DD
    return now_in_ithaca().date().isoformat()


def parse_date(text):
    # returns the date as YYYY-MM-DD, or today's date if none is given
    # raises ValueError for anything that isn't a real date
    if not text:
        return today()
    return date.fromisoformat(text).isoformat()


def clock_time(timestamp):
    # returns a Unix timestamp as an Ithaca clock time like "5:30 PM"
    return datetime.fromtimestamp(timestamp, ITHACA).strftime("%I:%M %p").lstrip("0")
