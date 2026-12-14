# Tests for the HadUK-Grid point extraction. Run with:  pytest tests
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.haduk_extract import extract_file, find_files, gauge_positions, nearest_index  # noqa: E402


def test_files_are_found_below_the_folder_sorted_and_cut_at_the_start_year(tmp_path):
    for sub, name in (("a/v1", "rainfall_hadukgrid_uk_1km_day_19601201-19601231.nc"), ("a/v1", "rainfall_hadukgrid_uk_1km_day_20230101-20230131.nc"),
                      ("b", "rainfall_hadukgrid_uk_1km_day_19610101-19610131.nc"), ("b", "tasmax_hadukgrid_uk_1km_day_20230101-20230131.nc"), ("b", "notes.txt")):
        d = tmp_path / sub
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_text("x")
    f = find_files(tmp_path)
    assert [s.year for s, _ in f] == [1960, 1961, 2023]                              # only rainfall files, in date order
    assert [s.year for s, _ in find_files(tmp_path, start_year=1961)] == [1961, 2023]


def test_the_nearest_cell_is_chosen_along_each_axis():
    axis = [500.0, 1500.0, 2500.0]
    assert list(nearest_index(axis, [400, 1400, 1600, 2600])) == [0, 1, 1, 2]


def test_positions_use_the_grid_reference_given_else_convert_latitude_and_longitude():
    pytest.importorskip("pyproj")
    rows = [{"id": "A", "easting": 440000, "northing": 115000}, {"id": "B", "easting": None, "northing": None, "lat": 51.5, "long": -0.12},
            {"id": "C", "easting": "SS2137703814", "northing": None, "lat": 50.9, "long": -4.2}, {"id": "D"}, {"id": "A", "easting": 1, "northing": 1}]
    p = gauge_positions(rows)
    assert p["A"] == (440000.0, 115000.0)                                            # the first row for an id wins
    assert 528000 < p["B"][0] < 535000 and 178000 < p["B"][1] < 183000               # London
    assert "C" in p and "D" not in p                                                 # a grid reference in the easting is not a number: use the latitude and longitude


def test_a_file_is_read_at_each_gauge_cell_with_days_labelled_by_the_09_00_start(tmp_path):
    xr = pytest.importorskip("xarray")
    pytest.importorskip("netCDF4")
    x, y = np.array([500.0, 1500.0, 2500.0]), np.array([500.0, 1500.0])
    days = pd.date_range("2023-01-01 09:00", periods=3)                              # the time the day starts at
    data = np.arange(3 * 2 * 3, dtype="float32").reshape(3, 2, 3)                    # time, y, x
    ds = xr.Dataset({"rainfall": (("time", "projection_y_coordinate", "projection_x_coordinate"), data)},
                    coords={"time": days + pd.Timedelta(hours=12), "projection_x_coordinate": x, "projection_y_coordinate": y})
    ds["time_bnds"] = (("time", "bnds"), np.stack([days.to_numpy(), (days + pd.Timedelta(days=1)).to_numpy()], axis=1))
    path = tmp_path / "rainfall_hadukgrid_uk_1km_day_20230101-20230103.nc"
    ds.to_netcdf(path)
    out = extract_file(str(path), {"G1": (1400.0, 1400.0), "G2": (2600.0, 400.0), "OFF": (900000.0, 900000.0)})
    g1 = out[out["id"] == "G1"].sort_values("date")
    assert list(g1["date"].dt.strftime("%Y-%m-%d")) == ["2023-01-01", "2023-01-02", "2023-01-03"]   # named by the day's 09:00 start, not the midpoint
    assert list(g1["rain_mm"]) == [data[0, 1, 1], data[1, 1, 1], data[2, 1, 1]]
    assert list(out[out["id"] == "G2"].sort_values("date")["rain_mm"]) == [data[0, 0, 2], data[1, 0, 2], data[2, 0, 2]]
    assert out[out["id"] == "OFF"]["rain_mm"].isna().all()                           # a gauge off the grid has no value, not the nearest edge cell
    assert len(extract_file(str(path), {})) == 0
