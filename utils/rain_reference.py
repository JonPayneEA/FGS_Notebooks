# Reference lines for a month's running rainfall total, from HadUK-Grid daily rainfall at a gauge's 1 km cell.
# Ported from Input_Analysis_Pipeline (pipelines/accumulation.py: period_matrix and reference_lines), cut to the single calendar month.
# Pure pandas, no Spark, so it is tested without a cluster.
import calendar

import numpy as np
import pandas as pd

NORMAL = (1991, 2020)
STATS = ["mean", "p5", "p10", "p90", "p95", "lowest", "highest"]
COLUMNS = ["id", "month", "day"] + STATS + ["years", "normal_years", "first_year", "last_year"]


def month_reference(daily, normal=NORMAL):
    """
    The reference lines for one gauge, by month and day of month.

    `daily` has date and rain_mm (HadUK-Grid, one row a day). For every month the running total is built for each year; a month counts only if every one of
    its days has a value, so a gap is never taken for a dry spell. Then, for each day of the month, across the complete years:
      mean                the mean over the normal period (default 1991 to 2020), or over every complete year when none falls inside it
      p5 p10 p90 p95      percentiles over every complete year
      lowest highest      the extremes over every complete year
    `years` is the number of complete years, `normal_years` how many fall in the normal period. Day 29 of February uses leap years only.
    Returns one row per month and day: month, day, the seven lines, years, normal_years, first_year, last_year (id is added by the caller).
    """
    out_cols = [c for c in COLUMNS if c != "id"]
    if daily is None or len(daily) == 0:
        return pd.DataFrame(columns=out_cols)
    d = pd.DataFrame({"date": pd.to_datetime(daily["date"]), "rain_mm": pd.to_numeric(daily["rain_mm"], errors="coerce")})
    d = d.drop_duplicates("date").sort_values("date")
    d["year"], d["month"], d["day"] = d["date"].dt.year, d["date"].dt.month, d["date"].dt.day
    d["cum"] = d.groupby(["year", "month"])["rain_mm"].cumsum()                  # NaN from the first gap on
    size = d.groupby(["year", "month"])["rain_mm"].transform("size")
    valid = d.groupby(["year", "month"])["rain_mm"].transform(lambda s: s.notna().all())
    n_days = [calendar.monthrange(int(y), int(m))[1] for y, m in zip(d["year"], d["month"])]
    d = d[valid & (size.to_numpy() == np.array(n_days))]
    rows = []
    for month, g in d.groupby("month"):
        m = g.pivot(index="year", columns="day", values="cum").sort_index()
        if m.empty:
            continue
        in_normal = m[(m.index >= normal[0]) & (m.index <= normal[1])]
        mean_from = in_normal if len(in_normal) else m
        with np.errstate(all="ignore"):
            t = pd.DataFrame({"mean": mean_from.mean(), "p5": m.quantile(0.05), "p10": m.quantile(0.10), "p90": m.quantile(0.90), "p95": m.quantile(0.95),
                              "lowest": m.min(), "highest": m.max()})
        t.index.name = "day"
        t = t.reset_index()
        t.insert(0, "month", int(month))
        t["years"], t["normal_years"] = len(m), len(in_normal)
        t["first_year"], t["last_year"] = int(m.index.min()), int(m.index.max())
        rows.append(t)
    if not rows:
        return pd.DataFrame(columns=out_cols)
    out = pd.concat(rows, ignore_index=True)
    out["day"] = out["day"].astype(int)
    return out[out_cols]


def reference_table(daily, normal=NORMAL):
    """Every gauge's reference lines in one table. `daily` has id, date and rain_mm (several gauges, as the pipeline's HadUK extract writes them)."""
    parts = []
    for gid, g in daily.groupby("id", sort=True):
        r = month_reference(g, normal)
        if len(r):
            r.insert(0, "id", str(gid))
            parts.append(r)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)
