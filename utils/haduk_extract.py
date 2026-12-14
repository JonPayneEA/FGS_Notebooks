# Daily HadUK-Grid rainfall at points, read straight from the Met Office NetCDF files.
# Ported from Input_Analysis_Pipeline (pipelines/haduk.py), cut to points (each gauge's 1 km cell), so job 44 can run without the pipeline.
#
# The files are named like rainfall_hadukgrid_uk_1km_day_20230101-20230131.nc, one a month, with the variable `rainfall` (mm) on `projection_x_coordinate` and
# `projection_y_coordinate` (British National Grid, metres, cell centres). A HadUK rain day runs from 09:00 UTC to 09:00 UTC the next day; each day is labelled
# by the date of the 09:00 it starts at, taken from the file's time bounds where present. Met Office, Open Government Licence.
import re
from pathlib import Path

import numpy as np
import pandas as pd

_NAME = re.compile(r"_(\d{8})-(\d{8})\.nc$")
EASTING_RANGE = (0.0, 700000.0)         # British National Grid, England and Wales and Scotland
NORTHING_RANGE = (0.0, 1300000.0)


def find_files(root, variable="rainfall", freq="day", start_year=None):
    """The files for one variable and frequency anywhere under `root`, sorted by date, as (start date, path string) pairs. `start_year` drops earlier files."""
    pattern = f"**/{variable}_hadukgrid_uk_1km_{freq}_*.nc"
    out = []
    for p in Path(root).glob(pattern):
        hit = _NAME.search(p.name)
        if hit:
            start = pd.Timestamp(hit.group(1))
            if start_year is None or start.year >= int(start_year):
                out.append((start, str(p)))
    return sorted(out)


def nearest_index(axis, values):
    """Index of the nearest grid coordinate along an axis for each value."""
    axis = np.asarray(axis, dtype=float)
    return np.abs(axis[None, :] - np.asarray(values, dtype=float)[:, None]).argmin(axis=1)


def gauge_positions(rows):
    """
    British National Grid positions for gauges, as {id: (easting, northing)}.
    `rows` are dicts (or Series) with id and, where known, easting and northing in metres, and lat and long in degrees. An easting and northing inside the
    grid is used as given; otherwise a latitude and longitude is converted. A gauge with neither is left out. The first row for an id wins.
    """
    out, need_convert = {}, []
    for r in rows:
        gid = str(r["id"]).strip()
        if not gid or gid in out or gid in {k for k, _, _ in need_convert}:
            continue
        e, n = _num(r.get("easting")), _num(r.get("northing"))
        if e is not None and n is not None and EASTING_RANGE[0] < e < EASTING_RANGE[1] and NORTHING_RANGE[0] < n < NORTHING_RANGE[1]:
            out[gid] = (e, n)
            continue
        lat, lon = _num(r.get("lat")), _num(r.get("long"))
        if lat is not None and lon is not None and 49.0 < lat < 61.0 and -9.0 < lon < 3.0:
            need_convert.append((gid, lon, lat))
    if need_convert:
        from pyproj import Transformer
        t = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
        xs, ys = t.transform([c[1] for c in need_convert], [c[2] for c in need_convert])
        for (gid, _, _), x, y in zip(need_convert, xs, ys):
            out[gid] = (float(x), float(y))
    return out


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(f) else f


def day_labels(ds):
    """The date each step of an open file starts at 09:00 UTC: the lower time bound's date where the file has bounds, else the time's own date."""
    bounds = None
    for name in ("time_bnds", "time_bounds"):
        if name in ds:
            bounds = ds[name].values[:, 0]
    stamps = pd.to_datetime(bounds if bounds is not None else ds["time"].values)
    return stamps.normalize()


def extract_file(path, points, variable="rainfall"):
    """Daily series at each point from one file: a table of date, id and rain_mm. `points` maps an id to (easting, northing). Missing cells are NaN."""
    import xarray as xr
    ds = xr.open_dataset(path, decode_times=True)
    try:
        x = ds["projection_x_coordinate"].values
        y = ds["projection_y_coordinate"].values
        data = ds[variable]
        arr = data.transpose(data.dims[0], "projection_y_coordinate", "projection_x_coordinate").values.astype(float)
        dates = day_labels(ds)
    finally:
        ds.close()
    ids = list(points)
    if not ids:
        return pd.DataFrame(columns=["date", "id", "rain_mm"])
    where = np.asarray([points[i] for i in ids], dtype=float)
    ix, iy = nearest_index(x, where[:, 0]), nearest_index(y, where[:, 1])
    out_of_grid = (where[:, 0] < x.min() - 1000) | (where[:, 0] > x.max() + 1000) | (where[:, 1] < y.min() - 1000) | (where[:, 1] > y.max() + 1000)
    values = arr[:, iy, ix]                                                       # days by gauges
    values[:, out_of_grid] = np.nan
    return pd.DataFrame({"date": np.repeat(dates.to_numpy(), len(ids)), "id": np.tile(np.asarray(ids, dtype=object), len(dates)), "rain_mm": values.reshape(-1)})
