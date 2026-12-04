# Tests for clipping flood risk band polygons to warning areas. Run with:  pytest tests
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

shapely = pytest.importorskip("shapely")
pytest.importorskip("pyproj")
import pandas as pd  # noqa: E402
from shapely.geometry import LineString, box  # noqa: E402

from utils.nafra_clip import areas_signature, clip_batch, merge_pieces, pieces_table, to_geojson_wgs84  # noqa: E402

AREA_A = box(400000, 400000, 401000, 401000)     # 1 km square
AREA_B = box(405000, 400000, 406000, 401000)


def test_only_the_part_inside_each_area_is_kept_and_far_areas_are_skipped():
    band = box(400500, 400500, 402000, 402000)    # overlaps A by 500 x 500 m, misses B
    out = clip_batch([band], [3], [AREA_A, AREA_B])
    assert len(out) == 1
    a, rank, piece = out[0]
    assert (a, rank) == (0, 3) and piece.area == pytest.approx(250000)


def test_unknown_and_zero_bands_and_empty_geometries_are_skipped():
    out = clip_batch([box(400000, 400000, 400100, 400100)] * 3 + [None], [0, 9, 2, 2], [AREA_A])
    assert [(a, r) for a, r, _ in out] == [(0, 2)]


def test_an_invalid_polygon_is_repaired_not_fatal():
    bowtie = shapely.Polygon([(400000, 400000), (400500, 400500), (400500, 400000), (400000, 400500)])
    assert not bowtie.is_valid
    out = clip_batch([bowtie], [4], [AREA_A])
    assert out and all(p.is_valid for _, _, p in out)


def test_a_shared_edge_leaves_no_line_behind():
    touching = box(401000, 400000, 402000, 401000)      # shares only the edge with A
    assert clip_batch([touching], [2], [AREA_A]) == []


def test_pieces_from_two_tiles_join_per_area_and_band_and_slivers_go():
    pieces = [(0, 3, box(400000, 400000, 400500, 401000)), (0, 3, box(400500, 400000, 401000, 401000)),
              (0, 4, box(400000, 400000, 400001, 400001))]
    merged = merge_pieces(pieces)
    assert merged[(0, 3)].area == pytest.approx(1_000_000)
    assert (0, 4) not in merged                          # 1 m2 is a sliver


def test_geojson_is_in_longitude_and_latitude_and_the_table_carries_provenance():
    g = box(400000, 400000, 400500, 400500)
    lon, lat = json.loads(to_geojson_wgs84(g))["coordinates"][0][0]
    assert -2.1 < lon < -1.9 and 53.4 < lat < 53.6
    areas = pd.DataFrame({"kind": ["flood_warning"], "area_id": ["011FWFNX1"], "area_m2": [1_000_000.0]})
    t = pieces_table({(0, 3): g}, areas, "2026-12-03T10:00:00")
    assert list(t["band"]) == ["Medium"] and t["share_of_area"].iloc[0] == pytest.approx(0.25)
    assert t["area_id"].iloc[0] == "011FWFNX1" and t["built_at"].iloc[0] == "2026-12-03T10:00:00"


def test_the_area_signature_ignores_order_and_changes_with_a_boundary_or_an_added_area():
    a = areas_signature(["flood_warning", "flood_alert"], ["A1", "B2"], ["g1", "g2"])
    assert a == areas_signature(["flood_alert", "flood_warning"], ["B2", "A1"], ["g2", "g1"])
    assert a != areas_signature(["flood_warning", "flood_alert"], ["A1", "B2"], ["g1", "g2 moved"])
    assert a != areas_signature(["flood_warning"], ["A1"], ["g1"])


def test_geojson_falls_back_to_rounding_when_set_precision_refuses_a_shape(monkeypatch):
    import json
    import shapely
    from shapely.geometry import box
    from utils import nafra_clip

    def refuse(*a, **k):
        raise shapely.errors.GEOSException("TopologyException: unable to assign free hole to a shell")

    monkeypatch.setattr(nafra_clip.shapely, "set_precision", refuse)
    out = json.loads(nafra_clip.to_geojson_wgs84(box(500000, 300000, 500100, 300100)))
    assert out["type"] == "Polygon"
    assert all(len(str(v).split(".")[-1]) <= 5 for ring in out["coordinates"] for pt in ring for v in pt)
