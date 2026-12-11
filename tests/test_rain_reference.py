# Tests for the rain reference lines. Run with:  pytest tests
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.rain_reference import COLUMNS, month_reference, reference_table  # noqa: E402


def daily(years, per_day, month=10, gap=None):
    """One month a year, each year's days all `per_day[year]` mm; `gap` is a (year, day) with no value."""
    rows = []
    for y in years:
        for dt in pd.date_range(f"{y}-{month:02d}-01", periods=31 if month == 10 else 28):
            v = per_day[y]
            if gap == (y, dt.day):
                v = np.nan
            rows.append((dt, v))
    return pd.DataFrame(rows, columns=["date", "rain_mm"])


def test_running_totals_are_summarised_across_years():
    per = {1991: 1.0, 1992: 2.0, 1993: 3.0}
    r = month_reference(daily(per, per))
    assert set(r["month"]) == {10} and len(r) == 31
    d3 = r[r["day"] == 3].iloc[0]
    assert d3["lowest"] == 3.0 and d3["highest"] == 9.0 and d3["mean"] == 6.0       # 3, 6 and 9 mm by day 3
    assert d3["years"] == 3 and d3["normal_years"] == 3
    assert d3["p5"] < d3["p10"] < d3["mean"] < d3["p90"] < d3["p95"]
    assert r["first_year"].iloc[0] == 1991 and r["last_year"].iloc[0] == 1993


def test_a_month_with_a_gap_is_left_out_not_read_as_dry():
    per = {1991: 1.0, 1992: 2.0, 1993: 3.0}
    r = month_reference(daily(per, per, gap=(1992, 10)))
    assert r["years"].iloc[0] == 2                                                   # 1992 had a missing day
    assert r[r["day"] == 3].iloc[0]["lowest"] == 3.0 and r[r["day"] == 3].iloc[0]["highest"] == 9.0
    assert r[r["day"] == 31].iloc[0]["highest"] == 93.0                              # 1993's 31 days at 3 mm; the 1992 gap did not flatten anything


def test_the_mean_uses_the_normal_period_but_the_extremes_use_every_year():
    per = {1980: 10.0, 1991: 1.0, 1992: 1.0}
    r = month_reference(daily(per, per))
    d1 = r[r["day"] == 1].iloc[0]
    assert d1["mean"] == 1.0 and d1["normal_years"] == 2 and d1["years"] == 3
    assert d1["highest"] == 10.0
    none_in_normal = month_reference(daily({1950: 2.0, 1951: 4.0}, {1950: 2.0, 1951: 4.0}))
    assert none_in_normal[none_in_normal["day"] == 1].iloc[0]["mean"] == 3.0         # no year in the normal period: every year


def test_leap_day_comes_from_leap_years_only():
    rows = []
    for y in (2019, 2020):
        for dt in pd.date_range(f"{y}-02-01", f"{y}-02-{29 if y == 2020 else 28}"):
            rows.append((dt, 1.0))
    r = month_reference(pd.DataFrame(rows, columns=["date", "rain_mm"]))
    assert r["day"].max() == 29 and r[r["day"] == 29].iloc[0]["lowest"] == 29.0
    assert r[r["day"] == 28].iloc[0]["years"] == 2


def test_an_empty_or_unfinished_record_gives_an_empty_table():
    assert len(month_reference(None)) == 0
    assert len(month_reference(pd.DataFrame({"date": pd.date_range("2025-10-01", periods=12), "rain_mm": 1.0}))) == 0   # an unfinished month does not count


def test_the_table_for_many_gauges_carries_each_id():
    per = {1991: 1.0, 1992: 2.0}
    a, b = daily(per, per), daily(per, {1991: 5.0, 1992: 6.0})
    a["id"], b["id"] = "100", "200"
    t = reference_table(pd.concat([a, b]))
    assert list(t.columns) == COLUMNS and set(t["id"]) == {"100", "200"}
    assert t[(t["id"] == "200") & (t["day"] == 1)].iloc[0]["lowest"] == 5.0
