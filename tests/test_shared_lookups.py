"""The two lookups several jobs share: the share of an area in each boundary (06, 41, 42), and one MP per constituency (13, 14, 19)."""
import pytest

gpd = pytest.importorskip("geopandas")
from shapely.geometry import box  # noqa: E402

from utils.geo import shares_in_boundaries  # noqa: E402
from utils.helpers import constituency_name_key, mp_by_constituency_sql  # noqa: E402

BOUNDS = gpd.GeoDataFrame({"lrf_id": ["W", "E"], "name": ["West", "East"]}, geometry=[box(0, 0, 100, 100), box(100, 0, 200, 100)], crs=27700)


def areas(**shapes):
    return gpd.GeoDataFrame({"ea_area_code": list(shapes), "ea_area_type": "flood_warning", "ea_area_name": [None] * len(shapes)},
                            geometry=list(shapes.values()), crs=27700)


def test_an_area_across_two_boundaries_is_shared_between_them_and_touching_does_not_count():
    rows, report = shares_in_boundaries(areas(A=box(80, 0, 120, 10), B=box(50, 0, 100, 10)), BOUNDS, "lrf_id", 1.0)
    assert {(r["ea_area_code"], r["boundary_id"]): r["intersection_pct"] for r in rows} == {("A", "W"): 0.5, ("A", "E"): 0.5, ("B", "W"): 1.0}
    assert report == {"pairs": 4, "touching": 1, "errors": 0}
    assert rows[0]["boundary_name"] in ("West", "East") and rows[0]["ea_area_name"] == "" and rows[0]["type_code"] == ""


def test_no_overlap_at_all_is_an_error_not_an_empty_table():
    with pytest.raises(Exception, match="No lookup rows"):
        shares_in_boundaries(areas(A=box(200, 0, 210, 10)), BOUNDS, "lrf_id", 1.0)


def test_the_mp_lookup_keeps_one_mp_for_each_name_key():
    sql = " ".join(mp_by_constituency_sql("db.mps").split())
    key = " ".join(constituency_name_key("m.constituency_name").split())
    assert sql.startswith("mp AS (") and f"PARTITION BY {key} ORDER BY m.member_id" in sql and "FROM db.mps m" in sql and sql.endswith("WHERE rn = 1 )")
