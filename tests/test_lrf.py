import pytest

from utils import lrf


def test_the_columns_are_found_whatever_the_year():
    assert lrf.pick_columns(["OBJECTID", "LRF24CD", "LRF24NM", "BNG_E"]) == ("LRF24CD", "LRF24NM")
    assert lrf.pick_columns(["LRF20CD", "LRF20NM"]) == ("LRF20CD", "LRF20NM")


def test_missing_columns_raise_with_the_names_seen():
    with pytest.raises(ValueError, match="OBJECTID"):
        lrf.pick_columns(["OBJECTID", "NAME"])


def test_only_english_forums_are_kept_and_dups_and_empties_are_counted():
    recs = [{"LRF24CD": "E48000001", "LRF24NM": "Avon & Somerset", "geometry": "{}"},
            {"LRF24CD": "W45000001", "LRF24NM": "Dyfed-Powys", "geometry": "{}"},
            {"LRF24CD": "E48000001", "LRF24NM": "Avon & Somerset", "geometry": "{}"},
            {"LRF24CD": "E48000002", "LRF24NM": "Bedfordshire", "geometry": None},
            {"LRF24CD": "", "LRF24NM": "x", "geometry": "{}"}]
    rows, dropped = lrf.lrf_rows(recs, "LRF24CD", "LRF24NM", "2026-12-08T00:00:00")
    assert [r["lrf_id"] for r in rows] == ["E48000001"] and rows[0]["name"] == "Avon & Somerset"
    assert dropped == 2
