# =============================================================================
# utils/archive_days.py
# Which days of the EA readings archive job 10 should load, and which days it may release from the live table. Plain dates, so it is tested without Spark.
#
# The archive file for a day appears late, and sometimes later than the nightly run. The EA keeps the files for about 28 days, so a day missed once can
# still be loaded until then. A day may leave the live table only when the archive holds it: until then the live readings are the only copy.
# =============================================================================

from datetime import timedelta

WINDOW_DAYS = 28       # how far back a missing day is still looked for
MAX_CATCH_UP = 5       # missing days loaded in one run, so a long gap cannot use up the master's time limit


def missing_days(target, held, first_held, window_days=WINDOW_DAYS):
    """
    The days before `target` that the archive table lacks, oldest first (the oldest file is the next to be withdrawn).

    Args:
        target:     The latest day whose file should exist (yesterday).
        held:       The dates the archive table holds, at least those in the window.
        first_held: The earliest date in the whole table, or None if it is empty. Days before it were never loaded and are not gaps.
        window_days: How many days to look at, `target` included.
    """
    if first_held is None:
        return []
    start = max(target - timedelta(days=window_days - 1), first_held)
    held = set(held)
    return [d for d in (start + timedelta(days=i) for i in range((target - start).days)) if d not in held]


def days_to_release(held, live_days):
    """The held days to compare with the live table: from the day before its first reading to the day after its last, because the archive files a reading
    under the FILE's date, which can be a day away from the reading's own. Days further back have nothing live to release."""
    if not held or not live_days:
        return []
    first, last = min(live_days) - timedelta(days=1), max(live_days) + timedelta(days=1)
    return sorted(d for d in held if first <= d <= last)


def days_to_load(target, held, first_held, force=False, window_days=WINDOW_DAYS):
    """`target` first, unless it is held and not forced, then the missing days, oldest first. Job 10 stops after MAX_CATCH_UP of those have been
    loaded or have failed; a file the EA does not have costs nothing and does not count, so files that never arrive cannot block the days after them."""
    first = [target] if force or target not in set(held) else []
    return first + missing_days(target, held, first_held, window_days)
