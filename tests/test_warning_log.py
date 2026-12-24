"""A warning that flickers in the feed is a new event each time; a repeated run is not."""
from datetime import datetime, timedelta, timezone

import pandas as pd

from utils.warning_history import build_history, combine_events, events_from_log
from utils.warning_log import rows_to_append

UTC = timezone.utc
T0 = datetime(2026, 7, 1, 9, 0, tzinfo=UTC)


def row(kind, poll, level=2, area="011FWFNC1D", aware=True):
    fix = (lambda t: t) if aware else (lambda t: t.replace(tzinfo=None))
    return {"flood_area_id": area, "change_type": kind, "severity_level": level, "time_raised": fix(T0), "time_severity_changed": fix(T0),
            "time_message_changed": None, "ingested_at": T0 + timedelta(minutes=15 * poll), "log_id": f"{area}-{kind}"}


def replay(kinds):
    """Run a list of (kind, poll) through rows_to_append one poll at a time, as job 11 does, with the log read back as Spark gives it."""
    log = []
    for kind, poll in kinds:
        newest = {r["flood_area_id"]: r for r in sorted(log, key=lambda r: r["ingested_at"])}
        new, _, _ = rows_to_append([row(kind, poll)], {r["log_id"] for r in log}, newest)
        log += [{k: v.replace(tzinfo=None) if k.startswith("time_") and v is not None else v for k, v in r.items()} for r in new]
    return log


def test_a_repeated_run_adds_nothing():
    assert [r["change_type"] for r in replay([("NEW", 1), ("NEW", 2)])] == ["NEW"]
    assert [r["change_type"] for r in replay([("NEW", 1), ("CLOSED", 2), ("CLOSED", 3)])] == ["NEW", "CLOSED"]


def test_a_warning_that_returns_and_leaves_again_is_logged_each_time():
    log = replay([("NEW", 1), ("CLOSED", 5), ("NEW", 6), ("NEW", 7), ("CLOSED", 9)])          # poll 7 repeats poll 6 after a failed run
    assert [r["change_type"] for r in log] == ["NEW", "CLOSED", "NEW", "CLOSED"]
    assert len({r["log_id"] for r in log}) == 4


def history(kinds):
    ev, report = events_from_log(pd.DataFrame(replay(kinds)))
    ev, _ = combine_events(ev)
    episodes, periods, _ = build_history(ev)
    return episodes, periods, report


def test_the_history_joins_the_spells_of_one_warning():
    episodes, periods, report = history([("NEW", 1), ("CLOSED", 5), ("NEW", 6)])
    assert len(episodes) == 1 and len(periods) == 1 and bool(episodes.iloc[0]["is_open"]) and report["rejoined"] == 1
    episodes, _, _ = history([("NEW", 1), ("CLOSED", 5), ("NEW", 6), ("CLOSED", 10)])
    assert len(episodes) == 1 and episodes.iloc[0]["ended_by"] == "dropped_from_feed"
    assert episodes.iloc[0]["end_time"] == pd.Timestamp("2026-07-01 11:30")


def test_a_new_warning_after_a_close_is_still_a_second_episode():
    log = pd.DataFrame(replay([("NEW", 1), ("CLOSED", 5)]) + [
        dict(row("NEW", 40, aware=False), time_severity_changed=datetime(2026, 7, 1, 18, 0), log_id="later")])
    ev, report = events_from_log(log)
    episodes, _, _ = build_history(combine_events(ev)[0])
    assert len(episodes) == 2 and report["rejoined"] == 0
