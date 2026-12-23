# Tests for the warning area exposure helpers. Run with:  pytest tests
import os
import sys

import numpy as np
import pandas as pd
import pytest
import shapely
from shapely.geometry import box

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.area_exposure import (  # noqa: E402
    UNIQUE_SPLIT, VALUE_COLS, combine_tiles, constituency_with_gap, coverage_with_gap, area_cell_scores, area_neighbourhoods, checkpoint_from_bytes, checkpoint_to_bytes, finish_area_geographies, finish_areas, load_tile_checkpoint, save_tile_checkpoint, tile_signature, point_values, site_membership, site_stats, tile_stats, to_bng_polygons,
)
from utils.grid_build import points_to_cells  # noqa: E402


def make_points():
    # six addresses on a line; the areas below are boxes along x
    return pd.DataFrame({
        "easting": [100.0, 300.0, 500.0, 700.0, 900.0, 5000.0], "northing": [100.0] * 6,
        "people": [2.0, 4.0, 6.0, 8.0, 10.0, 12.0], "households": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0], "over65": [0.0, 1.0, 1.0, 2.0, 2.0, 3.0],
        "imd_decile": [1, 1, 2, 5, 10, 3], "point_source": ["nsul"] * 5 + ["oa_centroid"],
        "rofrs_rank": [4, 3, 2, 1, 0, 4], "fz_rank": [2, 2, 1, 0, 0, 2], "fz_sea_rank": [0, 0, 0, 0, 0, 2], "fz_river_rank": [2, 0, 0, 0, 0, 0],
        "fz_river_and_sea_rank": [0, 2, 0, 0, 0, 0], "pcon": ["P1", "P1", "P1", "P2", "P2", "P3"],
    })


# warning A covers x 0-600 (points 0,1,2), warning B covers x 400-1000 (points 2,3,4: point 2 is in both), alert C covers x 0-1000 (points 0 to 4)
GEOMS = [box(0, 0, 600, 200), box(400, 0, 1000, 200), box(0, 0, 1000, 200)]
IDS = ["A", "B", "C"]
KINDS = ["flood_warning", "flood_warning", "flood_alert"]


def test_point_values_split_by_band_and_an_output_area_centre_is_not_an_address():
    v = point_values(make_points())
    assert list(v["addresses"]) == [1, 1, 1, 1, 1, 0]
    assert v.loc[0, "people_rs_high"] == 2 and v.loc[1, "people_rs_medium"] == 4 and v.loc[1, "people_rs_high_medium"] == 4 and v.loc[3, "people_rs_high_medium"] == 0
    assert v.loc[0, "people_fz3"] == 2 and v.loc[2, "people_fz2"] == 6 and v.loc[0, "people_fz3_river"] == 2 and v.loc[1, "people_fz3_both"] == 4 and v.loc[5, "people_fz3_sea"] == 12
    assert v["people_imd_1_2"].tolist() == [2, 4, 6, 0, 0, 0]


def test_gross_unique_and_split_views_of_overlapping_warning_areas():
    s = tile_stats(make_points(), GEOMS, IDS, KINDS)
    a = s["area"]
    A, B, C = a.loc[("flood_warning", "A")], a.loc[("flood_warning", "B")], a.loc[("flood_alert", "C")]
    assert A["people"] == 12 and B["people"] == 24 and C["people"] == 30                      # gross: 2+4+6, 6+8+10, 2+4+6+8+10
    assert A["people_unique"] == 6 and B["people_unique"] == 18                              # point 2 (6 people) is in both warnings
    assert A["people_split"] == 2 + 4 + 3 and B["people_split"] == 3 + 8 + 10
    assert A["people_split"] + B["people_split"] == 2 + 4 + 6 + 8 + 10                       # split adds up to the real total, unique plus half the shared
    assert A["people_unique"] + B["people_unique"] + 6 == 30                                 # unique plus the shared person is the union
    assert C["people_unique"] == 30 and C["people_split"] == 30                              # nothing else of its kind overlaps the alert


def test_a_warning_does_not_make_a_point_shared_with_an_alert():
    s = tile_stats(make_points(), GEOMS, IDS, KINDS)
    assert s["area"].loc[("flood_warning", "A"), "people_unique"] == 6                        # the alert covering the same points does not count against it


def test_overlapping_pairs_are_listed_once_with_what_they_share():
    s = tile_stats(make_points(), GEOMS, IDS, KINDS)
    p = s["pairs"]
    assert list(p.index) == [("flood_warning", "A", "B")] and p.iloc[0]["people"] == 6 and p.iloc[0]["addresses"] == 1


def test_coverage_is_the_distinct_total_and_the_gap_is_what_no_area_covers():
    s = tile_stats(make_points(), GEOMS, IDS, KINDS)
    c = s["coverage"]
    assert c.loc["all", "people"] == 42 and c.loc["flood_warning", "people"] == 30 and c.loc["flood_alert", "people"] == 30
    assert c.loc["all", "people_rs_high_medium"] == 2 + 4 + 12 and c.loc["flood_warning", "people_rs_high_medium"] == 6
    assert c.loc["all", "people_rs_high_medium"] - c.loc["flood_warning", "people_rs_high_medium"] == 12     # the High band person at x = 5000 is in no area


def test_each_area_is_split_by_constituency_and_constituency_totals_show_the_gap():
    s = tile_stats(make_points(), GEOMS, IDS, KINDS)
    ap = s["area_pcon"]
    assert ap.loc[("flood_warning", "B", "P1"), "people"] == 6 and ap.loc[("flood_warning", "B", "P2"), "people"] == 18
    pc = s["pcon"]
    assert pc.loc["P3", "people"] == 12 and pc.loc["P3", "people_in_warning_area"] == 0 and pc.loc["P3", "people_rs_high_medium"] == 12
    assert pc.loc["P1", "people_in_warning_area"] == 12 and pc.loc["P2", "people_in_warning_area"] == 18
    assert pc["people"].sum() == 42


def test_tiles_add_up_to_the_same_answer_as_one_pass():
    pts = make_points()
    whole = tile_stats(pts, GEOMS, IDS, KINDS)
    parts = [tile_stats(pts.iloc[:3], GEOMS, IDS, KINDS), tile_stats(pts.iloc[3:], GEOMS, IDS, KINDS)]
    for key in ("area", "area_pcon", "coverage", "pcon"):
        summed = combine_tiles([p[key] for p in parts], None)
        w = whole[key].sort_index()
        summed = summed.sort_index()
        for c in w.columns:
            # unique and split depend on the whole overlap, which a split of the points does not change: points are independent
            assert np.allclose(summed[c].reindex(w.index).fillna(0).to_numpy(), w[c].to_numpy()), (key, c)


def test_one_area_covering_everything_agrees_with_the_grid_builders_totals():
    pts = make_points().assign(cell_key=[1, 1, 2, 2, 3, 4], imd_score=[10.0, 20.0, 30.0, 40.0, 50.0, 60.0])
    cells = points_to_cells(pts)
    s = tile_stats(pts, [box(-1, -1, 1e6, 1e6)], ["ALL"], ["flood_warning"])
    a = s["area"].loc[("flood_warning", "ALL")]
    for c in ["people", "households", "over65", "people_rs_very_low", "people_rs_low", "people_rs_medium", "people_rs_high", "households_rs_high",
              "people_fz2", "people_fz3", "people_fz3_sea", "people_fz3_river", "people_fz3_both"]:
        assert a[c] == pytest.approx(cells[c].sum()), c
    assert a["addresses"] == cells["n_points"].sum()


def test_finish_adds_the_mean_deprivation_and_shares_and_keeps_areas_with_no_addresses():
    s = tile_stats(make_points(), GEOMS, IDS, KINDS)
    meta = pd.DataFrame({"kind": ["flood_warning", "flood_warning", "flood_alert", "flood_warning"], "area_id": ["A", "B", "C", "EMPTY"]})
    f = finish_areas(s["area"], meta).set_index("area_id")
    assert f.loc["A", "imd_mean_decile"] == pytest.approx((2 * 1 + 4 * 1 + 6 * 2) / 12, abs=0.01)
    assert f.loc["A", "people_shared"] == 6 and f.loc["A", "share_people_shared"] == 0.5
    assert f.loc["A", "share_people_high_medium"] == pytest.approx(6 / 12, abs=1e-4)
    assert f.loc["EMPTY", "people"] == 0 and pd.isna(f.loc["EMPTY", "imd_mean_decile"]) and pd.isna(f.loc["EMPTY", "share_people_shared"])
    assert "imd_w" not in f.columns and len(f) == 4


def test_critical_sites_are_counted_per_area_by_group_and_band():
    sites = pd.DataFrame({"easting": [100.0, 500.0, 950.0, 5000.0], "northing": [100.0] * 4, "site_group": ["health", "Education", "utilities", "emergency"],
                          "rofrs_rank": [4, 1, 3, 4], "fz_rank": [2, 0, 1, 2]})
    t = site_stats(sites, GEOMS, IDS, KINDS)
    assert t.loc[("flood_warning", "A"), "sites"] == 2 and t.loc[("flood_warning", "A"), "sites_education"] == 1 and t.loc[("flood_warning", "A"), "sites_rs_high_medium"] == 1
    assert t.loc[("flood_warning", "B"), "sites"] == 2 and t.loc[("flood_warning", "B"), "sites_utilities"] == 1       # the education site at x = 500 is in both warnings
    assert t.loc[("flood_alert", "C"), "sites"] == 3 and t.loc[("flood_alert", "C"), "sites_fz3"] == 1


def test_geojson_areas_become_valid_polygons_in_british_national_grid_and_lines_are_reported():
    pytest.importorskip("pyproj")
    leeds = '{"type":"Polygon","coordinates":[[[-1.56,53.79],[-1.54,53.79],[-1.54,53.81],[-1.56,53.81],[-1.56,53.79]]]}'
    bowtie = '{"type":"Polygon","coordinates":[[[-1.56,53.79],[-1.54,53.81],[-1.54,53.79],[-1.56,53.81],[-1.56,53.79]]]}'      # self-crossing: invalid
    line = '{"type":"LineString","coordinates":[[-1.56,53.79],[-1.54,53.81]]}'
    geoms, status = to_bng_polygons([leeds, bowtie, line, None, "not json"])
    assert status == ["ok", "ok", "not a polygon", "no geometry", "no geometry"]
    assert geoms[0].is_valid and 425000 < geoms[0].centroid.x < 435000 and 430000 < geoms[0].centroid.y < 436000
    assert geoms[1].is_valid and geoms[1].area > 0
    # a file already in British National Grid is taken as it is
    bng, st = to_bng_polygons(['{"type":"Polygon","coordinates":[[[430000,433000],[431000,433000],[431000,434000],[430000,433000]]]}'], source_epsg=27700)
    assert st == ["ok"] and abs(bng[0].centroid.x - 430666.7) < 1


def test_the_gap_is_what_no_area_covers_nationally_and_by_constituency():
    s = tile_stats(make_points(), GEOMS, IDS, KINDS)
    c = coverage_with_gap(s["coverage"]).set_index("kind")
    assert c.loc["flood_warning", "people_not_in_area"] == 12 and c.loc["flood_warning", "people_high_medium_not_in_area"] == 12
    assert c.loc["all", "people_not_in_area"] == 0
    k = constituency_with_gap(s["pcon"]).set_index("constituency_code")
    assert k.loc["P3", "people_high_medium_not_in_warning_area"] == 12 and k.loc["P1", "people_high_medium_not_in_warning_area"] == 0


def test_a_tile_where_no_point_falls_in_any_area_still_gives_consistent_empty_frames():
    far = make_points().assign(easting=[1e6 + i for i in range(6)])
    s = tile_stats(far, GEOMS, IDS, KINDS)
    assert len(s["area"]) == 0 and len(s["pairs"]) == 0 and len(s["area_pcon"]) == 0
    assert s["coverage"].loc["flood_warning", "people"] == 0 and s["coverage"].loc["all", "people"] == 42
    both = combine_tiles([s["area"], tile_stats(make_points(), GEOMS, IDS, KINDS)["area"]], None)
    assert both.loc[("flood_warning", "A"), "people"] == 12
    assert coverage_with_gap(combine_tiles([s["coverage"], tile_stats(make_points(), GEOMS, IDS, KINDS)["coverage"]], None)).set_index("kind").loc["flood_warning", "people"] == 30


def test_a_geos_error_while_repairing_one_polygon_falls_back_and_never_stops_the_run(monkeypatch):
    pytest.importorskip("pyproj")
    bowtie = '{"type":"Polygon","coordinates":[[[-1.56,53.79],[-1.54,53.81],[-1.54,53.79],[-1.56,53.81],[-1.56,53.79]]]}'
    good = '{"type":"Polygon","coordinates":[[[-1.56,53.79],[-1.54,53.79],[-1.54,53.81],[-1.56,53.81],[-1.56,53.79]]]}'

    def boom(g):
        raise shapely.errors.GEOSException("IllegalArgumentException: Overlay input is mixed-dimension")

    monkeypatch.setattr(shapely, "make_valid", boom)
    geoms, status = to_bng_polygons([bowtie, good])
    assert status == ["ok", "ok"] and geoms[0].is_valid and geoms[0].area > 0           # the bowtie was repaired by buffer(0) instead
    monkeypatch.setattr(shapely.geometry.base.BaseGeometry, "buffer", lambda self, *a, **k: (_ for _ in ()).throw(shapely.errors.GEOSException("also fails")))
    geoms, status = to_bng_polygons([bowtie, good])
    assert status == ["could not be repaired", "ok"] and geoms[0] is None and geoms[1] is not None


def test_a_repair_that_leaves_only_a_line_is_reported_not_returned_as_a_polygon():
    pytest.importorskip("pyproj")
    collapsed = '{"type":"Polygon","coordinates":[[[-1.6,53.7],[-1.6,53.7],[-1.6,53.7],[-1.6,53.7]]]}'      # every point the same: no area
    geoms, status = to_bng_polygons([collapsed])
    assert status[0] != "ok" and geoms[0] is None


def test_site_membership_lists_each_site_in_each_area_with_its_band_worst_first():
    sites = pd.DataFrame({"site_id": ["a", "b", "c", "d"], "name": ["Annexe", "School", "Substation", "Far"], "site_group": ["health", "education", "utilities", "emergency"],
                          "site_type": ["Hospital", "School", "Electricity", "Fire"], "easting": [100.0, 500.0, 950.0, 5000.0], "northing": [100.0] * 4, "rofrs_rank": [3, 4, 0, 4]})
    m = site_membership(sites, GEOMS, IDS, KINDS)
    a = m[m["area_id"] == "A"]
    assert list(a["name"]) == ["School", "Annexe"] and list(a["band"]) == ["High", "Medium"]       # worst band first
    assert len(m[m["name"] == "School"]) == 3                                                         # in both warnings and the alert
    assert "Far" not in set(m["name"]) and m[m["name"] == "Substation"]["band"].iloc[0] == "None"
    assert site_membership(sites.iloc[0:0], GEOMS, IDS, KINDS).empty


def test_each_area_is_split_by_every_responder_geography_present_and_names_and_shares_are_added():
    pts = make_points().assign(pfa=["F1", "F1", "F2", "F2", "F2", "F3"], lad=["D1"] * 6)
    s = tile_stats(pts, GEOMS, IDS, KINDS)
    g = s["area_geo"]
    assert set(g.index.get_level_values("geography")) == {"constituency", "police_force_area", "local_authority_district"}      # ward, county and region columns absent: skipped
    for geo in ("constituency", "police_force_area", "local_authority_district"):
        assert g.xs((("flood_warning", "B", geo)), level=("kind", "area_id", "geography"))["people"].sum() == s["area"].loc[("flood_warning", "B"), "people"]
    exposure = s["area"].reset_index()[["kind", "area_id", "people"]]
    names = pd.DataFrame({"geography": ["police_force_area", "police_force_area"], "code": ["F1", "F2"], "name": ["Force One", "Force Two"]})
    out = finish_area_geographies(g, exposure, names)
    f2 = out[(out["kind"] == "flood_warning") & (out["area_id"] == "B") & (out["code"] == "F2")].iloc[0]
    assert f2["name"] == "Force Two" and 0 < f2["share_of_area_people"] <= 1
    assert out[out["geography"] == "local_authority_district"]["name"].isna().all()


def test_geography_split_of_a_tile_with_no_codes_or_no_hits_is_an_empty_consistent_frame():
    far = make_points().assign(easting=[1e6 + i for i in range(6)])
    assert len(tile_stats(far, GEOMS, IDS, KINDS)["area_geo"]) == 0
    assert tile_stats(make_points().drop(columns=["pcon"]), GEOMS, IDS, KINDS)["area_geo"].empty


def test_tile_checkpoint_round_trips_and_refuses_results_made_from_something_else(tmp_path):
    areas = pd.DataFrame({"kind": ["flood_warning", "flood_alert"], "area_id": ["A", "C"]})
    tiles = pd.DataFrame({"tile": ["SE00", "SE05"], "count": [10, 20]})
    sig = tile_signature(areas, tiles)
    results = [tile_stats(make_points(), GEOMS, IDS, KINDS)]
    path = str(tmp_path / "sub" / "tiles.pkl")
    assert load_tile_checkpoint(path, sig)[2] == "no saved results at that path"
    save_tile_checkpoint(path, results, [{"tile": "SE00", "status": "done"}], sig)
    got, log, why = load_tile_checkpoint(path, sig)
    assert why == "" and log == [{"tile": "SE00", "status": "done"}]
    assert np.allclose(combine_tiles([r["area"] for r in got], None)["people"], combine_tiles([r["area"] for r in results], None)["people"])
    # the same areas in another order are the same signature; a new area, or a changed point count, is not
    assert tile_signature(areas.iloc[::-1], tiles) == sig
    assert load_tile_checkpoint(path, tile_signature(areas.assign(area_id=["A", "D"]), tiles))[0] is None
    assert "address points have changed" in load_tile_checkpoint(path, tile_signature(areas, tiles.assign(count=[10, 21])))[2]
    open(path, "wb").write(b"not a pickle")
    assert load_tile_checkpoint(path, sig)[0] is None


def test_geographies_reached_through_a_lookup_are_split_like_the_others_and_unmapped_points_drop_out():
    pts = make_points().assign(oa=["O1", "O1", "O2", "O2", "O3", "O9"], lad=["D1", "D1", "D1", "D2", "D2", "D3"])
    maps = {"fire_and_rescue_authority": ("oa", {"O1": "F1", "O2": "F1", "O3": "F2", "O9": "F2"}), "combined_authority": ("lad", {"D1": "C1"})}
    s = tile_stats(pts, GEOMS, IDS, KINDS, extra_maps=maps)
    g = s["area_geo"]
    fire = g.xs(("flood_warning", "B", "fire_and_rescue_authority"), level=("kind", "area_id", "geography"))
    assert fire["people"].sum() == s["area"].loc[("flood_warning", "B"), "people"]               # every point has a fire authority here
    ca = g.xs(("flood_warning", "B", "combined_authority"), level=("kind", "area_id", "geography"))
    assert "" in ca.index                                                                          # the unmapped points are summed under an empty code, dropped when finished
    ca = ca.drop("")
    assert ca.loc["C1", "people"] > 0 and ca["people"].sum() < s["area"].loc[("flood_warning", "B"), "people"]      # D2 and D3 are in no combined authority
    out = finish_area_geographies(g, s["area"].reset_index()[["kind", "area_id", "people"]])
    assert (out["code"].astype(str).str.len() > 0).all()                                            # the empty code (no authority) is dropped
    assert tile_stats(pts, GEOMS, IDS, KINDS, extra_maps={"x": ("missing_column", {})})["area_geo"].index.get_level_values("geography").isin(["x"]).sum() == 0


def test_area_risk_score_is_the_people_weighted_mean_of_cell_scores_inside_each_area_and_works_in_chunks():
    # cells are 100 m squares with the south-west corner given; centres at +50. GEOMS: A is x 0-600, B is x 400-1000 (y 0-200), C is x 0-1000.
    cells = pd.DataFrame({"easting": [0.0, 100.0, 450.0, 900.0, 5000.0], "northing": [0.0] * 5, "people": [10.0, 30.0, 20.0, 40.0, 99.0], "risk_score": [80.0, 40.0, 0.0, 20.0, 90.0]})
    t = area_cell_scores(cells, GEOMS, IDS, KINDS)
    a = t.loc[("flood_warning", "A")]
    assert a["grid_cells"] == 3 and a["risk_score"] == round((80 * 10 + 40 * 30 + 0 * 20) / 60, 2) and a["risk_score_max"] == 80
    assert t.loc[("flood_alert", "C"), "grid_cells"] == 4                         # the cell at x = 5000 is in no area
    assert t.loc[("flood_warning", "B"), "risk_score"] == round((0 * 20 + 20 * 40) / 60, 2)
    chunked = area_cell_scores(cells, GEOMS, IDS, KINDS, chunk=2)
    assert chunked.sort_index().equals(t.sort_index())
    assert area_cell_scores(cells.iloc[0:0], GEOMS, IDS, KINDS).empty
    nothing = area_cell_scores(cells.assign(easting=1e6), GEOMS, IDS, KINDS)
    assert nothing.empty


def test_checkpoint_bytes_round_trip_for_a_table_and_refuse_a_changed_signature_or_junk():
    areas = pd.DataFrame({"kind": ["flood_warning"], "area_id": ["A"]})
    sig = tile_signature(areas, pd.DataFrame({"tile": ["SE00"], "count": [5]}))
    one = [tile_stats(make_points(), GEOMS, IDS, KINDS)]
    blob = checkpoint_to_bytes([{k: combine_tiles([r[k] for r in one], None) for k in one[0]}], [{"tile": "SE00", "status": "done"}], sig)
    assert isinstance(blob, bytes) and len(blob) > 100
    got, log, why = checkpoint_from_bytes(bytearray(blob), sig)                      # a Spark binary column comes back as a bytearray
    assert why == "" and log == [{"tile": "SE00", "status": "done"}] and set(got[0]) == set(one[0])
    assert np.allclose(combine_tiles([g["area"] for g in got], None)["people"], combine_tiles([r["area"] for r in one], None)["people"])
    assert "address points have changed" in checkpoint_from_bytes(blob, {**sig, "extra": ["x"]})[2]
    assert checkpoint_from_bytes(b"junk", sig)[0] is None and checkpoint_from_bytes(b"", sig)[0] is None


def test_surface_water_and_vulnerability_columns_are_separate_from_rivers_and_sea():
    pts = make_points().assign(rofsw_rank=[4, 0, 3, 1, 0, 0], no_car_hh=[1.0, 0.0, 2.0, 0.0, 1.0, 0.0],
                               bad_health=[0.0, 1.0, 1.0, 0.0, 0.0, 1.0], limited_lot=[0.0, 0.0, 1.0, 1.0, 0.0, 0.0])
    v = point_values(pts)
    assert v.loc[0, "people_sw_high"] == 2 and v.loc[2, "people_sw_medium"] == 6 and v.loc[2, "people_sw_high_medium"] == 6 and v.loc[3, "people_sw_high_medium"] == 0
    assert v.loc[0, "people_rs_high"] == 2                                  # the rivers and sea band does not move with the surface water band
    assert v["no_car_households"].sum() == 4 and v["people_bad_health"].sum() == 3
    assert v.loc[0, "no_car_households_rs_high_medium"] == 1 and v.loc[4, "no_car_households_rs_high_medium"] == 0      # point 4 has rank 0 rivers and sea
    assert v.loc[2, "people_limited_lot_rs_high_medium"] == 0               # rank 2 is Low, not High or Medium
    s = tile_stats(pts, [box(-1, -1, 1e6, 1e6)], ["ALL"], ["flood_warning"])["area"].loc[("flood_warning", "ALL")]
    assert s["people_sw_high_medium"] == 8 and s["no_car_households"] == 4


def test_points_without_the_new_columns_count_zero_and_the_checkpoint_signature_notices_the_measures():
    v = point_values(make_points())
    assert (v["people_sw_high_medium"] == 0).all() and (v["no_car_households"] == 0).all()
    areas = pd.DataFrame({"kind": ["flood_warning"], "area_id": ["A"]})
    sig = tile_signature(areas, pd.DataFrame({"tile": ["SE00"], "count": [5]}))
    assert "measures_hash" in sig


def test_the_gap_is_read_for_every_band_and_for_neither_kind_of_area():
    s = tile_stats(make_points(), GEOMS, IDS, KINDS)
    # bands by point: 0 High (2 people), 1 Medium (4), 2 Low (6), 3 Very Low (8), 4 none (10), 5 High (12, in no area)
    c = coverage_with_gap(s["coverage"]).set_index("kind")
    assert c.loc["any", "people"] == 30 and c.loc["all", "people"] == 42
    assert c.loc["flood_warning", "people_rs_high_not_in_area"] == 12 and c.loc["flood_warning", "people_rs_medium_not_in_area"] == 0
    assert c.loc["flood_warning", "people_rs_low_not_in_area"] == 0 and c.loc["flood_warning", "people_rs_very_low_not_in_area"] == 0
    assert c.loc["any", "people_rs_high_not_in_area"] == 12 and c.loc["any", "people_rs_high"] == 2
    k = constituency_with_gap(s["pcon"]).set_index("constituency_code")
    assert k.loc["P3", "people_rs_high_not_in_any_area"] == 12 and k.loc["P3", "people_high_medium_not_in_any_area"] == 12
    assert k.loc["P1", "people_rs_high_not_in_any_area"] == 0 and k.loc["P2", "people_rs_very_low_not_in_any_area"] == 0
    assert k.loc["P2", "people_rs_very_low_in_warning_area"] == 8


def test_saved_tile_results_made_before_the_band_columns_are_not_reused():
    from utils.area_exposure import tile_signature
    areas = pd.DataFrame({"kind": ["flood_warning"], "area_id": ["A"]})
    sig = tile_signature(areas, pd.DataFrame({"tile": ["t1"], "count": [3]}))
    assert sig["measures_hash"] != __import__("hashlib").sha1("|".join(VALUE_COLS).encode()).hexdigest()


def test_neighbourhoods_are_counted_per_area_with_their_deprivation_and_kept_out_of_the_responders():
    pts = make_points().assign(lsoa=["L1", "L1", "L2", "L2", "L3", "L3"])
    s = tile_stats(pts, GEOMS, IDS, KINDS)
    exposure = s["area"].reset_index()[["kind", "area_id", "people"]]
    imd = pd.DataFrame({"lsoa": ["L1", "L2"], "lsoa_name": ["Town 001A", "Town 001B"], "imd_score": [12.0, 61.2], "imd_rank": [21000, 1420], "imd_decile": [7, 1]})
    out = area_neighbourhoods(s["area_geo"], exposure, imd)
    b = out[(out["kind"] == "flood_warning") & (out["area_id"] == "B")]
    assert b["lsoa"].tolist() == ["L2", "L3"]                                              # most deprived first, the unscored one last
    assert b["people"].tolist() == [14.0, 10.0] and b["people"].sum() == exposure.set_index(["kind", "area_id"]).loc[("flood_warning", "B"), "people"]
    assert b["imd_score"].iloc[0] == 61.2 and np.isnan(b["imd_score"].iloc[1]) and b["lsoa_name"].iloc[0] == "Town 001B"
    assert b["share_of_area_people"].tolist() == [0.5833, 0.4167]
    assert area_neighbourhoods(s["area_geo"], exposure, imd.drop(columns="lsoa_name"))["lsoa_name"].isna().all()        # a table from before the name was kept
    assert "neighbourhood" not in set(finish_area_geographies(s["area_geo"], exposure)["geography"])
    assert area_neighbourhoods(tile_stats(make_points(), GEOMS, IDS, KINDS)["area_geo"], exposure, imd).empty            # points with no lsoa column
