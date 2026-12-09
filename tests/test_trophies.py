"""Trophies (#6): streaks every 15 days, 💩 of the month and of the year, /trophies and the midnight announcement."""
from datetime import date, datetime, timedelta, timezone

from caccometro import announce, cmd_records, database, messages
from caccometro.analysis import Period
from caccometro.formatting import format_group_trophies, format_new_period, format_user_trophies
from caccometro.trophies import (SeasonResult, UserTrophies, Winners, monthly_winners, new_streak_trophy, season_results,
                                 _streak_runs, trophies_by_user, yearly_winners)
from conftest import make_context, make_update, run, uid


def days_from(start, n, count=1):
    """Consecutive days as stored rows.

    Args:
        start (str): the first day, 'YYYY-MM-DD'.
        n (int): how many days.
        count (int): the 💩 of each day.

    Returns:
        list: [(date, count)].
    """
    first = date.fromisoformat(start)
    return [((first + timedelta(days=i)).isoformat(), count) for i in range(n)]


# ---------------------------------------------------------------- pure functions

def test_streak_runs_keep_only_runs_of_at_least_15_days():
    rows = days_from("2026-01-01", 14) + days_from("2026-02-01", 47)
    runs = _streak_runs(rows)
    assert [days for _, days in runs] == [47]
    assert UserTrophies(runs, [], []).streak_trophies == 3


def test_days_without_poop_break_the_streak():
    rows = days_from("2026-01-01", 10) + [("2026-01-11", 0)] + days_from("2026-01-12", 10)
    assert _streak_runs(rows) == []


def test_new_streak_trophy_on_every_multiple_of_15():
    rows = days_from("2026-01-01", 30)
    assert new_streak_trophy(rows, date(2026, 1, 15)) == 15
    assert new_streak_trophy(rows, date(2026, 1, 30)) == 30
    assert new_streak_trophy(rows, date(2026, 1, 16)) is None
    assert new_streak_trophy(rows, date(2026, 2, 1)) is None   # no 💩 today


def test_monthly_winners_skip_the_current_month_and_keep_ties():
    users_rows = {
        1: [("2026-09-01", 3), ("2026-10-01", 2), ("2026-11-01", 9)],
        2: [("2026-09-02", 1), ("2026-10-05", 2)],
    }
    winners = monthly_winners(users_rows, date(2026, 11, 16))
    assert winners == {(2026, 9): Winners(3, [1]), (2026, 10): Winners(2, [1, 2])}


def test_yearly_winners_only_completed_years():
    users_rows = {1: [("2025-03-01", 5), ("2026-01-01", 50)], 2: [("2025-07-01", 7)]}
    assert yearly_winners(users_rows, date(2026, 11, 16)) == {2025: Winners(7, [2])}


def test_trophies_by_user_leaves_out_users_without_trophies():
    users_rows = {1: days_from("2026-09-01", 15), 2: [("2026-09-03", 1)], 3: []}
    trophies = trophies_by_user(users_rows, date(2026, 11, 16))
    assert set(trophies) == {1}
    assert trophies[1].months == [(2026, 9)]
    assert trophies[1].streak_trophies == 1


# ---------------------------------------------------------------- messages

def test_group_trophies_ranks_years_then_months_then_streaks():
    trophies = {
        1: UserTrophies([], [(2026, 1), (2026, 2)], []),
        2: UserTrophies([], [(2026, 3)], [2025]),
    }
    text = format_group_trophies(trophies, {1: "@mario", 2: "@luigi"})
    assert text.index("@luigi") < text.index("@mario")
    assert "*@luigi*: 👑 1 · 🏅 1" in text
    assert "*@mario*: 🏅 2" in text


def test_group_trophies_without_any_trophy():
    assert "Ancora nessun trofeo" in format_group_trophies({}, {})


def test_user_trophies_lists_months_and_streaks_and_the_next_goal():
    trophies = UserTrophies([(Period(date(2026, 1, 1), date(2026, 2, 16)), 47)],
                            [(2026, 9), (2026, 10)], [2025])
    text = format_user_trophies("@mario", trophies, current_streak=7)
    assert "👑 💩 dell'anno: 2025" in text
    assert "🏅 💩 del mese (2): ottobre 2026, settembre 2026" in text
    assert "🔥 Serie: 3 trofei" in text
    assert "47 giorni: 01-01-2026 - 16-02-2026" in text
    assert "7 giorni di fila, ne mancano 8 al prossimo trofeo" in text


def test_user_without_trophies_and_without_streak():
    text = format_user_trophies("@mario", None, current_streak=0)
    assert "Ancora nessun trofeo." in text
    assert "Nessuna serie in corso" in text


def test_new_month_message():
    text = format_new_period(date(2026, 11, 1), Winners(52, [1, 2]), None, {1: "@mario", 2: "@luigi"})
    assert "ottobre 2026 è finito" in text
    assert "*@mario* e *@luigi* con 52 💩 a testa" in text
    assert "buon novembre" in text


def test_new_year_message():
    text = format_new_period(date(2027, 1, 1), Winners(31, [1]), Winners(400, [2]), {1: "@mario", 2: "@luigi"})
    assert "Buon anno! Benvenuto 2027!" in text
    assert "💩 di dicembre: *@mario* con 31 💩" in text
    assert "💩 dell'anno 2026: *@luigi* con 400 💩" in text


def test_no_message_when_nobody_won():
    assert format_new_period(date(2026, 11, 1), None, None, {}) is None


# ---------------------------------------------------------------- the reply to a 💩

def test_poop_completing_15_days_announces_the_trophy(seed, monkeypatch):
    seed({"mario": dict(days_from("2026-11-01", 14))})
    monkeypatch.setattr(messages, "now_rome", lambda: datetime(2026, 11, 15, 9, 0))
    first, second = make_update(text="💩"), make_update(text="💩")
    run(messages.handle_message(first, make_context()))
    run(messages.handle_message(second, make_context()))
    assert "Nuovo trofeo!* 15 giorni di fila" in first.message.reply_text.call_args[0][0]
    assert "trofeo" not in second.message.reply_text.call_args[0][0]   # only the first 💩 of the day


def test_poop_without_milestone_has_no_trophy(seed, monkeypatch):
    seed({"mario": dict(days_from("2026-11-01", 3))})
    monkeypatch.setattr(messages, "now_rome", lambda: datetime(2026, 11, 4, 9, 0))
    upd = make_update(text="💩")
    run(messages.handle_message(upd, make_context()))
    assert "trofeo" not in upd.message.reply_text.call_args[0][0]


# ---------------------------------------------------------------- /trophies

def trophies_text(*args, **update_kwargs):
    """Run /trophies and return the text of its reply.

    Args:
        *args: the arguments of the command.
        **update_kwargs: more arguments for make_update().

    Returns:
        str: the reply.
    """
    upd = make_update(**update_kwargs)
    run(cmd_records.trophies_command(upd, make_context(*args)))
    return upd.message.reply_text.call_args[0][0]


def test_trophies_group_board(seed):
    seed({"mario": {"2024-01-01": 3}, "luigi": {"2024-01-02": 1}})
    text = trophies_text()
    assert "Bacheca dei trofei" in text
    assert "*@mario*: 👑 1 · 🏅 1" in text
    assert "@luigi" not in text


def test_trophies_of_another_user(seed):
    seed({"mario": {"2024-01-01": 3}, "luigi": {"2024-01-02": 1}})
    assert "Trofei di @mario" in trophies_text("@mario", username="luigi")


def test_trophies_io_without_data(chat_id):
    text = trophies_text("io")
    assert "Trofei di @mario" in text
    assert "Ancora nessun trofeo." in text


def test_trophies_rejects_extra_arguments(seed):
    seed({"mario": {"2024-01-01": 3}})
    assert "Formato non valido" in trophies_text("@mario", "boh")


# ---------------------------------------------------------------- midnight announcement

def test_chat_ids_from_the_database_files(chat_id, isolated_folders):
    (isolated_folders / "db" / "-1001_bot_data.db.v1.bak").write_bytes(b"")
    (isolated_folders / "db" / "42_bot_data.db").write_bytes(b"")
    assert announce._chat_ids() == [chat_id, 42]


def test_announcement_of_the_month_just_ended(seed, chat_id):
    seed({"mario": {"2026-10-03": 4}, "luigi": {"2026-10-04": 2, "2026-11-01": 9}})
    text = announce._announcement(chat_id, date(2026, 11, 1))
    assert "ottobre 2026 è finito" in text
    assert "*@mario* con 4 💩" in text


def test_no_announcement_when_the_month_had_no_poop(seed, chat_id):
    seed({"mario": {"2026-09-03": 4}})
    assert announce._announcement(chat_id, date(2026, 11, 1)) is None


def test_dry_run_prints_without_sending(seed, capsys, monkeypatch):
    seed({"mario": {"2026-12-03": 4}})
    monkeypatch.setattr(announce, "application", None)   # any use of the bot would fail
    announce.main(["--date", "2027-01-01", "--dry-run"])
    out = capsys.readouterr().out
    assert "Buon anno! Benvenuto 2027!" in out
    assert "💩 dell'anno 2026: *@mario* con 4 💩" in out


def test_nothing_happens_when_it_is_not_the_first_day(seed, monkeypatch):
    seed({"mario": {"2026-10-03": 4}})
    monkeypatch.setattr(announce, "application", None)
    monkeypatch.setattr(announce.asyncio, "run", lambda *a: (_ for _ in ()).throw(AssertionError("no announce")))
    announce.main(["--date", "2026-11-02"])


def test_wait_for_midnight_only_when_it_is_close(monkeypatch):
    slept = []
    monkeypatch.setattr(announce.time, "sleep", slept.append)
    announce._wait_for_midnight(datetime(2026, 11, 30, 23, 0))   # winter: the task starts at 23:00
    announce._wait_for_midnight(datetime(2026, 7, 1, 0, 0, 5))   # summer: it is already midnight
    assert slept == [3600]


def test_wait_for_midnight_returns_the_midnight_it_waited_for(monkeypatch):
    monkeypatch.setattr(announce.time, "sleep", lambda seconds: None)
    assert announce._wait_for_midnight(datetime(2026, 11, 30, 23, 0)) == datetime(2026, 12, 1)
    assert announce._wait_for_midnight(datetime(2026, 7, 1, 0, 0, 5)) is None


def test_announces_for_the_new_day_even_if_the_clock_is_still_before_midnight(monkeypatch):
    """The sleep can end a moment early: the day must come from the midnight waited for, not from the clock."""
    days = []
    monkeypatch.setattr(announce.time, "sleep", lambda seconds: None)
    clock = iter([datetime(2026, 11, 30, 23, 0), datetime(2026, 11, 30, 23, 59, 59)])
    monkeypatch.setattr(announce, "now_rome", lambda: next(clock))
    monkeypatch.setattr(announce, "_announce", lambda today, dry_run=False: days.append(today))
    monkeypatch.setattr(announce.asyncio, "run", lambda value: None)
    announce.main([])
    assert days == [date(2026, 12, 1)]


def test_send_failures_do_not_stop_the_other_chats(seed, chat_id, monkeypatch, isolated_folders):
    seed({"mario": {"2026-10-03": 4}})
    (isolated_folders / "db" / "42_bot_data.db").write_bytes(b"")   # not a database: reading it fails

    sent = []

    class FakeBot:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send_message(self, chat, text, parse_mode=None, reply_markup=None):
            sent.append(chat)
            buttons.append(reply_markup.inline_keyboard[0][0].url)

    buttons = []
    monkeypatch.setattr(announce, "application", type("App", (), {"bot": FakeBot()})())
    run(announce._announce(date(2026, 11, 1)))
    assert sent == [chat_id]
    assert buttons[0].endswith(f"/app?startapp={chat_id}_recap")   # the button opens the recap of the month (#195)


# ---------------------------------------------------------------- conquest seasons (#129)

def ts(year, month, day):
    """The Unix time of a day at noon.

    Args:
        year (int): the year.
        month (int): the month.
        day (int): the day.

    Returns:
        int: the seconds.
    """
    return int(datetime(year, month, day, 12).timestamp())


# Users are plain IDs (1 and 2), tiles are made-up names ("a", "b", ...).
# Q3 (Jul-Sep): user 1 takes a, b, c. Q4 (Oct-Dec): user 2 steals a and takes d, user 1 takes e
HISTORY = [(1, ts(2026, 8, 1), "a"), (1, ts(2026, 8, 2), "b"), (1, ts(2026, 8, 3), "c"),
           (2, ts(2026, 10, 1), "a"), (2, ts(2026, 10, 2), "d"), (1, ts(2026, 10, 3), "e")]


def test_season_results_conqueror_counts_stolen_tiles_and_king_is_the_one_holding_most_at_the_end():
    results = season_results(HISTORY)
    assert results[(2026, 3)] == SeasonResult(3, [1], 1)
    assert results[(2026, 4)] == SeasonResult(2, [2], 1)   # 2 made 2 conquests, but 1 holds b, c, e at the end


def test_season_results_tie_gives_the_title_to_everyone_and_repeating_a_tile_does_not_count():
    history = [(1, ts(2026, 5, 1), "a"), (1, ts(2026, 5, 2), "a"), (2, ts(2026, 5, 3), "b")]
    assert season_results(history)[(2026, 2)] == SeasonResult(1, [1, 2], 1)


def test_season_boundaries_follow_italian_time():
    new_year = int(datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc).timestamp())   # 00:30 of Jan 1st in Italy
    assert list(season_results([(1, new_year, "a")])) == [(2027, 1)]


def test_season_trophies_only_for_completed_seasons():
    trophies = trophies_by_user({}, date(2026, 10, 1), HISTORY)
    assert trophies[1] == UserTrophies([], [], [], [(2026, 3)], [(2026, 3)])   # Q4 is still running
    trophies = trophies_by_user({}, date(2027, 1, 1), HISTORY)
    assert trophies[1].king == [(2026, 3), (2026, 4)] and trophies[2].conqueror == [(2026, 4)]


def test_season_trophies_in_messages():
    trophies = {1: UserTrophies([], [], [], [(2026, 3)], [(2026, 3), (2026, 4)])}
    assert "🚩 1 · ⛰️ 2" in format_group_trophies(trophies, {1: "@mario"})
    text = format_user_trophies("@mario", trophies[1], current_streak=0)
    assert "luglio–settembre 2026" in text and "ottobre–dicembre 2026" in text


def test_new_quarter_message_names_conqueror_and_king():
    season = ((2026, 3), SeasonResult(5, [1, 2], 2))
    text = format_new_period(date(2026, 10, 1), None, None, {1: "@mario", 2: "@luigi"}, season)
    assert "luglio–settembre 2026" in text and "*@mario* e *@luigi* con 5 conquiste a testa" in text
    assert "Re della collina: *@luigi*" in text


def test_announcement_on_the_first_day_of_a_quarter_includes_the_season(seed, chat_id):
    seed({"mario": {"2026-09-03": 1}})
    users = database.get_users(chat_id)
    conn = database._connect(chat_id)
    conn.execute("INSERT INTO poops (user_id, date, loc_ts, cell, lat, lon) VALUES (?, '2026-09-10', ?, 'a', 0, 0)",
                 (next(iter(users)), ts(2026, 9, 10)))
    conn.commit()
    conn.close()
    assert "Stagione luglio–settembre 2026 finita" in announce._announcement(chat_id, date(2026, 10, 1))
    assert "Stagione" not in (announce._announcement(chat_id, date(2026, 11, 1)) or "")


# ---------------------------------------------------------------- the year of a group (#234)

def _daily(rows):
    """Stored rows as the dictionary group_recap reads.

    Args:
        rows (dict): {user_id: [(date, count)]}.

    Returns:
        dict: {user_id: {date: count}}.
    """
    return {user_id: dict(user_rows) for user_id, user_rows in rows.items()}


def test_group_recap_needs_two_people_and_thirty_days():
    from caccometro.trophies import group_recap
    assert group_recap(_daily({1: days_from("2026-01-01", 40)}), [], 2026) is None            # one person
    assert group_recap(_daily({1: days_from("2026-01-01", 20), 2: days_from("2026-02-01", 5)}), [], 2026) is None  # 25 days
    assert group_recap(_daily({1: days_from("2026-01-01", 20), 2: days_from("2026-02-01", 10)}), [], 2026) is not None


def test_group_recap_facts():
    from caccometro.trophies import group_recap
    rows = {1: days_from("2026-01-01", 40, 2) + [("2026-03-05", 7)] + [("2025-12-31", 3)],   # 7 on 5 March
            2: days_from("2026-01-01", 40, 1),
            3: days_from("2026-06-01", 10, 1)}
    recap = group_recap(_daily(rows), [], 2026)
    assert recap.total == 87 + 40 + 10
    assert recap.people == 3
    assert recap.previous_total == 3
    assert [(place, ids) for place, ids, _ in recap.podium] == [(1, [1]), (2, [2]), (3, [3])]
    assert recap.best_day == (date(2026, 3, 5), 7)
    assert recap.day_record == (7, [(1, date(2026, 3, 5))])
    assert recap.months_won == (3, [1])
    assert recap.conqueror is None and recap.king is None


def test_group_recap_ties_share_a_step_and_the_earliest_day_wins():
    from caccometro.trophies import group_recap
    rows = {1: days_from("2026-01-01", 30, 1), 2: days_from("2026-01-01", 30, 1), 3: days_from("2026-02-01", 3, 1)}
    recap = group_recap(_daily(rows), [], 2026)
    assert recap.podium == [(1, [1, 2], 30), (2, [3], 3)]
    assert recap.best_day[0] == date(2026, 1, 1)
    assert recap.best_month == (1, 60)
    assert recap.streak[0] == 30 and [u for u, _ in recap.streak[1]] == [1, 2]


def test_group_recap_streak_is_cut_at_new_year_and_previous_year_is_none_without_data():
    from caccometro.trophies import group_recap
    rows = {1: days_from("2025-12-01", 62), 2: days_from("2026-01-10", 30)}
    recap = group_recap(_daily(rows), [], 2026)
    assert recap.streak[0] == 31 and recap.streak[1][0][1].start == date(2026, 1, 1)
    assert group_recap(_daily({1: days_from("2026-01-01", 30), 2: days_from("2026-01-01", 30)}), [], 2026).previous_total is None


def test_group_recap_counts_seasons_of_the_year_only():
    from caccometro.trophies import group_recap
    stamp = lambda y, m: int(datetime(y, m, 15, 12, tzinfo=timezone.utc).timestamp())
    history = [(1, stamp(2025, 11), "a"), (2, stamp(2026, 2), "b"), (2, stamp(2026, 5), "c"), (1, stamp(2026, 8), "d")]
    rows = {1: days_from("2026-01-01", 30), 2: days_from("2026-01-01", 30)}
    recap = group_recap(_daily(rows), history, 2026)
    assert recap.conqueror == (2, [2])   # the season of 2025 does not count
    assert recap.king is not None and recap.king[0] >= 1


# ---------------------------------------------------------------- the picture of the year in the announcement (#234)

def _busy_year(seed):
    """Two people with 💩 on the first 40 days of 2026.

    Args:
        seed (callable): the fixture that registers users and counts.
    """
    seed({"mario": {d: 2 for d, _ in days_from("2026-01-01", 40)}, "luigi": {d: 1 for d, _ in days_from("2026-01-01", 40)}})


def test_the_picture_of_the_year_is_for_groups_with_enough_to_celebrate_on_the_first_of_january(seed, chat_id):
    _busy_year(seed)
    assert announce._group_card(chat_id, date(2027, 1, 1)).startswith(b"\x89PNG")
    assert announce._group_card(chat_id, date(2026, 12, 1)) is None   # only in January


def test_a_small_group_gets_no_picture(seed, chat_id):
    seed({"mario": {d: 1 for d, _ in days_from("2026-01-01", 40)}})   # one person: no picture
    assert announce._group_card(chat_id, date(2027, 1, 1)) is None
    seed({"luigi": {"2026-02-01": 1}})                                  # two people and 40 days: enough
    assert announce._group_card(chat_id, date(2027, 1, 1)) is not None
    assert announce._group_card(chat_id, date(2028, 1, 1)) is None      # nothing in 2027


def test_the_picture_is_not_for_a_private_chat(seed):
    chat = 71587721
    for name in ("mario", "luigi"):
        database.upsert_user(chat, uid(name), name, name.capitalize())
        for day, _ in days_from("2026-01-01", 40):
            database.add_count(uid(name), day, 1, chat)
    assert announce._group_card(chat, date(2027, 1, 1)) is None


def test_the_picture_follows_the_text(seed, chat_id, monkeypatch):
    _busy_year(seed)
    sent = []

    class FakeBot:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send_message(self, chat, text, parse_mode=None, reply_markup=None):
            sent.append("text")

        async def send_photo(self, chat, photo, caption=None, read_timeout=None):
            sent.append(("photo", caption))

    monkeypatch.setattr(announce, "application", type("App", (), {"bot": FakeBot()})())
    run(announce._announce(date(2027, 1, 1)))
    assert sent == ["text", ("photo", "Il vostro 2026 in una foto 💩")]


def test_the_text_goes_out_even_when_the_picture_fails(seed, chat_id, monkeypatch):
    _busy_year(seed)
    sent = []

    class FakeBot:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send_message(self, chat, text, parse_mode=None, reply_markup=None):
            sent.append("text")

        async def send_photo(self, *args, **kwargs):
            raise RuntimeError("503")

    monkeypatch.setattr(announce, "application", type("App", (), {"bot": FakeBot()})())
    run(announce._announce(date(2027, 1, 1)))
    assert sent == ["text"]


def test_dry_run_saves_the_picture(seed, chat_id, capsys, monkeypatch, tmp_path):
    _busy_year(seed)
    monkeypatch.setattr(announce, "PROJECT_DIR", tmp_path)
    monkeypatch.setattr(announce, "application", None)
    announce.main(["--date", "2027-01-01", "--dry-run"])
    assert (tmp_path / "samples" / f"group_recap_{chat_id}.png").read_bytes().startswith(b"\x89PNG")
    assert "picture of the year saved" in capsys.readouterr().out


def test_a_picture_that_cannot_be_drawn_does_not_silence_the_text(seed, chat_id, monkeypatch):
    _busy_year(seed)
    sent = []

    class FakeBot:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send_message(self, chat, text, parse_mode=None, reply_markup=None):
            sent.append("text")

    monkeypatch.setattr(announce, "application", type("App", (), {"bot": FakeBot()})())
    monkeypatch.setattr(announce, "_group_card", lambda chat, today: 1 / 0)
    run(announce._announce(date(2027, 1, 1)))
    assert sent == ["text"]


def test_the_picture_names_a_user_the_chat_does_not_know_by_the_id(seed, chat_id):
    _busy_year(seed)
    database.add_count(4242, "2026-03-01", 99, chat_id)   # counted, never registered: the podium names it by the ID
    assert announce._group_card(chat_id, date(2027, 1, 1)).startswith(b"\x89PNG")
