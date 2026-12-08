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
