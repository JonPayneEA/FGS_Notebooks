# Tests for the small rain maps of jobs 47 and 48. Run locally with:  pytest tests
import os
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import utils.catchment_rain as cr  # noqa: E402
import utils.rain_maps as rm  # noqa: E402

H = datetime(2026, 10, 24, 1)


def test_the_grid_covers_the_square_the_app_draws():
    for x, y in (([300.5, 391.5], [480.5, 540.5]), ([310.2, 320.9], [401.7, 499.1])):
        west, south, across, up = rm.box(x, y)
        half = max(np.ptp(x), np.ptp(y)) * 0.54
        assert across == up and west % rm.CELL_KM == 0 and south % rm.CELL_KM == 0
        for low, n, v in ((west, across, x), (south, up, y)):
            assert low <= np.mean(v) - half and low + n * rm.CELL_KM >= np.mean(v) + half


def test_centres_run_from_the_north_west():
    c = rm.centres((300, 480, 3, 2))
    assert c.tolist() == [[301, 483], [303, 483], [305, 483], [301, 481], [303, 481], [305, 481]]


def test_pack_keeps_hundredths_and_what_is_not_known():
    v = np.array([0, 0.014, 12.34, np.nan, 5000])
    assert rm.pack(v) == rm.pack(v.reshape(1, 5))
    np.testing.assert_allclose(rm.unpack(rm.pack(v)), [0, 0.01, 12.34, np.nan, 655.34])


def test_blend_goes_from_the_gauges_to_the_radar_without_a_step():
    km = np.array([0, 8, 12, 16, 40, 40])
    np.testing.assert_allclose(rm.blend(np.full(6, 10.0), km, np.array([2, 2, 2, 2, 2, np.nan])), [10, 10, 6, 2, 2, np.nan])
    np.testing.assert_allclose(rm.blend(np.full(3, 10.0), [1, 20, 30]), [10, 10, np.nan])
    np.testing.assert_allclose(rm.blend(np.full(2, 10.0), [12, 20], np.full(2, np.nan)), [10, 10])          # no radar there: the gauges, if not too far
    np.testing.assert_allclose(rm.blend(np.full(2, np.nan), np.full(2, np.nan), np.array([3, 4])), [3, 4])      # no gauge has reported


def test_forecast_cells_round_a_point():
    ukv = pytest.importorskip("utils.ukv")
    pytest.importorskip("pyproj")
    x, y = np.array([350000.0, 365250.0]), np.array([520000.0, 541750.0])
    cells, share = ukv.cells_round(x, y)
    np.testing.assert_allclose(share.sum(1), 1)
    assert (share >= 0).all() and (cells[np.arange(2), share.argmax(1)] == ukv.cell_of(x, y)).all()
    from pyproj import Transformer          # a field that rises evenly comes back exactly
    u, v = Transformer.from_crs(27700, ukv.PROJ, always_xy=True).transform(x, y)
    row, col = np.divmod(cells, ukv.NX)
    np.testing.assert_allclose((share * (col * 3 + row)).sum(1), (u - ukv.X_FIRST) / ukv.CELL * 3 + (v - ukv.Y_FIRST) / ukv.CELL)
    with pytest.raises(ValueError):
        ukv.cells_round(np.array([9e6]), np.array([0.0]))


def test_the_hourly_maps_of_a_block():
    hours = [H, H + timedelta(hours=1), H + timedelta(hours=2)]
    gauges = pd.DataFrame({"A": [4.0, np.nan, np.nan]}, index=hours)
    picture = np.array([1.0, 3.0, 1.0, 3.0, 8.0, 8.0, 8.0, np.nan])
    pictures = {h - timedelta(minutes=m): picture for h in hours[:2] for m in (0, 15, 30, 45)}
    at = np.array([[0, 1, 2, 3], [4, 5, 6, 7]])
    out = cr.maps_for_block(hours, pictures, gauges, {"A": (300, 500)}, np.array([[300, 500], [390, 500]]), at, {})
    assert [(h, n, used) for h, _, n, used in out] == [(hours[0], 1, 4), (hours[1], 0, 4)]                  # nothing at all for the third hour: no row
    np.testing.assert_allclose(out[0][1], [4, np.nan])                                                    # the far cell has a radar gap in it
    np.testing.assert_allclose(out[1][1], [2, np.nan])
