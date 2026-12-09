import pytest

from utils import ctyua


def test_the_columns_are_found_whatever_the_year():
    assert ctyua.pick_columns(["OBJECTID", "CTYUA24CD", "CTYUA24NM", "BNG_E"]) == ("CTYUA24CD", "CTYUA24NM")
    assert ctyua.pick_columns(["CTYUA20CD", "CTYUA20NM"]) == ("CTYUA20CD", "CTYUA20NM")


def test_missing_columns_raise_with_the_names_seen():
    with pytest.raises(ValueError, match="OBJECTID"):
        ctyua.pick_columns(["OBJECTID", "NAME"])


def test_only_english_authorities_are_kept_and_dups_and_empties_are_counted():
    recs = [{"CTYUA24CD": "E06000001", "CTYUA24NM": "Hartlepool", "geometry": "{}"},
            {"CTYUA24CD": "E10000003", "CTYUA24NM": "Cambridgeshire", "geometry": "{}"},
            {"CTYUA24CD": "E09000001", "CTYUA24NM": "City of London", "geometry": "{}"},
            {"CTYUA24CD": "W06000001", "CTYUA24NM": "Isle of Anglesey", "geometry": "{}"},
            {"CTYUA24CD": "S12000005", "CTYUA24NM": "Clackmannanshire", "geometry": "{}"},
            {"CTYUA24CD": "E06000001", "CTYUA24NM": "Hartlepool", "geometry": "{}"},
            {"CTYUA24CD": "E06000002", "CTYUA24NM": "Middlesbrough", "geometry": None},
            {"CTYUA24CD": "", "CTYUA24NM": "x", "geometry": "{}"}]
    rows, dropped = ctyua.ctyua_rows(recs, "CTYUA24CD", "CTYUA24NM", "2026-12-08T00:00:00")
    assert [r["ctyua_id"] for r in rows] == ["E06000001", "E10000003", "E09000001"] and rows[0]["name"] == "Hartlepool"
    assert dropped == 2
