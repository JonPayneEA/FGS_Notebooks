# =============================================================================
# utils/ukv.py
# Rain from the Met Office UKV, the 2 km forecast for the UK, in the open bucket. Plain functions with no Spark, so the tests can run them. Job 47 calls them.
#
#   steps, runs_between     what each run should hold, and the runs in a period
#   fetch_run               the rain of one run in the cells asked for, step by step
#   cell_of                 which forecast cell a point is in
#   cells_round             the four forecast cells round a point and how much each counts, for a smooth map
#
# RUNS (UTC)   Every hour, and they do not all reach as far:
#                03 and 15             120 hours: hourly rain to 54 hours, then 3-hour rain
#                the other 3-hourly    54 hours of hourly rain
#                every other hour      12 hours of hourly rain
# STEPS        A 3-hour total stays a 3-hour total: `step_hours` says which it is. Splitting it would make up detail.
# ARRIVED      When the last file of the run reached the bucket: 3 to 4 hours after the start of the run. Compare runs by this, or a page looking back shows a
#              forecast nobody had yet.
#
# LIMITS       The archive has gaps. A 2 km model does not place a single storm: it can have the right storm in the wrong valley.
# LICENCE      Met Office, British Crown copyright, CC BY-SA 4.0.
# =============================================================================

import io
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import numpy as np

NY, NX = 970, 1042                                  # rows from the south, columns from the west
X_FIRST, Y_FIRST, CELL = -1158000.0, -1036000.0, 2000.0      # the middle of the first cell, and the cell size, in metres on the grid's own projection
PROJ = "+proj=laea +lat_0=54.9 +lon_0=-2.5 +x_0=0 +y_0=0 +a=6378137 +b=6356752.314140356 +units=m +no_defs"
VARIABLE = "thickness_of_rainfall_amount"
READY_WITHIN = timedelta(hours=9)                   # a run still short of files after this is taken as it is


def steps(run):
    """[(hours from the start of the run to the end of the step, length of the step in hours)] for a run starting at this time."""
    if run.hour in (3, 15):
        return [(h, 1) for h in range(1, 55)] + [(h, 3) for h in range(57, 121, 3)]
    return [(h, 1) for h in range(1, 55 if run.hour % 3 == 0 else 13)]


KINDS = {"all": range(24), "three_hourly": range(0, 24, 3), "twice_daily": (3, 15)}


def runs_between(start, end, kind="all"):
    """The runs starting from `start` to `end`, both included, oldest first."""
    t = start.replace(minute=0, second=0, microsecond=0)
    if t < start:
        t += timedelta(hours=1)
    out = []
    while t <= end:
        if t.hour in KINDS[kind]:
            out.append(t)
        t += timedelta(hours=1)
    return out


def key(run, lead, step):
    return f"uk-deterministic-2km/{run:%Y%m%dT%H%MZ}/{run + timedelta(hours=lead):%Y%m%dT%H%MZ}-PT{lead:04d}H00M-rainfall_accumulation-PT{step:02d}H.nc"


def cell_of(x, y):
    """The cell (row * NX + column) each British National Grid point is in."""
    from pyproj import Transformer
    u, v = Transformer.from_crs(27700, PROJ, always_xy=True).transform(x, y)
    col, row = np.rint((np.asarray(u) - X_FIRST) / CELL).astype(int), np.rint((np.asarray(v) - Y_FIRST) / CELL).astype(int)
    if col.min() < 0 or row.min() < 0 or col.max() >= NX or row.max() >= NY:
        raise ValueError("A point is outside the forecast grid")
    return row * NX + col


def cells_round(x, y):
    """(cells, weights), each with one row per British National Grid point and four columns: the forecast at a point is the weighted sum of its four cells."""
    from pyproj import Transformer
    u, v = Transformer.from_crs(27700, PROJ, always_xy=True).transform(x, y)
    c, r = (np.asarray(u) - X_FIRST) / CELL, (np.asarray(v) - Y_FIRST) / CELL
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    if c0.min() < 0 or r0.min() < 0 or c0.max() + 1 >= NX or r0.max() + 1 >= NY:
        raise ValueError("A point is outside the forecast grid")
    e, n = c - c0, r - r0
    return (np.column_stack([r0 * NX + c0, r0 * NX + c0 + 1, (r0 + 1) * NX + c0, (r0 + 1) * NX + c0 + 1]),
            np.column_stack([(1 - n) * (1 - e), (1 - n) * e, n * (1 - e), n * e]))


def read_rain(content, cells, run, lead, step):
    """mm in each of `cells` from one file. Raises if the grid, the units or the period is not the one expected, because each would give wrong rain quietly."""
    import h5py
    row, col = np.divmod(np.asarray(cells), NX)
    with h5py.File(io.BytesIO(content), "r") as f:
        v, x, y = f[VARIABLE], f["projection_x_coordinate"], f["projection_y_coordinate"]
        if v.shape != (NY, NX) or abs(x[0] - X_FIRST) > 1 or abs(y[0] - Y_FIRST) > 1 or abs(x[1] - x[0] - CELL) > 1 or abs(y[1] - y[0] - CELL) > 1:
            raise ValueError(f"The forecast grid has changed: {v.shape} cells from {x[0]}, {y[0]}")
        units = v.attrs["units"]
        if (units.decode() if isinstance(units, bytes) else str(units)) != "m":
            raise ValueError(f"The rain is in {units!r}, not metres")
        ends = run.replace(tzinfo=timezone.utc).timestamp() + lead * 3600
        if [int(b) for b in f["time_bnds"][:]] != [int(ends - step * 3600), int(ends)]:
            raise ValueError(f"The file for {lead} hours into the {run} run covers another period")
        r0, c0 = row.min(), col.min()
        box = v[r0:row.max() + 1, c0:col.max() + 1].astype(float)
    mm = box[row - r0, col - c0] * 1000
    return np.where((mm >= -0.01) & (mm < 1000), np.maximum(mm, 0), np.nan)      # a fill value is far outside this


def _get(session, url, tries=3):
    """The response, or None where the bucket has no such file."""
    import requests
    for i in range(tries):
        try:
            r = session.get(url, timeout=60)
            if r.status_code == 404:
                return None
            if r.status_code == 200:
                return r
            error = requests.HTTPError(f"HTTP {r.status_code} from {url}")
        except (requests.ConnectionError, requests.Timeout) as e:
            error = e
        if i < tries - 1:
            time.sleep(2 * (i + 1))
    raise error


def make_session(threads=16):
    import requests
    s = requests.Session()
    s.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=threads))
    return s


def fetch_run(bucket_url, run, cells, now, session=None, threads=16):
    """
    {steps: [(lead, step)], mm: one row per step and one column per cell, missing: how many steps have no file, arrived: when the last file came}.
    None when the bucket has nothing for the run yet, or not all of it and the run is younger than READY_WITHIN: try again later.
    """
    session = session or make_session(threads)
    base, plan = bucket_url.rstrip("/") + "/", steps(run)
    young = now - run < READY_WITHIN
    last = _get(session, base + key(run, *plan[-1]))        # the last file to arrive: without it a young run is not ready, and the rest need not be read
    if last is None and young:
        return None
    with ThreadPoolExecutor(threads) as pool:
        files = list(pool.map(lambda s: _get(session, base + key(run, *s)), plan[:-1])) + [last]
    got = [(s, f) for s, f in zip(plan, files) if f is not None]
    if not got or (young and len(got) < len(plan)):
        return None
    arrived = max(parsedate_to_datetime(f.headers["Last-Modified"]) for _, f in got).astimezone(timezone.utc).replace(tzinfo=None)
    return {"steps": [s for s, _ in got], "mm": np.stack([read_rain(f.content, cells, run, *s) for s, f in got]), "missing": len(plan) - len(got), "arrived": arrived}
