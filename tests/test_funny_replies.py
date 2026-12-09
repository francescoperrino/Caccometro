"""Funny replies (#160): the sentence around the count depends on the Italian hour and on the count of the day."""
import asyncio
from datetime import date, datetime

import pytz

from caccometro import config, database, formatting, messages
from caccometro.formatting import _poop_pool, poop_sentence
from conftest import make_context, make_update

SENTENCES = formatting._poop_sentences()
ROME = pytz.timezone("Europe/Rome")


def test_the_time_slots_start_at_the_right_hour():
    slots = {h: formatting._slot(h) for h in (0, 4, 5, 8, 9, 11, 12, 14, 15, 18, 19, 23)}
    assert slots == {0: "night", 4: "night", 5: "early", 8: "early", 9: "morning", 11: "morning", 12: "lunch",
                     14: "lunch", 15: "afternoon", 18: "afternoon", 19: "evening", 23: "evening"}


def test_easter_and_the_kind_of_day():
    assert [config.easter(y) for y in (2024, 2025, 2026, 2027)] == [
        date(2024, 3, 31), date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28)]
    kinds = {d: config.day_kind(d) for d in (date(2026, 12, 9), date(2026, 12, 12), date(2026, 12, 13),
                                             date(2026, 12, 8), date(2026, 4, 6), date(2026, 4, 5), date(2026, 8, 15))}
    assert kinds == {date(2026, 12, 9): "work", date(2026, 12, 12): "weekend", date(2026, 12, 13): "weekend",
                     date(2026, 12, 8): "holiday", date(2026, 4, 6): "holiday", date(2026, 4, 5): "holiday",
                     date(2026, 8, 15): "holiday"}


def test_bridge_days():
    kinds = {d: config.day_kind(d) for d in (date(2026, 12, 7), date(2026, 12, 8), date(2026, 1, 2), date(2026, 12, 25),
                                             date(2026, 12, 24), date(2027, 3, 26), date(2026, 5, 1), date(2026, 4, 24))}
    assert kinds == {date(2026, 12, 7): "bridge", date(2026, 12, 8): "holiday", date(2026, 1, 2): "bridge",
                     date(2026, 12, 25): "holiday", date(2026, 12, 24): "work", date(2027, 3, 26): "work",
                     date(2026, 5, 1): "holiday", date(2026, 4, 24): "work"}


def test_the_weekdays_between_christmas_and_new_year_are_bridges():
    # 2026: Sunday 27, Monday 28 to Thursday 31; 2027: Monday 27 to Friday 31; 2024: Friday 27 and Monday 30, Tuesday 31
    kinds = [config.day_kind(date(y, 12, d)) for y, d in
             ((2026, 24), (2026, 26), (2026, 27), (2026, 28), (2026, 31), (2027, 27), (2027, 31), (2024, 27), (2024, 30))]
    assert kinds == ["work", "holiday", "weekend", "bridge", "bridge", "bridge", "bridge", "bridge", "bridge"]


def test_a_bridge_has_its_own_ambiguous_sentences_and_neither_work_jokes_nor_day_off_ones():
    for hour in (10, 13, 16):
        pool = set(_poop_pool(hour, 2, "bridge"))
        assert pool == set(SENTENCES[formatting._slot(hour)] + SENTENCES[("bridge", None)] + SENTENCES["any"])


def test_work_jokes_only_on_working_days():
    work = {s for k, pool in SENTENCES.items() if k[0] == "work" for s in pool}
    assert work and work <= set(_poop_pool(10, 2)) | set(_poop_pool(13, 2)) | set(_poop_pool(16, 2))
    for kind in ("weekend", "holiday"):
        for hour in (10, 13, 16):
            assert not work & set(_poop_pool(hour, 2, kind))
            assert set(SENTENCES[(kind, None)]) <= set(_poop_pool(hour, 2, kind))


def test_the_second_poop_is_answered_by_the_slot_and_the_generic_sentences():
    assert _poop_pool(13, 2) == SENTENCES["lunch"] + SENTENCES[("work", "lunch")] + SENTENCES["any"]


def test_the_first_and_the_third_poop_use_their_own_sentences_of_the_slot_when_there_are_some():
    assert _poop_pool(3, 1) == SENTENCES[("first", "night")]
    assert _poop_pool(13, 3) == SENTENCES[("third", "lunch")]
    assert _poop_pool(13, 7) == SENTENCES[("third", "lunch")]


def test_otherwise_they_add_their_count_sentences_to_those_of_the_slot():
    assert _poop_pool(10, 1) == (SENTENCES["morning"] + SENTENCES[("work", "morning")] + SENTENCES["any"]
                                 + SENTENCES[("first", None)])
    assert _poop_pool(20, 3) == SENTENCES["evening"] + SENTENCES["any"] + SENTENCES[("third", None)]


def test_every_sentence_has_the_name_and_every_pool_is_used_in_full():
    assert all("{name}" in s for pool in SENTENCES.values() for s in pool)
    seen = {poop_sentence("X", 10, 2) for _ in range(300)}
    assert seen == {s.format(name="X") for s in _poop_pool(10, 2)}


def reply_at(hour, text="💩"):
    """The reply to a message sent at a given Italian hour.

    Args:
        hour (int): the hour.
        text (str): the text of the message.

    Returns:
        str: the reply.
    """
    sent = ROME.localize(datetime(2026, 11, 19, hour, 30))
    upd = make_update(text=text, date=sent)
    asyncio.run(messages.handle_message(upd, make_context()))
    return upd.message.reply_text.call_args[0][0]


def test_the_reply_always_has_the_count_and_the_reminder(chat_id):
    for count in (1, 2, 3):
        reply = reply_at(7)
        assert f"💩 oggi: {count}\n" in reply and reply.endswith("conquistare la zona!")
        assert reply.split("\n")[0].format(name="") != ""


def test_the_reply_follows_the_italian_hour_of_the_message(chat_id):
    first_line = reply_at(3).split("\n")[0]  # the first 💩 at 3:30 has only night sentences
    assert first_line in {s.format(name="@mario") for s in SENTENCES[("first", "night")]}


def test_the_english_reply(chat_id):
    database.set_language(chat_id, "en")
    assert "💩 today: 1\n" in reply_at(10)


# ---------------------------------------------------------------- the first poop of a public holiday (#232)

HOLIDAYS_OF_2026 = {date(2026, 1, 1): "newyear", date(2026, 1, 6): "epiphany", date(2026, 4, 5): "easter",
                    date(2026, 4, 6): "easter_monday", date(2026, 4, 25): "liberation", date(2026, 5, 1): "labour",
                    date(2026, 6, 2): "republic", date(2026, 8, 15): "ferragosto", date(2026, 11, 1): "allsaints",
                    date(2026, 12, 8): "immaculate", date(2026, 12, 25): "christmas", date(2026, 12, 26): "stephen"}


def test_every_public_holiday_has_its_name_and_other_days_none():
    assert {d: config.holiday_name(d) for d in HOLIDAYS_OF_2026} == HOLIDAYS_OF_2026
    assert config.holiday_name(date(2026, 12, 24)) is None and config.holiday_name(date(2026, 4, 7)) is None
    assert (config.holiday_name(date(2027, 3, 28)), config.holiday_name(date(2027, 3, 29))) == ("easter", "easter_monday")
    assert (config.holiday_name(date(2028, 4, 16)), config.holiday_name(date(2028, 4, 17))) == ("easter", "easter_monday")
    assert all(config.is_holiday(d) for d in HOLIDAYS_OF_2026) and not config.is_holiday(date(2026, 12, 24))


def test_every_holiday_has_two_sentences_of_its_own():
    for name in HOLIDAYS_OF_2026.values():
        assert len(SENTENCES[("holiday", name)]) == 2


def test_the_first_poop_of_a_holiday_has_only_the_sentences_of_that_holiday_at_any_hour():
    for hour in (3, 7, 10, 13, 16, 21):
        assert _poop_pool(hour, 1, "holiday", "christmas") == SENTENCES[("holiday", "christmas")]


def test_from_the_second_poop_on_a_holiday_is_like_any_other_holiday():
    for count in (2, 3, 5):
        assert _poop_pool(10, count, "holiday", "christmas") == _poop_pool(10, count, "holiday")


def test_a_day_that_is_not_a_holiday_is_unchanged():
    assert _poop_pool(10, 1, "work") == _poop_pool(10, 1, "work", None)
    assert _poop_pool(3, 1, "weekend", None) == SENTENCES[("first", "night")]


def test_the_reply_to_the_first_poop_on_christmas_greets_christmas(chat_id):
    sent = ROME.localize(datetime(2026, 12, 25, 10, 30))
    upd = make_update(text="💩", date=sent)
    asyncio.run(messages.handle_message(upd, make_context()))
    first_line = upd.message.reply_text.call_args[0][0].split("\n")[0]
    assert first_line in {s.format(name="@mario") for s in SENTENCES[("holiday", "christmas")]}
    upd = make_update(text="💩", date=ROME.localize(datetime(2026, 12, 25, 11, 30)))
    asyncio.run(messages.handle_message(upd, make_context()))   # the second one is a generic holiday sentence
    assert upd.message.reply_text.call_args[0][0].split("\n")[0] not in {s.format(name="@mario") for s in SENTENCES[("holiday", "christmas")]}
