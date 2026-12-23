# Tests for reading the UKV forecast runs. No network: the bucket is a dictionary. Run locally with:  pytest tests
import io
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

h5py = pytest.importorskip("h5py")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import utils.ukv as ukv  # noqa: E402

RUN = datetime(2026, 10, 24, 4)            # a 12 hour run
CELLS = np.array([500 * ukv.NX + 600, 500 * ukv.NX + 601, 502 * ukv.NX + 600])


def nc(run, lead, step, metres=0.002, x0=ukv.X_FIRST, units="m", shift=0):
    b = io.BytesIO()
    with h5py.File(b, "w") as f:
        d = f.create_dataset(ukv.VARIABLE, (ukv.NY, ukv.NX), "f4", chunks=(128, 128), compression="gzip", fillvalue=0)
        d[500, 600], d[500, 601], d[502, 600] = metres, metres * 2, 9.9e36
        d.attrs["units"] = np.bytes_(units)
        f["projection_x_coordinate"] = x0 + ukv.CELL * np.arange(ukv.NX)
        f["projection_y_coordinate"] = ukv.Y_FIRST + ukv.CELL * np.arange(ukv.NY)
        end = run.replace(tzinfo=timezone.utc).timestamp() + lead * 3600 + shift
        f["time_bnds"] = np.array([end - step * 3600, end], "i8")
    return b.getvalue()


class Bucket:
    def __init__(self, files):
        self.files, self.asked = files, 0

    def get(self, url, timeout=None):
        import types
        self.asked += 1
        body = self.files.get(url.split(".com/")[1])
        return types.SimpleNamespace(status_code=404 if body is None else 200, content=body, headers={"Last-Modified": "Sat, 24 Oct 2026 07:15:30 GMT"})


def bucket(run=RUN, leave_out=()):
    return Bucket({ukv.key(run, h, s): nc(run, h, s) for h, s in ukv.steps(run) if h not in leave_out})


def fetch(b, now, run=RUN):
    return ukv.fetch_run("https://x.com", run, CELLS, now, session=b, threads=2)


@pytest.mark.parametrize("hour, n, reach", [(3, 76, 120), (15, 76, 120), (0, 54, 54), (6, 54, 54), (21, 54, 54), (4, 12, 12), (23, 12, 12)])
def test_steps(hour, n, reach):
    s = ukv.steps(datetime(2026, 10, 24, hour))
    assert len(s) == n and s[-1][0] == reach and sum(k for _, k in s) == reach       # no hour is missed or counted twice


def test_key_matches_the_bucket():
    assert ukv.key(datetime(2026, 10, 24, 3), 108, 3) == "uk-deterministic-2km/20261024T0300Z/20261028T1500Z-PT0108H00M-rainfall_accumulation-PT03H.nc"


def test_runs_between():
    a, b = datetime(2026, 10, 24, 0, 10), datetime(2026, 10, 24, 15)
    assert ukv.runs_between(a, b)[0].hour == 1 and len(ukv.runs_between(a, b)) == 15
    assert [t.hour for t in ukv.runs_between(a, b, "three_hourly")] == [3, 6, 9, 12, 15]
    assert [t.hour for t in ukv.runs_between(a, b, "twice_daily")] == [3, 15]


def test_cell_of_the_true_origin():
    pytest.importorskip("pyproj")
    from pyproj import Transformer
    x, y = Transformer.from_crs(4326, 27700, always_xy=True).transform([-2.5], [54.9])
    assert ukv.cell_of(x, y)[0] == 518 * ukv.NX + 579


def test_read_rain_in_mm_with_a_fill_value_as_missing():
    mm = ukv.read_rain(nc(RUN, 5, 1), CELLS, RUN, 5, 1)
    assert mm[:2] == pytest.approx([2, 4], rel=1e-5) and np.isnan(mm[2])


@pytest.mark.parametrize("bad", [dict(x0=0.0), dict(units="mm"), dict(shift=3600)])
def test_read_rain_refuses_a_file_that_is_not_as_expected(bad):
    with pytest.raises(ValueError):
        ukv.read_rain(nc(RUN, 5, 1, **bad), CELLS, RUN, 5, 1)


def test_fetch_a_whole_run():
    got = fetch(bucket(), RUN + timedelta(hours=4))
    assert got["mm"].shape == (12, 3) and got["missing"] == 0 and got["arrived"] == datetime(2026, 10, 24, 7, 15, 30)
    assert got["steps"] == ukv.steps(RUN)


def test_a_run_still_arriving_is_left_for_later():
    b = bucket(leave_out=[12])
    assert fetch(b, RUN + timedelta(hours=3)) is None and b.asked == 1       # one question is enough
    assert fetch(bucket(leave_out=[5]), RUN + timedelta(hours=3)) is None


def test_an_old_run_with_a_gap_is_taken_and_says_so():
    got = fetch(bucket(leave_out=[5, 12]), RUN + timedelta(days=30))
    assert got["missing"] == 2 and (5, 1) not in got["steps"] and len(got["mm"]) == 10
    assert fetch(Bucket({}), RUN + timedelta(days=30)) is None


def test_a_server_error_raises(monkeypatch):
    import types
    monkeypatch.setattr(ukv.time, "sleep", lambda s: None)
    broken = types.SimpleNamespace(get=lambda url, timeout=None: types.SimpleNamespace(status_code=503))
    with pytest.raises(Exception, match="503"):
        fetch(broken, RUN + timedelta(days=1))
