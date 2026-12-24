# Tests for comparing an amended statement with its own first version.  Run with:  pytest tests
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.fgs_amendments import compare_cells, first_version, version_seen  # noqa: E402


def cell(constituency, day, source, rank):
    return {"constituency_id": constituency, "constituency_name": constituency.lower(), "forecast_date": day, "source": source, "risk_rank": rank}


def test_each_kind_of_change_is_named_and_an_unchanged_cell_is_left_out():
    first = [cell("A", "2026-12-01", "river", 2), cell("B", "2026-12-01", "river", 3), cell("C", "2026-12-01", "river", 1), cell("D", "2026-12-01", "river", 2)]
    new = [cell("A", "2026-12-01", "river", 3), cell("B", "2026-12-01", "river", 2), cell("D", "2026-12-01", "river", 2), cell("E", "2026-12-02", "coastal", 4)]
    out = {r["constituency_id"]: (r["change_type"], r["previous_rank"], r["new_rank"], r["rank_change"]) for r in compare_cells(first, new)}
    assert out == {"A": ("escalated", 2, 3, 1), "B": ("de_escalated", 3, 2, -1), "C": ("cleared", 1, 0, -1), "E": ("new", 0, 4, 4)}


def test_days_and_sources_are_compared_separately():
    out = compare_cells([cell("A", "2026-12-01", "river", 2)], [cell("A", "2026-12-02", "river", 2)])
    assert sorted((r["forecast_date"], r["change_type"]) for r in out) == [("2026-12-01", "cleared"), ("2026-12-02", "new")]


def row(modified, recorded, constituency=None, rank=None):
    return {"last_modified_at": modified, "recorded_at": recorded, "constituency_id": constituency, "constituency_name": constituency,
            "forecast_date": "2026-12-01" if constituency else None, "source": "river" if constituency else None, "risk_rank": rank}


def test_the_first_version_is_the_first_one_recorded_and_its_marker_row_is_not_a_cell():
    kept = [row("m2", "t2"), row("m2", "t2", "A", 3), row("m1", "t1"), row("m1", "t1", "A", 2)]
    modified, cells = first_version(kept)
    assert modified == "m1" and [(c["constituency_id"], c["risk_rank"]) for c in cells] == [("A", 2)]


def test_a_quiet_first_version_is_a_version_with_no_cells():
    assert first_version([row("m1", "t1")]) == ("m1", [])
    assert first_version([]) == (None, [])


def test_a_version_is_seen_once_and_a_missing_time_counts_as_empty():
    kept = [row("", "t1")]
    assert version_seen(kept, None) and version_seen(kept, "")
    assert not version_seen(kept, "m2")
