"""Which archive days job 10 loads. The case that matters: a file that was late on the night is still loaded later."""
from datetime import date, timedelta

from utils.archive_days import days_to_load, missing_days

T = date(2026, 12, 23)


def held(*missing, back=60):
    return {T - timedelta(days=i) for i in range(back)} - set(missing)


def test_a_normal_night_loads_yesterday_only():
    assert days_to_load(T, held(T), T - timedelta(days=59)) == [T]


def test_nothing_to_load_when_every_day_is_held():
    assert days_to_load(T, held(), T - timedelta(days=59)) == []
    assert days_to_load(T, held(), T - timedelta(days=59), force=True) == [T]


def test_a_day_whose_file_was_late_is_loaded_on_a_later_night():
    late = T - timedelta(days=1)
    assert days_to_load(T, held(T, late), T - timedelta(days=59)) == [T, late]
    assert days_to_load(T, held(late), T - timedelta(days=59)) == [late]        # yesterday already in, the gap still found


def test_yesterday_goes_first_and_then_the_oldest_gap():
    gaps = [T - timedelta(days=i) for i in range(1, 11)]
    assert days_to_load(T, held(T, *gaps), T - timedelta(days=59)) == [T] + sorted(gaps)


def test_days_the_ea_has_withdrawn_or_that_were_never_loaded_are_not_asked_for():
    assert missing_days(T, held(T - timedelta(days=40)), T - timedelta(days=59)) == []
    assert missing_days(T, {T - timedelta(days=3)}, T - timedelta(days=3)) == [T - timedelta(days=2), T - timedelta(days=1)]
    assert missing_days(T, set(), None) == []
