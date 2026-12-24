# Tests for the radar intense rain cells and clusters. Run with:  pytest tests
import base64
import io
import json
import os
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")
shapely = pytest.importorskip("shapely")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils import radar  # noqa: E402

T0 = datetime(2026, 6, 2, 12)
ALL = np.ones((radar.NR, radar.NC), bool)


def at(x, y):
    """The row and column of the 1 km cell whose centre is x, y (km)."""
    return int(radar.Y1 - y), int(x - radar.X0)


def picture(*blobs, base=0.0):
    """A picture with square blobs of rain: (x km, y km, half width, mm/h)."""
    d = np.full((radar.NR, radar.NC), base, "float32")
    for x, y, h, v in blobs:
        r, c = at(x, y)
        d[r - h:r + h + 1, c - h:c + h + 1] = v
    return d


def run(pictures, england=ALL):
    """Every picture in turn; None is a picture that never came."""
    hist, prev, out, last = {}, [], [], None
    for i, d in enumerate(pictures):
        t = T0 + i * radar.STEP
        if d is None:
            out.append(None)
            continue
        hist[t] = d
        prev = radar.analyse_picture(t, hist, prev if last and t - last <= radar.MAX_GAP else [], england, england)
        last = t
        out.append(prev)
    return out


def test_only_quarter_hour_rain_rate_files_are_listed():
    key = "radar/2026/06/02/2026060208{}_ODIM_ng_radar_rainrate_composite_1km_UK.h5"
    xml = "".join(f"<Key>{k}</Key>" for k in (key.format("15"), key.format("05"), "radar/2026/06/02/readme.txt"))
    assert radar.parse_listing(xml) == {datetime(2026, 6, 2, 8, 15): key.format("15")}


def test_a_cell_must_be_heavy_large_enough_and_stand_out_from_the_rain_around_it():
    assert [c[2:] for c in radar.find_cells(picture((400, 300, 2, 30)), ALL)] == [[30.0, 25]]
    assert radar.find_cells(picture((400, 300, 2, 9)), ALL) == []                       # too light
    assert radar.find_cells(picture((400, 300, 0, 80)), ALL) == []                      # 1 km2 only
    assert radar.find_cells(picture(base=12), ALL) == []                                # heavy everywhere is not a cell
    assert radar.find_cells(picture((400, 300, 2, 30)), ~ALL) == []                     # nowhere near England


def test_a_cells_position_is_its_centre():
    (x, y, _, _), = radar.find_cells(picture((400.5, 300.5, 2, 30)), ALL)
    assert (x, y) == (400.5, 300.5)


def test_missing_radar_data_is_not_rain_and_does_not_break_the_search():
    d = picture((400, 300, 2, 30))
    d[:100] = np.nan
    assert len(radar.find_cells(d, ALL)) == 1


def test_cells_join_along_a_chain_within_fifteen_km():
    cells = [[x, 300.0, 20.0, 9] for x in (400.0, 412.0, 424.0, 460.0)]
    assert sorted(len(g) for g in radar.group_cells(cells)) == [1, 3]
    assert radar.group_cells([]) == [] and radar.group_cells(cells[:1]) == [cells[:1]]


def test_rain_that_stays_put_is_followed_and_totalled():
    out = run([picture((400, 300, 3, 40))] * 6)
    k, = out[-1]
    assert k["cluster_id"] == out[0][0]["cluster_id"] == "202606021200-01" and k["first_seen"] == T0
    assert k["spot_mm_3h"] == 60.0                                                       # six quarter hours at 40 mm/h
    assert (k["spot_hits_3h"], k["spot_spells_3h"], k["speed_kmh"], k["pattern"]) == (6, 1, 0, "staying")
    assert k["area_ratio_30min"] == 1.0


def test_rain_that_moves_keeps_its_id_and_gives_its_speed_and_heading():
    out = run([picture((400 + 10 * i, 300, 3, 40)) for i in range(5)])
    k, = out[-1]
    assert k["cluster_id"] == out[0][0]["cluster_id"] and (k["speed_kmh"], k["heading"], k["pattern"]) == (40, "east", "moving")


def test_a_fast_cluster_is_matched_by_the_movement_of_the_rain():
    hist = {T0 + i * radar.STEP: picture((400 + 20 * i, 300, 4, 40)) for i in range(5)}
    east, north = radar.steering(T0 + 4 * radar.STEP, hist)
    assert abs(east - 20) <= 2 and abs(north) <= 2


def test_cells_that_cross_the_same_ground_again_are_repeating():
    wet, dry = picture((400, 300, 3, 40)), picture()
    k, = run([wet, wet, dry, dry, wet])[-1]
    assert (k["spot_hits_3h"], k["spot_spells_3h"], k["pattern"]) == (3, 2, "repeating")


def test_a_split_keeps_the_history_but_gets_its_own_id():
    whole = picture((400, 300, 3, 40), (412, 300, 3, 40))
    apart = picture((398, 300, 3, 40), (416, 300, 3, 40))
    out = run([whole, whole, apart])
    a, b = sorted(out[-1], key=lambda k: k["parent_id"] or "")
    assert a["cluster_id"] == out[0][0]["cluster_id"] and a["parent_id"] is None
    assert b["parent_id"] == a["cluster_id"] and b["cluster_id"] != a["cluster_id"] and b["first_seen"] == T0


def test_one_lost_picture_is_bridged_and_a_longer_gap_is_not():
    d = picture((400, 300, 3, 40))
    assert run([d, None, d])[-1][0]["first_seen"] == T0
    k = run([d, None, None, d])[-1][0]
    assert k["first_seen"] == T0 + 3 * radar.STEP and k["pictures_3h"] == 2


def test_hail_is_capped_in_the_total_but_the_peak_is_kept():
    k, = run([picture((400, 300, 3, 300))])[-1]
    assert k["spot_mm_3h"] == 25.0 and k["peak_mm_h"] == 300.0


def test_only_the_last_three_hours_count():
    k, = run([picture((400, 300, 3, 40))] * 16)[-1]
    assert k["pictures_3h"] == 12 and k["spot_mm_3h"] == 120.0 and len(k["spot_rates"]) == 16


def test_rain_wholly_outside_england_is_left_out_and_the_spot_is_always_inside():
    england = ALL.copy()
    england[:, :at(400, 300)[1]] = False                                                 # England is east of 400 km
    d = {T0: picture((380, 300, 3, 90), (400, 200, 4, 40))}
    k, = radar.analyse_picture(T0, d, [], england, ALL)
    assert k["spot_x"] > 400 and k["spot_y"] < 210


def test_a_stored_cluster_carries_on_as_if_the_run_had_never_stopped():
    pics = [picture((400 + 6 * i, 300, 3, 40), (300, 200 - 3 * i, 2, 20 + i)) for i in range(6)]
    straight = run(pics)[-1]
    hist = {T0 + i * radar.STEP: d for i, d in enumerate(pics)}
    prev = []
    for i in range(6):
        t = T0 + i * radar.STEP
        known = {q: radar.unpack(radar.pack(d)) if q < t else d for q, d in hist.items() if q <= t}
        got = radar.analyse_picture(t, known, prev, ALL, ALL)
        prev = [radar.from_row(json.loads(json.dumps(radar.to_row(k), default=str)) | {"first_seen": k["first_seen"]}) for k in got]
    assert [radar.to_row(k) for k in got] == [radar.to_row(k) for k in straight]


def test_every_row_has_every_column_the_table_needs():
    k, = run([picture((400, 300, 3, 40))])[-1]
    added = {"near_town", "near_town_km", "n_warning_areas", "n_alert_areas", "ingested_at"}   # job 45 adds these
    assert set(radar.to_row(k)) | added == {n for n, _ in radar.CLUSTER_COLUMNS}
    for n, kind in radar.CLUSTER_COLUMNS:
        if n not in added and radar.to_row(k)[n] is not None:
            assert type(radar.to_row(k)[n]) is {"text": str, "time": datetime, "int": int, "num": float}[kind], n   # Spark refuses numpy types and an int for a double


def test_target_areas_are_matched_by_every_cell_they_touch():
    river = shapely.LineString([(380000, 300500), (420000, 300500)]).buffer(50)           # long and thin: its middle is far from the rain
    rr, cc = radar.cells_touched(river)
    assert len(rr) == 42 and set(rr) == {at(400.5, 300.5)[0]}
    lookup = pd.DataFrame({"kind": "flood_warning", "code": "A", "name": "River", "cell": rr * radar.NC + cc})
    far = pd.DataFrame({"kind": "flood_alert", "code": "B", "name": "Elsewhere", "cell": [0]})
    k, = run([picture((384, 300, 3, 40))])[-1]
    assert radar.areas_under(k, pd.concat([lookup, far], ignore_index=True)) == [("flood_warning", "A", "River", 10.0)]
    assert radar.areas_under(k, far) == []


def test_a_polygon_outside_the_crop_touches_nothing():
    assert len(radar.cells_touched(shapely.box(-400000, 0, -390000, 10000))[0]) == 0
    assert len(radar.cells_touched(None)[0]) == 0


def test_the_picture_codes_round_trip_and_mark_missing_data():
    Image = pytest.importorskip("PIL.Image")
    d = np.zeros((radar.NR, radar.NC), "float32")
    d[0, :4] = [np.nan, 0.05, 0.1, 32]
    code = np.array(Image.open(io.BytesIO(base64.b64decode(radar.encode_png(d)))))
    assert list(code[0, :5]) == [255, 0, 1, 34, 0]
    assert 0.1 * 2 ** ((34 - 1) / 4) == pytest.approx(32, rel=0.1)


def odim(nodata=-1.0, shape=radar.FULL_SHAPE, lon=-17.9739):
    h5py = pytest.importorskip("h5py")
    b = io.BytesIO()
    with h5py.File(b, "w") as f:
        raw = np.zeros(shape, "float32")
        if shape == radar.FULL_SHAPE:
            raw[radar.FULL_Y1 - 300 - 1, 400 - radar.FULL_X0] = 7                          # the cell from 400 to 401 km east, 300 to 301 km north
            raw[radar.FULL_Y1 - 301 - 1, 400 - radar.FULL_X0] = nodata
        f["dataset1/data1/data"] = raw
        f.create_group("dataset1/data1/what").attrs.update(gain=1.0, offset=0.0, nodata=nodata)
        f.create_group("where").attrs.update(xscale=1000.0, yscale=1000.0, UL_lon=lon, UL_lat=62.9207)
    return b.getvalue()


def test_a_radar_file_is_read_onto_the_crop():
    d = radar.read_rates(odim())
    r, c = np.argwhere(d == 7)[0]
    assert (radar.X0 + c, radar.Y1 - r - 1) == (400, 300) and np.isnan(d[r - 1, c]) and np.isnan(d).sum() == 1


@pytest.mark.parametrize("change", [dict(shape=(100, 100)), dict(lon=-10.0)])
def test_a_changed_radar_grid_stops_the_run(change):
    with pytest.raises(ValueError):
        radar.read_rates(odim(**change))


def test_nearest_town():
    assert radar.nearest_town(400, 300, [("Near", 403, 304), ("Far", 500, 300)]) == ("Near", 5.0)
    assert radar.nearest_town(400, 300, []) == (None, None)
