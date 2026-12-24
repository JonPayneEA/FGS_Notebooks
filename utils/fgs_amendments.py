# =============================================================================
# utils/fgs_amendments.py
# Pure Python: what changed between the first version of a Flood Guidance Statement and an amended one.
# No Spark, so it can be tested without Databricks. Used by jobs/18_fgs_changes.
#
# WHY A COPY IS KEPT. An amendment has the same statement number, and job 07 replaces the statement's rows when it
# arrives. So job 18 keeps each version's worst risk per constituency, day and flood source in fgs_statement_versions.
# Every version also has one marker row with no constituency, so a quiet version is still on record.
#
# FIRST means the first version job 18 saw. If a statement was amended before the pipeline first read it, that
# earlier text was never here to compare with.
# =============================================================================


def _key(cell):
    return cell["constituency_id"], str(cell["forecast_date"]), cell["source"]


def version_seen(kept, last_modified_at) -> bool:
    """Whether this version is already in `kept`, the rows held for the statement."""
    return any((r["last_modified_at"] or "") == (last_modified_at or "") for r in kept)


def first_version(kept):
    """(last_modified_at, cells) of the version recorded first, or (None, []) when none is held."""
    if not kept:
        return None, []
    first = min(kept, key=lambda r: r["recorded_at"])["last_modified_at"]
    return first, [r for r in kept if r["last_modified_at"] == first and r["constituency_id"] is not None]


def compare_cells(first, new) -> list:
    """One dict per constituency, day and flood source whose worst risk differs. Unchanged cells are left out.
    change_type is new, escalated, de_escalated or cleared, as in fgs_constituency_changes."""
    a, b = {_key(c): c for c in first}, {_key(c): c for c in new}
    out = []
    for key in sorted(a.keys() | b.keys()):
        before = int(a[key]["risk_rank"]) if key in a else 0
        after = int(b[key]["risk_rank"]) if key in b else 0
        if before == after:
            continue
        kind = "new" if before == 0 else "cleared" if after == 0 else "escalated" if after > before else "de_escalated"
        out.append({"constituency_id": key[0], "constituency_name": (b.get(key) or a[key])["constituency_name"], "forecast_date": key[1],
                    "source": key[2], "previous_rank": before, "new_rank": after, "rank_change": after - before, "change_type": kind})
    return out
