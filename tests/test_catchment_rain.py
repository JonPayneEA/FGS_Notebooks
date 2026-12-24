# Tests for the rain that fell on a catchment, from radar and gauges. Run locally with:  pytest tests
import os
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("shapely")

import utils.catchment_rain as cr  # noqa: E402
from utils.catchments import Weights  # noqa: E402

H = datetime(2026, 10, 24, 1)
Q = timedelta(minutes=15)


def quarters(gauge, hour, values):
    return pd.DataFrame({"gauge": gauge, "date_time": [hour - 3 * Q, hour - 2 * Q, hour - Q, hour][:len(values)], "value": values})


def test_an_hour_needs_all_four_readings_and_is_named_by_its_end():
    g = cr.hourly_gauges(pd.concat([quarters("A", H, [1, 2, 0, 1]), quarters("B", H, [1, 2, 3])]))
    assert g.loc[H, "A"] == 4 and np.isnan(g["B"].get(H, np.nan)) and len(g) == 1


def test_a_faulty_reading_spoils_its_hour_and_repeats_count_once():
    q = quarters("A", H, [1, 1, 1, 80])
    assert "A" not in cr.hourly_gauges(q) or np.isnan(cr.hourly_gauges(q).loc[H, "A"])
    assert cr.hourly_gauges(pd.concat([quarters("A", H, [1, 1, 1, 1])] * 2)).loc[H, "A"] == 4
    assert cr.hourly_gauges(q.iloc[:0]).empty


def test_hourly_radar():
    p = {H - i * Q: np.array([8.0, 400.0, np.nan]) for i in range(4)}
    mm, n = cr.hourly_radar(p, H)
    assert n == 4 and mm[:2] == pytest.approx([8, 100]) and np.isnan(mm[2])        # mm/h for an hour is mm; hail is capped
    del p[H]
    assert cr.hourly_radar(p, H)[1] == 3 and cr.hourly_radar(p, H)[0][0] == pytest.approx(8)
    del p[H - Q]
    assert cr.hourly_radar(p, H) == (None, 2)


def test_correction_doubles_radar_that_reads_half():
    xy = [(x, 0) for x in range(6)]
    f, n = cr.correction([19] * 6, [9] * 6, xy, [(2, 1), (300, 300)])
    assert n == 6 and f == pytest.approx([2, 2])                                    # and far from any gauge it takes the middle correction
    assert cr.correction([19] * 4, [9] * 4, xy[:4], [(2, 1)]) == (pytest.approx([1]), 0)
    assert cr.correction([0] * 6, [0] * 6, xy, [(2, 1)])[1] == 0


def test_correction_leaves_out_an_odd_gauge():
    f, n = cr.correction([19] * 6 + [0], [9] * 6 + [60], [(x, 0) for x in range(7)], [(2, 1)])
    assert n == 6 and f == pytest.approx([2])


def test_nearest_gauges():
    mm, km = cr.nearest_gauges([4, 4, np.nan], [(0, 0), (9, 0), (1, 0)], [(1, 0)])
    assert mm == pytest.approx([4]) and km == pytest.approx([1])                    # the gauge on the spot has no reading, so the next one counts
    near_a = cr.nearest_gauges([10, 0], [(0, 0), (20, 0)], [(1, 0)])[0]
    assert 9 < near_a[0] < 10
    assert np.isnan(cr.nearest_gauges([np.nan], [(0, 0)], [(1, 0)])[0]).all()


def test_blocks_cover_every_hour_once():
    b = cr.blocks(datetime(2026, 10, 24, 5, 30), datetime(2026, 10, 24, 12, 10))
    assert b == [(datetime(2026, 10, 24, 1), datetime(2026, 10, 24, 6)), (datetime(2026, 10, 24, 7), datetime(2026, 10, 24, 12)), (datetime(2026, 10, 24, 13), datetime(2026, 10, 24, 18))]
    assert cr.blocks(datetime(2026, 10, 24), datetime(2026, 10, 24, 6)) == [b[0]]


# One catchment of two cells, with six gauges round it on their own cells. Radar reads 4 mm/h everywhere and the gauges 8 mm an hour.
W = Weights(pd.DataFrame({"station_reference": ["C", "C"], "cell": [0, 1], "weight": [0.5, 0.5]}))
XY = {f"G{i}": (i, 5) for i in range(6)}
AROUND = {f"G{i}": [2 + i] * 9 for i in range(6)}
HOURS = [H + timedelta(hours=i) for i in range(6)]
PICTURES = {H - timedelta(minutes=45) + i * Q: np.full(8, 4.0) for i in range(24)}


def gauges(hours, mm=8.0):
    return pd.DataFrame({g: [mm] * len(hours) for g in XY}, index=pd.DatetimeIndex(hours))


def run(hours=HOURS, pictures=PICTURES, g=None):
    return cr.rain_for_block(hours, pictures, gauges(HOURS) if g is None else g, XY, W, [(1, 1), (2, 1)], AROUND)


def test_the_gauges_give_the_main_figure_with_the_radar_beside_it():
    rows = run()
    assert [r["hour_end"] for r in rows] == HOURS
    r = rows[0]
    assert r["method"] == "gauges" and r["rain_mm"] == 8 and r["gauge_mm"] == 8 and r["radar_mm"] == 4 and r["gauges_reporting"] == 6 and 3 < r["nearest_gauge_km"] < 5


def test_an_hour_the_gauges_have_not_reported_uses_radar_scaled_by_the_hours_they_have():
    r = run(g=gauges(HOURS[:4]))
    assert [q["method"] for q in r] == ["gauges"] * 4 + ["radar scaled to gauges"] * 2
    assert r[5]["rain_mm"] == pytest.approx(4 * 33 / 17, abs=0.01) and r[5]["gauge_mm"] is None        # 32 mm at the gauges in those hours, 16 on the radar


def test_a_catchment_far_from_every_gauge_uses_the_radar():
    far = {g: (x + 40, y) for g, (x, y) in XY.items()}
    r = cr.rain_for_block(HOURS, PICTURES, gauges(HOURS), far, W, [(1, 1), (2, 1)], AROUND)
    assert r[0]["method"] == "radar scaled to gauges" and r[0]["nearest_gauge_km"] > 12 and r[0]["gauge_mm"] == 8
    r = cr.rain_for_block(HOURS, {}, gauges(HOURS), far, W, [(1, 1), (2, 1)], AROUND)
    assert r[0]["method"] == "gauges"                                                  # with no radar a far gauge is better than nothing, and the distance says so


def test_radar_alone_and_gauges_alone():
    r = run(g=pd.DataFrame())
    assert {q["method"] for q in r} == {"radar"} and r[0]["rain_mm"] == 4 and r[0]["nearest_gauge_km"] is None
    r = run(pictures={})
    assert {q["method"] for q in r} == {"gauges"} and r[0]["rain_mm"] == 8 and r[0]["radar_mm"] is None
    assert run(pictures={}, g=pd.DataFrame()) == []
