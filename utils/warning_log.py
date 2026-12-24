# =============================================================================
# utils/warning_log.py
# Which change events job 11 should add to flood_warnings_log. Plain dicts, so it is tested without Spark.
#
# Each event's number (log_id) is made from its content: the area, the kind of change and the warning's own times. So a run that failed after writing the log
# can be repeated without adding its rows twice. But the same content can also be a second, real event: a warning that drops out of the feed for one poll and
# comes back unchanged, or drops out again. The area's newest log row tells the two apart. If it is the same event, this is a repeat of a failed run. If
# something else has happened to the area since, the event is real, and its number takes the time of the poll as well.
# =============================================================================

import uuid
from datetime import timezone

TIME_FIELDS = ("time_raised", "time_severity_changed", "time_message_changed")


def _utc(t):
    """A time without its zone, in UTC. Spark returns times without one; the API's are read with one."""
    if t is None or getattr(t, "tzinfo", None) is None:
        return t
    return t.astimezone(timezone.utc).replace(tzinfo=None)


def same_event(a: dict, b: dict) -> bool:
    """Whether two log rows describe the same change: area, kind, severity and the warning's own times. The time of the poll is not compared."""
    return (all(a.get(k) == b.get(k) for k in ("flood_area_id", "change_type", "severity_level"))
            and all(_utc(a.get(k)) == _utc(b.get(k)) for k in TIME_FIELDS))


def rows_to_append(candidates, logged_ids, newest_by_area):
    """
    The candidate rows to add to the log.

    Args:
        candidates:     Rows built by this poll, at most one for each area, each with log_id, change_type and ingested_at.
        logged_ids:     Those candidates' log_ids that the log already holds.
        newest_by_area: {flood_area_id: the area's newest log row}, for at least the areas whose log_id is already held.

    Returns:
        (rows, repeats, returns): the rows to add; how many were left out as repeats of a failed run; and how many were given a new number because
        the same change has really happened again.
    """
    rows, repeats, returns = [], 0, 0
    for r in candidates:
        newest = newest_by_area.get(r["flood_area_id"])
        if newest is not None and same_event(r, newest):
            repeats += 1
        elif r["log_id"] in logged_ids:
            returns += 1
            rows.append(dict(r, log_id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{r['log_id']}|{_utc(r['ingested_at']).isoformat()}"))))
        else:
            rows.append(r)
    return rows, repeats, returns
