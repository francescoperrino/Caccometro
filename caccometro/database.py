"""SQLite storage, one database file per chat: schema, migration from the legacy schema, counts, users and conquests.

Every public function opens the database of the chat it is given, creating or migrating it on first use.
"""

import os
import sqlite3
from datetime import datetime

import h3

from caccometro.config import PROJECT_DIR, ROME_TZ, STORING_FORMAT, now_rome, period_bounds
from caccometro.model import User

# One database file per chat lives in this folder
DB_FOLDER = str(PROJECT_DIR / 'db')

# Schema versions (stored in PRAGMA user_version):
#   0/1 = legacy: counts keyed by Telegram username
#   2   = counts keyed by Telegram user ID, plus a users table
#   3   = conquest game: conquests and last_poop tables (#156)
#   4   = conquest tiles at h3 resolution 7: every saved conquest recalculated from its location (#174)
#   5   = one row per 💩 in poops, with its time and conquest; user_count and conquests become views (#233)
SCHEMA_VERSION = 5
SCHEMA_4_RESOLUTION = 7   # frozen: a later change of conquest.RESOLUTION needs a new schema version

# Database files whose schema has already been checked by this process
_schema_ready = set()

def _db_path(chat_id):
    """Path of the database file of a chat.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        str: the file inside DB_FOLDER.
    """
    return os.path.join(DB_FOLDER, f'{chat_id}_bot_data.db')

def _connect(chat_id):
    """Open the database of a chat, creating or migrating its schema on first use.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        sqlite3.Connection: a connection the caller must close.
    """
    path = _db_path(chat_id)
    if path not in _schema_ready:
        _ensure_schema(path)
        _schema_ready.add(path)
    return sqlite3.connect(path, timeout=30)

def _has_legacy_table(conn):
    """Tell whether user_count still has the legacy layout (rows keyed by username).

    Args:
        conn (sqlite3.Connection): an open connection.

    Returns:
        bool: True for the legacy layout.
    """
    columns = [row[1] for row in conn.execute("PRAGMA table_info(user_count)")]
    return 'username' in columns

def _has_table(conn, name):
    """Tell whether the database has a table.

    Args:
        conn (sqlite3.Connection): an open connection.
        name (str): the table name.

    Returns:
        bool: True if the table exists.
    """
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone()
    return row is not None

def _backup_legacy_database(conn, path):
    """Keep a copy of the database as it was before the migration (only the first time).

    Args:
        conn (sqlite3.Connection): a connection to the database to copy.
        path (str): the database file; the copy is `<path>.v1.bak`.
    """
    backup_path = path + '.v1.bak'
    if os.path.exists(backup_path):
        return
    backup = sqlite3.connect(backup_path)
    try:
        conn.backup(backup)
    finally:
        backup.close()

def _ensure_schema(path):
    """Create the schema if missing, or migrate an older database step by step to the current schema.

    Each step runs in a single transaction. The legacy rows are kept untouched in the
    user_count_legacy table: they are linked to user IDs later, on explicit request.

    Args:
        path (str): the database file; its folder is created if missing.
    """
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, timeout=30)  # manual transaction control
    try:
        if conn.execute('PRAGMA user_version').fetchone()[0] >= SCHEMA_VERSION:
            return
        if _has_legacy_table(conn):
            _backup_legacy_database(conn, path)
        for version, migrate in ((4, _migrate_to_4), (5, _migrate_to_5)):
            conn.execute('BEGIN IMMEDIATE')
            try:
                # Another worker may have migrated the database while we were waiting for the lock
                if conn.execute('PRAGMA user_version').fetchone()[0] < version:
                    migrate(conn)
                    conn.execute(f'PRAGMA user_version = {version}')
                conn.execute('COMMIT')
            except Exception:
                conn.execute('ROLLBACK')
                raise
    finally:
        conn.close()

def _migrate_to_4(conn):
    """Bring a database of schema 0 to 3, or a new one, to schema 4 (inside the caller's transaction).

    Args:
        conn (sqlite3.Connection): an open connection.
    """
    if _has_legacy_table(conn):
        conn.execute('ALTER TABLE user_count RENAME TO user_count_legacy')
    conn.execute('''CREATE TABLE IF NOT EXISTS users
                    (user_id INTEGER PRIMARY KEY,
                     username TEXT,
                     display_name TEXT NOT NULL)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS user_count
                    (user_id INTEGER NOT NULL,
                     date TEXT NOT NULL,
                     count INTEGER NOT NULL DEFAULT 0,
                     PRIMARY KEY (user_id, date)) WITHOUT ROWID''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_user_count_date ON user_count (date)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_users_username ON users (username COLLATE NOCASE)')
    # Every conquest is kept: the owner of a tile is its latest row (the order the bot handled them)
    conn.execute('''CREATE TABLE IF NOT EXISTS conquests
                    (user_id INTEGER NOT NULL,
                     ts INTEGER NOT NULL,
                     cell TEXT NOT NULL,
                     lat REAL NOT NULL,
                     lon REAL NOT NULL)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_conquests_cell ON conquests (cell)')
    # Time of the last 💩 of each user while its conquest window is unused
    conn.execute('CREATE TABLE IF NOT EXISTS last_poop (user_id INTEGER PRIMARY KEY, ts INTEGER NOT NULL)')
    # The tile of every conquest again from its location, at the resolution of schema 4 (rows keep their order)
    conn.create_function('cell_of', 2, lambda lat, lon: h3.latlng_to_cell(lat, lon, SCHEMA_4_RESOLUTION),
                         deterministic=True)
    conn.execute('UPDATE conquests SET cell = cell_of(lat, lon)')

def _rome_date(ts):
    """The Italian day of a time, as stored in the date column.

    Args:
        ts (int): Unix seconds.

    Returns:
        str: 'YYYY-MM-DD'.
    """
    return datetime.fromtimestamp(ts, ROME_TZ).strftime(STORING_FORMAT)

def _migrate_to_5(conn):
    """Move the counts, conquests and open windows of schema 4 to one row per 💩 (inside the caller's transaction).

    The old tables are kept as user_count_v4, conquests_v4 and last_poop_v4. Every conquest goes to a 💩 of the
    same user on the day of the location, or the day before; an open window gives its time to a 💩 of its day.

    Args:
        conn (sqlite3.Connection): an open connection.

    Raises:
        RuntimeError: a conquest has no 💩 to go to, or the counts or conquests differ afterwards (nothing is changed).
    """
    for table in ('user_count', 'conquests', 'last_poop'):
        conn.execute(f'ALTER TABLE {table} RENAME TO {table}_v4')
    # ts: when the 💩 was sent (NULL when unknown); loc_ts, lat, lon, cell: the conquest it made, if any
    conn.execute('''CREATE TABLE poops
                    (id INTEGER PRIMARY KEY,
                     user_id INTEGER NOT NULL,
                     date TEXT NOT NULL,
                     ts INTEGER,
                     loc_ts INTEGER,
                     lat REAL,
                     lon REAL,
                     cell TEXT)''')
    conn.execute('CREATE INDEX idx_poops_user_date ON poops (user_id, date)')
    conn.execute('CREATE INDEX idx_poops_date_user ON poops (date, user_id)')  # covers the rankings of a period
    conn.execute('CREATE INDEX idx_poops_cell ON poops (cell) WHERE cell IS NOT NULL')
    conn.execute('''CREATE VIEW user_count AS
                    SELECT user_id, date, COUNT(*) AS count FROM poops GROUP BY user_id, date''')
    # The owner of a tile is its latest conquest, in the order of the locations
    conn.execute('''CREATE VIEW conquests AS
                    SELECT user_id, loc_ts AS ts, cell, lat, lon, id FROM poops WHERE cell IS NOT NULL''')
    conn.execute('''INSERT INTO poops (user_id, date)
                    WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL
                                            SELECT i + 1 FROM n WHERE i < (SELECT MAX(count) FROM user_count_v4))
                    SELECT c.user_id, c.date FROM user_count_v4 c JOIN n ON n.i <= c.count ORDER BY c.date, c.user_id''')
    old_conquests = conn.execute('SELECT user_id, ts, cell, lat, lon FROM conquests_v4 ORDER BY rowid').fetchall()
    for user_id, ts, cell, lat, lon in old_conquests:
        day = _rome_date(ts)
        row = conn.execute('''SELECT id FROM poops
                              WHERE user_id = ? AND date IN (?, date(?, '-1 day')) AND cell IS NULL
                              ORDER BY date DESC, id DESC LIMIT 1''', (user_id, day, day)).fetchone()
        if row is None:
            raise RuntimeError(f'schema 5: no 💩 for the conquest of user {user_id} at {ts}')
        conn.execute('UPDATE poops SET loc_ts = ?, lat = ?, lon = ?, cell = ? WHERE id = ?', (ts, lat, lon, cell, row[0]))
    for user_id, ts in conn.execute('SELECT user_id, ts FROM last_poop_v4').fetchall():
        conn.execute('''UPDATE poops SET ts = ? WHERE id = (SELECT MAX(id) FROM poops
                                                         WHERE user_id = ? AND date = ? AND ts IS NULL AND cell IS NULL)''',
                     (ts, user_id, _rome_date(ts)))
    old_counts = conn.execute('SELECT user_id, date, count FROM user_count_v4 WHERE count > 0 ORDER BY user_id, date').fetchall()
    if conn.execute('SELECT user_id, date, count FROM user_count ORDER BY user_id, date').fetchall() != old_counts:
        raise RuntimeError('schema 5: the counts differ after the migration')
    if conn.execute('SELECT user_id, ts, cell, lat, lon FROM conquests ORDER BY ts, id').fetchall() != old_conquests:
        raise RuntimeError('schema 5: the conquests differ after the migration')
    conn.execute('ANALYZE')  # statistics for the query planner, so it picks the covering indexes

def _merge_into(old_chat_id, new_chat_id):
    """Add the users and 💩 of the old database to the new one, in one transaction.

    A marker row in the new database makes it happen once even if the old file could not be set aside afterwards.

    Args:
        old_chat_id (int): the chat that was upgraded.
        new_chat_id (int): the supergroup that replaces it.

    Returns:
        int: the number of 💩 added, or None if the legacy history of both databases would collide.
    """
    old_path = _db_path(old_chat_id)
    _connect(old_chat_id).close()  # a legacy layout is migrated first
    conn = _connect(new_chat_id)
    conn.isolation_level = None  # ATTACH cannot run inside a transaction
    try:
        conn.execute('ATTACH DATABASE ? AS old', (old_path,))
        legacy_sql = conn.execute("SELECT sql FROM old.sqlite_master WHERE type = 'table' AND name = 'user_count_legacy'").fetchone()
        if legacy_sql and _has_table(conn, 'user_count_legacy'):
            return None
        conn.execute('BEGIN IMMEDIATE')
        try:
            conn.execute('CREATE TABLE IF NOT EXISTS merged_chats (chat_id INTEGER PRIMARY KEY)')
            if conn.execute('SELECT 1 FROM merged_chats WHERE chat_id = ?', (old_chat_id,)).fetchone():
                added = 0  # merged before
            else:
                conn.execute('INSERT OR IGNORE INTO users SELECT user_id, username, display_name FROM old.users')  # the new row wins
                added = conn.execute('''INSERT INTO poops (user_id, date, ts, loc_ts, lat, lon, cell)
                                        SELECT user_id, date, ts, loc_ts, lat, lon, cell FROM old.poops ORDER BY id''').rowcount
                if legacy_sql:
                    conn.execute(legacy_sql[0])
                    conn.execute('INSERT INTO user_count_legacy SELECT * FROM old.user_count_legacy')
                conn.execute('INSERT INTO merged_chats VALUES (?)', (old_chat_id,))
            conn.execute('COMMIT')
        except Exception:
            conn.execute('ROLLBACK')
            raise
        return added
    finally:
        conn.close()

def migrate_chat(old_chat_id, new_chat_id):
    """Move the database of a group that became a supergroup to its new chat ID.

    A database of the new ID that holds no counts yet (created by a message that arrived first) is replaced.
    When it already holds counts (the migration was handled late) the old database is added to it, and kept
    as <old>.merged.

    Args:
        old_chat_id (int): the chat that was upgraded.
        new_chat_id (int): the supergroup that replaces it.

    Returns:
        str: 'moved', 'merged', 'no_old' (nothing to move) or 'both_have_data' (nothing changed).
    """
    old_path, new_path = _db_path(old_chat_id), _db_path(new_chat_id)
    if not os.path.exists(old_path):
        return 'no_old'
    if os.path.exists(new_path):
        conn = _connect(new_chat_id)
        try:
            has_counts = conn.execute('SELECT EXISTS (SELECT 1 FROM user_count)').fetchone()[0]
        finally:
            conn.close()
        if has_counts:
            if _merge_into(old_chat_id, new_chat_id) is None:
                return 'both_have_data'
            os.replace(old_path, old_path + '.merged')
            _schema_ready.discard(old_path)
            return 'merged'
    os.replace(old_path, new_path)
    _schema_ready.discard(old_path)
    _schema_ready.discard(new_path)
    return 'moved'

def init_database(chat_id):
    """Initialize (or migrate) the SQLite database of a chat if needed.

    Args:
        chat_id (int): the Telegram chat.
    """
    _connect(chat_id).close()


# Settings

def get_language(chat_id):
    """Language chosen for the chat with /language.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        str: the language code, or None when it was never chosen.
    """
    conn = _connect(chat_id)
    try:
        if not _has_table(conn, 'settings'):
            return None
        row = conn.execute("SELECT value FROM settings WHERE key = 'language'").fetchone()
    finally:
        conn.close()
    return row[0] if row else None

def set_language(chat_id, language):
    """Store the language of the chat (the settings table is created by the first choice).

    Args:
        chat_id (int): the Telegram chat.
        language (str): the language code.
    """
    conn = _connect(chat_id)
    try:
        conn.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        conn.execute("""INSERT INTO settings (key, value) VALUES ('language', ?)
                        ON CONFLICT(key) DO UPDATE SET value = excluded.value""", (language,))
        conn.commit()
    finally:
        conn.close()


# Users

def _to_user(user_id, username, display_name):
    """Build a User from a users row; the user ID stands in for a missing display name.

    Args:
        user_id (int): Telegram ID.
        username (str): the username, or None.
        display_name (str): the name shown in Telegram, or None.

    Returns:
        User: the user.
    """
    return User(user_id, username, display_name or str(user_id))

def _users(conn):
    """All known users of the chat.

    Args:
        conn (sqlite3.Connection): an open connection.

    Returns:
        dict: {user_id: User}.
    """
    return {user_id: _to_user(user_id, username, display_name)
            for user_id, username, display_name in conn.execute('SELECT user_id, username, display_name FROM users')}

def get_users(chat_id):
    """Every user known to the chat.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        dict: {user_id: User}.
    """
    conn = _connect(chat_id)
    try:
        return _users(conn)
    finally:
        conn.close()

def upsert_user(chat_id, user_id, username, display_name):
    """Record the current username and display name of a user (writes only when something changed).

    A username belongs to one account at a time: it is released from any previous holder.

    Args:
        chat_id (int): the Telegram chat.
        user_id (int): Telegram ID.
        username (str): the username, or None.
        display_name (str): the name shown in Telegram.
    """
    conn = _connect(chat_id)
    try:
        row = conn.execute('SELECT username, display_name FROM users WHERE user_id = ?', (user_id,)).fetchone()
        if row == (username, display_name):
            return
        if username:
            # A username belongs to one account at a time: release it from any previous holder
            conn.execute('UPDATE users SET username = NULL WHERE username = ? COLLATE NOCASE AND user_id != ?',
                         (username, user_id))
        conn.execute('''INSERT INTO users (user_id, username, display_name) VALUES (?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET
                            username = excluded.username,
                            display_name = excluded.display_name''',
                     (user_id, username, display_name))
        conn.commit()
    finally:
        conn.close()

def find_user_by_username(chat_id, username):
    """Find a known user by username, ignoring the case.

    Args:
        chat_id (int): the Telegram chat.
        username (str): the username without the @.

    Returns:
        User: the user, or None if the bot has never seen that username.
    """
    conn = _connect(chat_id)
    try:
        row = conn.execute('SELECT user_id, username, display_name FROM users WHERE username = ? COLLATE NOCASE LIMIT 1',
                           (username,)).fetchone()
    finally:
        conn.close()
    return _to_user(*row) if row else None


# Counts

def get_count(user_id, date, chat_id):
    """Count of 💩 of a user on a day.

    Args:
        user_id (int): Telegram ID.
        date (str): the day as 'YYYY-MM-DD'.
        chat_id (int): the Telegram chat.

    Returns:
        int: the count, 0 if none.
    """
    conn = _connect(chat_id)
    try:
        row = conn.execute('SELECT count FROM user_count WHERE user_id = ? AND date = ?', (user_id, date)).fetchone()
    finally:
        conn.close()
    return row[0] if row else 0

def add_count(user_id, date, delta, chat_id, ts=None):
    """Add or remove 💩 of a user on a day, in a single transaction.

    Reading and writing happen under the same write lock, so concurrent updates cannot overwrite
    each other. The count never goes below 0. A removal takes the latest 💩 of the day without a
    conquest, and the latest one with its conquest only when all of them have one.

    Args:
        user_id (int): Telegram ID.
        date (str): the day as 'YYYY-MM-DD'.
        delta (int): the change, e.g. +1 or -1.
        chat_id (int): the Telegram chat.
        ts (int): Unix seconds of the 💩 that are added; None when unknown.

    Returns:
        (old_count, new_count, conquests_removed): the counts before and after the change, and how many
        conquests went away with the removed 💩.
    """
    conn = _connect(chat_id)
    conn.isolation_level = None  # manual transaction control
    try:
        conn.execute('BEGIN IMMEDIATE')
        try:
            old_count = conn.execute('SELECT COUNT(*) FROM poops WHERE user_id = ? AND date = ?', (user_id, date)).fetchone()[0]
            conn.executemany('INSERT INTO poops (user_id, date, ts) VALUES (?, ?, ?)', [(user_id, date, ts)] * max(delta, 0))
            removed = conn.execute('''SELECT id, cell IS NOT NULL FROM poops WHERE user_id = ? AND date = ?
                                      ORDER BY cell IS NOT NULL, id DESC LIMIT ?''', (user_id, date, max(-delta, 0))).fetchall()
            conn.executemany('DELETE FROM poops WHERE id = ?', [(row_id,) for row_id, _ in removed])
            conn.execute('COMMIT')
        except Exception:
            conn.execute('ROLLBACK')
            raise
        return old_count, max(old_count + delta, 0), sum(conquered for _, conquered in removed)
    finally:
        conn.close()

def _daily_counts(conn, start_period, end_period):
    """Counts of every day with at least one 💩 in a period, with one query.

    Args:
        conn (sqlite3.Connection): an open connection.
        start_period (str): first day, 'YYYY-MM-DD'.
        end_period (str): last day, 'YYYY-MM-DD'.

    Returns:
        dict: {user_id: {'YYYY-MM-DD': count}}.
    """
    daily = {}
    for user_id, day, count in conn.execute('SELECT user_id, date, count FROM user_count WHERE date BETWEEN ? AND ?',
                                            (start_period, end_period)):
        daily.setdefault(user_id, {})[day] = count
    return daily

def get_daily_counts(chat_id, time_period, date):
    """Counts of every user for every day of a month or a year.

    Args:
        chat_id (int): the Telegram chat.
        time_period (str): 'month' or 'year'.
        date (str): 'MM-YYYY' for a month, 'YYYY' for a year.

    Returns:
        dict: {user_id: {'YYYY-MM-DD': count}}; days without 💩 are absent.
    """
    return get_daily_counts_between(chat_id, *period_bounds(time_period, date))

def get_daily_counts_between(chat_id, start_period, end_period):
    """Like get_daily_counts, for any range of days.

    Args:
        chat_id (int): the Telegram chat.
        start_period (str): first day, 'YYYY-MM-DD'.
        end_period (str): last day, 'YYYY-MM-DD', included.

    Returns:
        dict: {user_id: {'YYYY-MM-DD': count}}; days without 💩 are absent.
    """
    conn = _connect(chat_id)
    try:
        return _daily_counts(conn, start_period, end_period)
    finally:
        conn.close()

def get_rank(chat_id, time_period, date):
    """Total 💩 of every user in a month or a year, best first.

    Args:
        chat_id (int): the Telegram chat.
        time_period (str): 'month' or 'year'.
        date (str): 'MM-YYYY' for a month, 'YYYY' for a year.

    Returns:
        list: [(User, total)] sorted by total, then by name.
    """
    start_period, end_period = period_bounds(time_period, date)

    conn = _connect(chat_id)
    try:
        rows = conn.execute('''SELECT c.user_id, u.username, u.display_name, SUM(c.count) AS partial_count
                               FROM user_count c
                               LEFT JOIN users u ON u.user_id = c.user_id
                               WHERE c.date BETWEEN ? AND ?
                               GROUP BY c.user_id
                               ORDER BY partial_count DESC, COALESCE(u.username, u.display_name) COLLATE NOCASE''',
                            (start_period, end_period)).fetchall()
    finally:
        conn.close()
    return [(_to_user(user_id, username, display_name), total) for user_id, username, display_name, total in rows]

def get_record(user_id, chat_id):
    """The counts of one user.

    Args:
        user_id (int): Telegram ID.
        chat_id (int): the Telegram chat.

    Returns:
        list: [(date, count)] sorted by date.
    """
    conn = _connect(chat_id)
    try:
        return conn.execute('''SELECT date, count
                               FROM user_count
                               WHERE user_id = ?
                               ORDER BY date''', (user_id,)).fetchall()
    finally:
        conn.close()

def get_all_user_rows(chat_id):
    """The counts of every user of the chat, read with a single query.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        (rows, users): rows is {user_id: [(date, count), ...] sorted by date}, users is {user_id: User}.
    """
    conn = _connect(chat_id)
    try:
        rows = {}
        for user_id, day, count in conn.execute('SELECT user_id, date, count FROM user_count ORDER BY user_id, date'):
            rows.setdefault(user_id, []).append((day, count))
        users = _users(conn)
    finally:
        conn.close()
    return rows, users

def get_days_since_last_poop(user_id, chat_id):
    """Days since the last 💩 of a user.

    Args:
        user_id (int): Telegram ID.
        chat_id (int): the Telegram chat.

    Returns:
        int: 0 for today; None when the user never made any 💩.
    """
    conn = _connect(chat_id)
    try:
        last_day = conn.execute('SELECT MAX(date) FROM poops WHERE user_id = ?', (user_id,)).fetchone()[0]  # not the view: 50x faster
    finally:
        conn.close()

    if last_day:
        last_day = datetime.strptime(last_day, "%Y-%m-%d").date()
        today = now_rome().date()

        return (today - last_day).days

    return None


# Conquest game

def conquer(chat_id, user_id, ts, lat, lon, cell, window):
    """Conquer a tile if the latest timed 💩 of the user came shortly before and has no conquest yet.

    One transaction, so two locations of the same window cannot both conquer.

    Args:
        chat_id (int): the Telegram chat.
        user_id (int): Telegram ID.
        ts (int): Unix seconds of the location.
        lat (float): latitude of the location.
        lon (float): longitude of the location.
        cell (str): the h3 cell of the location.
        window (int): seconds the window stays open after the 💩.

    Returns:
        (previous_owner, history): previous_owner is None for a new tile; history is every conquest
        [(user_id, cell)] in order, the new one last. None when there is no open window.
    """
    conn = _connect(chat_id)
    conn.isolation_level = None  # manual transaction control
    try:
        conn.execute('BEGIN IMMEDIATE')
        try:
            row = conn.execute('''SELECT id, ts, cell FROM poops WHERE user_id = ? AND ts IS NOT NULL
                                  ORDER BY ts DESC, id DESC LIMIT 1''', (user_id,)).fetchone()
            if row is None or row[2] is not None or not 0 <= ts - row[1] <= window:
                conn.execute('COMMIT')
                return None
            owner = conn.execute('SELECT user_id FROM conquests WHERE cell = ? ORDER BY ts DESC, id DESC LIMIT 1',
                                 (cell,)).fetchone()
            conn.execute('UPDATE poops SET loc_ts = ?, lat = ?, lon = ?, cell = ? WHERE id = ?',
                         (ts, lat, lon, cell, row[0]))
            history = _conquests(conn)
            conn.execute('COMMIT')
        except Exception:
            conn.execute('ROLLBACK')
            raise
        return (owner[0] if owner else None), history
    finally:
        conn.close()

def _conquests(conn):
    """Every conquest in the order of the locations.

    Args:
        conn (sqlite3.Connection): an open connection.

    Returns:
        list: [(user_id, cell)].
    """
    return conn.execute('SELECT user_id, cell FROM conquests ORDER BY ts, id').fetchall()

def get_timed_conquests(chat_id):
    """Every conquest of the chat, with its time, for the seasons.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        list: [(user_id, ts, cell)] in the order of the locations.
    """
    conn = _connect(chat_id)
    try:
        return conn.execute('SELECT user_id, ts, cell FROM conquests ORDER BY ts, id').fetchall()
    finally:
        conn.close()


# Legacy data (counts recorded by username before the user-ID schema)

def list_legacy_users(chat_id):
    """The legacy usernames not yet linked to a user.

    Usernames that differ only by case are grouped; rows without a username are not listed.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        list: [(username, total_count)] sorted by name.
    """
    conn = _connect(chat_id)
    try:
        if not _has_table(conn, 'user_count_legacy'):
            return []
        return conn.execute('''SELECT MIN(username), SUM(count)
                               FROM user_count_legacy
                               WHERE username IS NOT NULL
                               GROUP BY LOWER(username)
                               ORDER BY LOWER(username)''').fetchall()
    finally:
        conn.close()

def count_legacy_orphans(chat_id):
    """Count the legacy rows without a username: they cannot be linked to anybody by name.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        int: the number of rows.
    """
    conn = _connect(chat_id)
    try:
        if not _has_table(conn, 'user_count_legacy'):
            return 0
        return conn.execute('SELECT COUNT(*) FROM user_count_legacy WHERE username IS NULL').fetchone()[0]
    finally:
        conn.close()

def link_legacy_username(chat_id, legacy_username, user_id):
    """Move the legacy history of a username to a user ID, ignoring the case.

    The 💩 are added to the ones the user already has, without a time.

    Args:
        chat_id (int): the Telegram chat.
        legacy_username (str): the old username.
        user_id (int): Telegram ID of the person it belongs to.

    Returns:
        int: the number of days moved, 0 if there is nothing to link (for instance already linked).
    """
    conn = _connect(chat_id)
    conn.isolation_level = None  # manual transaction control
    try:
        if not _has_table(conn, 'user_count_legacy'):
            return 0
        conn.execute('BEGIN IMMEDIATE')
        try:
            rows = conn.execute('''SELECT date, SUM(count)
                                   FROM user_count_legacy
                                   WHERE username = ? COLLATE NOCASE
                                   GROUP BY date''', (legacy_username,)).fetchall()
            conn.executemany('INSERT INTO poops (user_id, date) VALUES (?, ?)',
                             [(user_id, date) for date, count in rows for _ in range(count)])
            conn.execute('DELETE FROM user_count_legacy WHERE username = ? COLLATE NOCASE', (legacy_username,))
            conn.execute('COMMIT')
        except Exception:
            conn.execute('ROLLBACK')
            raise
        return len(rows)
    finally:
        conn.close()

def link_legacy_by_username(chat_id):
    """Link every legacy username that matches the username of a known user.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        list: [(legacy_username, User, days_moved)] for the links that were made.
    """
    linked = []
    for legacy_username, _ in list_legacy_users(chat_id):
        user = find_user_by_username(chat_id, legacy_username)
        if user is not None:
            linked.append((legacy_username, user, link_legacy_username(chat_id, legacy_username, user.user_id)))
    return linked

def get_first_days(chat_id):
    """The first day with 💩 of every user of the chat.

    Args:
        chat_id (int): the Telegram chat.

    Returns:
        dict: {user_id: 'YYYY-MM-DD'}.
    """
    conn = _connect(chat_id)
    try:
        return dict(conn.execute('SELECT user_id, MIN(date) FROM user_count WHERE count > 0 GROUP BY user_id'))
    finally:
        conn.close()
