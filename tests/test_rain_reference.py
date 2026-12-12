# Tests for the rain reference lines. Run with:  pytest tests
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.rain_reference import COLUMNS, PERIODS, gauge_reference, period_matrix, period_reference, reference_table  # noqa: E402


def record(years, per_day, gap=None):
    """Every day of the given years, each year's days all `per_day[year]` mm; `gap` is a date with no value."""
    rows = []
    for y in years:
        for dt in pd.date_range(f"{y}-01-01", f"{y}-12-31"):
            rows.append((dt, np.nan if gap is not None and dt == pd.Timestamp(gap) else per_day[y]))
    return pd.DataFrame(rows, columns=["date", "rain_mm"])


PER = {1991: 1.0, 1992: 2.0, 1993: 3.0}


def test_running_totals_are_summarised_across_years():
    r = period_reference(record(PER, PER), 10, 1)                                   # October, three years
    assert len(r) == 31 and set(r["start_month"]) == {10} and set(r["n_months"]) == {1}
    d3 = r[r["day"] == 3].iloc[0]
    assert d3["lowest"] == 3.0 and d3["highest"] == 9.0 and d3["mean"] == 6.0       # 3, 6 and 9 mm by day 3
    assert d3["years"] == 3 and d3["normal_years"] == 3
    assert d3["p5"] < d3["p10"] < d3["mean"] < d3["p90"] < d3["p95"]
    assert r["first_year"].iloc[0] == 1991 and r["last_year"].iloc[0] == 1993


def test_a_period_with_a_gap_is_left_out_not_read_as_dry():
    r = period_reference(record(PER, PER, gap="1992-10-10"), 10, 1)
    assert r["years"].iloc[0] == 2                                                   # 1992's October had a missing day
    assert r[r["day"] == 3].iloc[0]["lowest"] == 3.0 and r[r["day"] == 3].iloc[0]["highest"] == 9.0
    assert r[r["day"] == 31].iloc[0]["highest"] == 93.0


def test_a_longer_period_runs_across_the_year_end():
    per = {1991: 1.0, 1992: 2.0, 1993: 3.0}
    r = period_reference(record(per, per), 12, 3)                                    # December to February: starts in 1991 and 1992 are complete
    assert r["day"].max() == 91 or r["day"].max() == 90                              # 31 + 31 + 28 or 29 days
    assert r["years"].iloc[0] == 2 and r["first_year"].iloc[0] == 1991 and r["last_year"].iloc[0] == 1992
    d1 = r[r["day"] == 1].iloc[0]
    assert d1["lowest"] == 1.0 and d1["highest"] == 2.0                              # the first day of each December period


def test_the_water_year_starts_in_october_and_needs_a_full_year():
    per = {y: float(y - 1990) for y in range(1991, 1996)}
    r = period_reference(record(per, per), 10, 12)
    assert r["years"].iloc[0] == 4                                                   # Oct 1991 to Sep 1995 are covered; Oct 1995 is not
    assert r["day"].max() in (365, 366)
    assert r[r["day"] == 365].iloc[0]["lowest"] >= 365.0


def test_the_mean_uses_the_normal_period_but_the_extremes_use_every_year():
    per = {1980: 10.0, 1991: 1.0, 1992: 1.0}
    r = period_reference(record(per, per), 10, 1)
    d1 = r[r["day"] == 1].iloc[0]
    assert d1["mean"] == 1.0 and d1["normal_years"] == 2 and d1["years"] == 3 and d1["highest"] == 10.0
    alone = {1950: 2.0, 1951: 4.0}
    n = period_reference(record(alone, alone), 10, 1)
    assert n[n["day"] == 1].iloc[0]["mean"] == 3.0                                   # no year in the normal period: every year


def test_leap_day_comes_from_leap_years_only():
    per = {2019: 1.0, 2020: 1.0, 2021: 1.0}
    r = period_reference(record(per, per), 2, 1)                                     # February
    assert r["day"].max() == 29 and r[r["day"] == 29].iloc[0]["years"] == 3
    assert r[r["day"] == 29].iloc[0]["lowest"] == 29.0 and r[r["day"] == 29].iloc[0]["highest"] == 29.0   # only 2020 reaches day 29


def test_an_empty_or_unfinished_record_gives_an_empty_table():
    assert len(period_reference(None, 10, 1)) == 0
    short = pd.DataFrame({"date": pd.date_range("2025-10-01", periods=12), "rain_mm": 1.0})
    assert len(period_reference(short, 10, 1)) == 0 and period_matrix(short, 10, 1).empty


def test_every_offered_period_is_built_for_a_gauge_and_many_gauges_carry_their_ids():
    per = {y: 1.0 for y in range(1990, 1996)}
    g = gauge_reference(record(per, per))
    assert set(zip(g["start_month"], g["n_months"])) <= set(PERIODS) and (10, 12) in set(zip(g["start_month"], g["n_months"]))
    a, b = record(per, per), record(per, {y: 5.0 for y in per})
    a["id"], b["id"] = "100", "200"
    t = reference_table(pd.concat([a, b]), periods=[(10, 1)])
    assert list(t.columns) == COLUMNS and set(t["id"]) == {"100", "200"}
    assert t[(t["id"] == "200") & (t["day"] == 1)].iloc[0]["lowest"] == 5.0
