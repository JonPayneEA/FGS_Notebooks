# Tests for the data source notes. Run with:  pytest tests
import os
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.data_sources import COLUMNS, nafra_snapshot, record_source, source_record  # noqa: E402


def test_a_record_has_every_column_and_defaults_to_now():
    r = source_record("nafra2_bands", "NaFRA2 band polygons", "t", "NaFRA2 snapshot 2025-11-14", 8, 15174, "39")
    assert list(r) == COLUMNS
    assert isinstance(r["built_at"], datetime) and r["built_at"].tzinfo is None
    assert r["refresh_days"] == 8.0 and r["row_count"] == 15174


def test_a_hand_built_source_has_no_refresh_interval():
    assert source_record("nafra2_rasters", "x", "t", refresh_days=None)["refresh_days"] is None


def test_bad_keys_and_intervals_are_refused():
    with pytest.raises(ValueError):
        source_record("Has Spaces", "x", "t")
    with pytest.raises(ValueError):
        source_record("ok", "x", "t", refresh_days=0)


def test_snapshot_names():
    base = "/Volumes/c/s/rof_rivers_sea/format_GEOPARQUET_rof_rivers_sea/"
    assert nafra_snapshot(base + "SNAPSHOT_2025_11_14_rof_rivers_sea/") == "NaFRA2 snapshot 2025-11-14"
    assert nafra_snapshot(base + "SNAPSHOT_2026_02_06_rof_rivers_sea") == "NaFRA2 snapshot 2026-02-06"
    assert nafra_snapshot(base + "LATEST_rof_rivers_sea/") == "NaFRA2 latest delivery"
    assert nafra_snapshot("/a/b/other/") == "other"
    assert nafra_snapshot("") == "unknown"


def test_recording_never_raises():
    class Broken:
        def __getattr__(self, name):
            raise RuntimeError("no spark")
    assert record_source(Broken(), "t", source_key="ok", label="x", table_name="t") is False
    assert record_source(None, "t", source_key="BAD KEY", label="x", table_name="t") is False


# ---- recording a source after the fact ---------------------------------------------------------------------------------------------------
from datetime import timezone  # noqa: E402

from utils.data_sources import BACKFILL_NOTE, backfill_record, history_built_at, missing_keys  # noqa: E402


def test_history_built_at_ignores_maintenance_operations():
    rows = [{"timestamp": datetime(2026, 1, 5, 9), "operation": "WRITE"},
            {"timestamp": datetime(2026, 2, 1, 3), "operation": "OPTIMIZE"},
            {"timestamp": datetime(2026, 2, 2, 3), "operation": "VACUUM END"},
            {"timestamp": datetime(2026, 1, 20, 9), "operation": "CREATE OR REPLACE TABLE AS SELECT"}]
    assert history_built_at(rows) == datetime(2026, 1, 20, 9)          # the maintenance in February does not count as a build


def test_history_built_at_returns_utc_without_a_zone_and_none_when_nothing_built_it():
    aware = datetime(2026, 3, 1, 12, tzinfo=timezone.utc)
    assert history_built_at([{"timestamp": aware, "operation": "MERGE"}]) == datetime(2026, 3, 1, 12)
    assert history_built_at([{"timestamp": datetime(2026, 1, 1), "operation": "OPTIMIZE"}]) is None
    assert history_built_at([]) is None and history_built_at(None) is None


def test_history_built_at_reads_objects_as_well_as_dicts():
    class Row:
        timestamp = datetime(2026, 4, 1)
        operation = "write"
    assert history_built_at([Row()]) == datetime(2026, 4, 1)            # a Spark Row has attributes; the operation name is not case sensitive


def test_missing_keys_leaves_recorded_sources_alone():
    assert missing_keys(["a", "b", "c"], ["b"]) == ["a", "c"]
    assert missing_keys(["a"], None) == ["a"]


def test_backfill_record_says_where_the_date_came_from():
    spec = {"source_key": "ea_flood_areas", "label": "EA flood warning and alert areas", "table_name": "t", "source_detail": "Environment Agency flood areas feed",
            "refresh_days": 8, "job": "03"}
    r = backfill_record(spec, datetime(2026, 1, 1), 1200)
    assert r["built_at"] == datetime(2026, 1, 1) and r["row_count"] == 1200 and r["job"] == "03"
    assert BACKFILL_NOTE in r["source_detail"] and r["source_detail"].startswith("Environment Agency flood areas feed")
    bare = backfill_record({"source_key": "x", "label": "x", "table_name": "t"}, datetime(2026, 1, 1), None)
    assert bare["source_detail"] == BACKFILL_NOTE and bare["refresh_days"] is None
