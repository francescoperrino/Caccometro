"""Schema versioning and migration of legacy (username-keyed) databases."""
import os
import sqlite3

from datetime import datetime

import pytest

import conftest
from caccometro import config, database

LEGACY_CHAT = -2002
LEGACY_ROWS = [
    ("mario", "2024-03-10", 2),
    ("Mario", "2024-03-11", 1),   # same person with a different spelling
    ("luigi", "2024-03-10", 4),
    (None, "2024-03-12", 3),      # row written before missing usernames were handled
]


def db_file(tmp_path, chat_id):
    """The database file of a chat in the temporary folder.

    Args:
        tmp_path (pathlib.Path): pytest's temporary folder.
        chat_id (int): the Telegram chat.

    Returns:
        str: the path.
    """
    return str(tmp_path / "db" / f"{chat_id}_bot_data.db")


def make_legacy_db(tmp_path, chat_id=LEGACY_CHAT, rows=LEGACY_ROWS):
    """Create an old-layout database in the temporary folder.

    Args:
        tmp_path (pathlib.Path): pytest's temporary folder.
        chat_id (int): the Telegram chat.
        rows (list): [(username, 'YYYY-MM-DD', count)].
    """
    conftest.make_legacy_db(str(tmp_path / "db"), chat_id, rows)


def query(path, sql, params=()):
    """Run a query on a database file.

    Args:
        path (str): the file.
        sql (str): the query.
        params (tuple): its parameters.

    Returns:
        list: the rows.
    """
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def columns(path, table):
    """The column names of a table.

    Args:
        path (str): the database file.
        table (str): the table.

    Returns:
        list: the names.
    """
    return [row[1] for row in query(path, f"PRAGMA table_info({table})")]


def forget_schema_check(path):
    """Simulate a new process: the schema check cache is empty again.

    Args:
        path (str): the database file.
    """
    database._schema_ready.discard(path)


def test_fresh_database_gets_the_current_schema(tmp_path):
    database.init_database(-3003)
    path = db_file(tmp_path, -3003)
    assert query(path, "PRAGMA user_version") == [(database.SCHEMA_VERSION,)]
    assert columns(path, "user_count") == ["user_id", "date", "count"]
    assert columns(path, "users") == ["user_id", "username", "display_name"]
    tables = {row[0] for row in query(path, "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "user_count_legacy" not in tables
    assert not os.path.exists(path + ".v1.bak")


def test_legacy_database_is_migrated_and_legacy_rows_are_kept(tmp_path):
    make_legacy_db(tmp_path)
    database.init_database(LEGACY_CHAT)
    path = db_file(tmp_path, LEGACY_CHAT)
    assert query(path, "PRAGMA user_version") == [(database.SCHEMA_VERSION,)]
    assert columns(path, "user_count") == ["user_id", "date", "count"]
    legacy = query(path, "SELECT username, date, count FROM user_count_legacy ORDER BY username, date")
    assert sorted(legacy, key=repr) == sorted(LEGACY_ROWS, key=repr)
    assert query(path, "SELECT COUNT(*) FROM user_count") == [(0,)]
    assert database.get_rank(LEGACY_CHAT, "year", "2024") == []


def test_backup_of_the_original_database_is_created(tmp_path):
    make_legacy_db(tmp_path)
    database.init_database(LEGACY_CHAT)
    backup = db_file(tmp_path, LEGACY_CHAT) + ".v1.bak"
    assert os.path.exists(backup)
    assert columns(backup, "user_count") == ["username", "date", "count"]
    assert len(query(backup, "SELECT * FROM user_count")) == len(LEGACY_ROWS)


def test_migration_is_idempotent_and_does_not_touch_new_data(tmp_path):
    make_legacy_db(tmp_path)
    database.init_database(LEGACY_CHAT)
    path = db_file(tmp_path, LEGACY_CHAT)
    database.upsert_user(LEGACY_CHAT, 1, "mario", "Mario")
    database.add_count(1, "2024-04-01", 5, LEGACY_CHAT)
    backup_before = os.path.getmtime(path + ".v1.bak")

    forget_schema_check(path)
    database.init_database(LEGACY_CHAT)

    assert query(path, "SELECT user_id, date, count FROM user_count") == [(1, "2024-04-01", 5)]
    assert len(query(path, "SELECT * FROM user_count_legacy")) == len(LEGACY_ROWS)
    assert os.path.getmtime(path + ".v1.bak") == backup_before


def test_first_use_through_the_normal_api_migrates_too(tmp_path):
    """No explicit init: any call on a legacy database triggers the migration."""
    make_legacy_db(tmp_path)
    assert database.get_count(1, "2024-03-10", LEGACY_CHAT) == 0
    assert query(db_file(tmp_path, LEGACY_CHAT), "PRAGMA user_version") == [(database.SCHEMA_VERSION,)]


def test_failed_migration_rolls_back_completely(tmp_path):
    make_legacy_db(tmp_path)
    path = db_file(tmp_path, LEGACY_CHAT)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE idx_user_count_date (x)")  # makes CREATE INDEX fail halfway through
    conn.commit()
    conn.close()

    with pytest.raises(sqlite3.OperationalError):
        database.init_database(LEGACY_CHAT)

    assert query(path, "PRAGMA user_version") == [(0,)]
    assert columns(path, "user_count") == ["username", "date", "count"]  # not renamed
    assert len(query(path, "SELECT * FROM user_count")) == len(LEGACY_ROWS)
    tables = {row[0] for row in query(path, "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "users" not in tables and "user_count_legacy" not in tables


def make_version_4_db(tmp_path, chat_id, counts, conquests, windows=()):
    """Create a database exactly as schema 4 left it.

    Args:
        tmp_path (pathlib.Path): pytest's temporary folder.
        chat_id (int): the Telegram chat.
        counts (list): [(user_id, 'YYYY-MM-DD', count)].
        conquests (list): [(user_id, ts, cell)] in the order they were made.
        windows (list): [(user_id, ts)] of the open conquest windows.

    Returns:
        str: the path.
    """
    path = db_file(tmp_path, chat_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript("""CREATE TABLE users (user_id INTEGER PRIMARY KEY, username TEXT, display_name TEXT NOT NULL);
                          CREATE TABLE user_count (user_id INTEGER NOT NULL, date TEXT NOT NULL,
                                                   count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, date)) WITHOUT ROWID;
                          CREATE INDEX idx_user_count_date ON user_count (date);
                          CREATE TABLE conquests (user_id INTEGER NOT NULL, ts INTEGER NOT NULL, cell TEXT NOT NULL,
                                                  lat REAL NOT NULL, lon REAL NOT NULL);
                          CREATE TABLE last_poop (user_id INTEGER PRIMARY KEY, ts INTEGER NOT NULL);
                          PRAGMA user_version = 4;""")
    conn.executemany("INSERT INTO user_count VALUES (?, ?, ?)", counts)
    conn.executemany("INSERT INTO conquests VALUES (?, ?, ?, 45.0, 9.0)", conquests)
    conn.executemany("INSERT INTO last_poop VALUES (?, ?)", windows)
    conn.commit()
    conn.close()
    return path


def rome_ts(*args):
    """Unix seconds of an Italian time.

    Args:
        *args: year, month, day, hour, minute.

    Returns:
        int: Unix seconds.
    """
    return int(config.ROME_TZ.localize(datetime(*args)).timestamp())


def test_schema_5_makes_one_row_per_poop_with_its_conquest_and_window(tmp_path):
    counts = [(1, "2026-11-18", 2), (1, "2026-11-19", 1), (2, "2026-11-19", 3), (2, "2026-11-20", 0)]
    conquered = [(1, rome_ts(2026, 11, 19, 0, 5), "a"),   # just after midnight: the 💩 of the day before is left
                 (1, rome_ts(2026, 11, 19, 0, 10), "b"),
                 (2, rome_ts(2026, 11, 19, 8, 0), "a")]
    window = rome_ts(2026, 11, 19, 21, 0)
    path = make_version_4_db(tmp_path, -3003, counts, conquered, [(2, window)])
    assert database.get_count(2, "2026-11-19", -3003) == 3
    assert query(path, "PRAGMA user_version") == [(5,)]
    assert query(path, "SELECT user_id, date, count FROM user_count ORDER BY user_id, date") == [c for c in counts if c[2]]
    assert database.get_timed_conquests(-3003) == conquered
    assert query(path, "SELECT user_id, date FROM poops WHERE cell IS NOT NULL ORDER BY loc_ts") == [
        (1, "2026-11-19"), (1, "2026-11-18"), (2, "2026-11-19")]
    assert query(path, "SELECT user_id, ts FROM poops WHERE ts IS NOT NULL") == [(2, window)]
    tables = {row[0] for row in query(path, "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"poops", "user_count_v4", "conquests_v4", "last_poop_v4"} <= tables
    assert database.conquer(-3003, 2, window + 60, 45.0, 9.0, "c", 900) is not None   # the window is still open


def test_schema_5_is_aborted_when_a_conquest_has_no_poop(tmp_path):
    path = make_version_4_db(tmp_path, -3004, [(1, "2026-11-19", 1)], [(2, rome_ts(2026, 11, 19, 8, 0), "a")])
    with pytest.raises(RuntimeError, match="no 💩 for the conquest"):
        database.init_database(-3004)
    assert query(path, "PRAGMA user_version") == [(4,)]
    assert columns(path, "user_count") == ["user_id", "date", "count"]
    assert "poops" not in {row[0] for row in query(path, "SELECT name FROM sqlite_master")}
