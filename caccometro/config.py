"""Configuration: environment variables, date formats and the Rome time zone."""
import calendar
import os
from datetime import date, datetime, timedelta
from pathlib import Path

import pytz
from dotenv import load_dotenv

load_dotenv()
PROJECT_DIR = Path(__file__).resolve().parent.parent  # database and log live here, whatever the working directory
BOT_USERNAME = os.environ.get('BOT_USERNAME')
BOT_TOKEN = os.environ.get('BOT_TOKEN')
WEBHOOK_SECRET = os.environ.get('WEBHOOK_SECRET')  # also given to set_webhook: Telegram sends it back
RUN_MODE = os.environ.get('RUN_MODE', 'POLLING').upper()

STORING_FORMAT = "%Y-%m-%d"  # Format used for storing dates in the database
DISPLAY_FORMAT = "%d-%m-%Y"  # Format used for displaying dates in messages
ROME_TZ = pytz.timezone('Europe/Rome')
# Italian month names, written out: calendar.month_name depends on the process locale
MONTH_NAMES = ['', 'gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno',
               'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre']


def now_rome():
    """Current date and time in Rome, without tzinfo (comparable with the naive datetimes used in the code).

    The server runs in UTC: datetime.now() would return the wrong day between 22:00/23:00 and midnight in Italy.

    Returns:
        datetime: the current Italian time.
    """
    return datetime.now(ROME_TZ).replace(tzinfo=None)
# Italian weekday names, Monday first, written out like MONTH_NAMES
WEEKDAY_NAMES = ['lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato', 'domenica']

# Fixed public holidays in Italy as (month, day) -> name: the local patron saints are not included
HOLIDAY_NAMES = {(1, 1): 'newyear', (1, 6): 'epiphany', (4, 25): 'liberation', (5, 1): 'labour', (6, 2): 'republic',
                 (8, 15): 'ferragosto', (11, 1): 'allsaints', (12, 8): 'immaculate', (12, 25): 'christmas', (12, 26): 'stephen'}


def easter(year):
    """Easter Sunday of a year (anonymous Gregorian algorithm).

    Args:
        year (int): the year.

    Returns:
        date: the day of Easter.
    """
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (a + 11 * h + 22 * ((32 + 2 * e + 2 * i - h - k) % 7)) // 451
    month, day = divmod(h + (32 + 2 * e + 2 * i - h - k) % 7 - 7 * m + 114, 31)
    return date(year, month, day + 1)


def holiday_name(day):
    """Which Italian public holiday a day is.

    Args:
        day (date): the day.

    Returns:
        str: a value of HOLIDAY_NAMES, 'easter' or 'easter_monday'; None on any other day.
    """
    if day == easter(day.year):
        return 'easter'
    if day == easter(day.year) + timedelta(days=1):
        return 'easter_monday'
    return HOLIDAY_NAMES.get((day.month, day.day))


def is_holiday(day):
    """Whether a day is an Italian public holiday.

    Args:
        day (date): the day.

    Returns:
        bool: True for the fixed holidays, Easter and Easter Monday.
    """
    return holiday_name(day) is not None


def day_kind(day):
    """The kind of an Italian day: public holidays win over weekends, and Saturday counts as a day off.

    A bridge is the Monday before a Tuesday holiday, the Friday after a Thursday holiday and a weekday from 27 to
    31 December: not an official day off, so it only changes the sentences: no work jokes, a few ambiguous ones.

    Args:
        day (date): the day.

    Returns:
        str: "holiday", "weekend" (Saturday, Sunday), "bridge" or "work".
    """
    if is_holiday(day):
        return "holiday"
    if day.weekday() >= 5:
        return "weekend"
    if (day.weekday() == 0 and is_holiday(day + timedelta(days=1))) \
            or (day.weekday() == 4 and is_holiday(day - timedelta(days=1))) \
            or (day.month == 12 and day.day >= 27):
        return "bridge"
    return "work"


def period_bounds(time_period, date):
    """Start and end date of a month or a year.

    Args:
        time_period (str): 'month' or 'year'.
        date (str): the month as 'MM-YYYY' (the leading zero is optional) or the year as 'YYYY'.

    Returns:
        (start, end): both as 'YYYY-MM-DD', end included.

    Raises:
        ValueError: `time_period` is neither 'month' nor 'year'.
    """
    if time_period == 'month':
        date_parts = date.split('-')
        month_str = date_parts[0].zfill(2)
        year_str = date_parts[1]
        start_period = datetime.strptime(f'{month_str}-{year_str}', '%m-%Y').strftime(STORING_FORMAT)
        end_period = datetime.strptime(f'{month_str}-{year_str}', '%m-%Y')\
                        .replace(day=calendar.monthrange(int(year_str), int(month_str))[1])\
                        .strftime(STORING_FORMAT)
    elif time_period == 'year':
        start_period = datetime.strptime(f'01-01-{date}', '%d-%m-%Y').strftime(STORING_FORMAT)
        end_period = datetime.strptime(f'31-12-{date}', '%d-%m-%Y').strftime(STORING_FORMAT)
    else:
        raise ValueError("Invalid time_period. It should be 'month' or 'year'.")
    return start_period, end_period
