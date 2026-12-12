# Reference lines for a period's running rainfall total, from HadUK-Grid daily rainfall at a gauge's 1 km cell.
# Ported from Input_Analysis_Pipeline (pipelines/accumulation.py: period_matrix and reference_lines).
# Pure pandas and numpy, no Spark, so it is tested without a cluster.
import numpy as np
import pandas as pd

NORMAL = (1991, 2020)
STATS = ["mean", "p5", "p10", "p90", "p95", "lowest", "highest"]
COLUMNS = ["id", "start_month", "n_months", "day"] + STATS + ["years", "normal_years", "first_year", "last_year"]

# The periods the app offers: a month, 3 months and 6 months from any start month, and the water year (October to September).
PERIODS = [(m, 1) for m in range(1, 13)] + [(m, 3) for m in range(1, 13)] + [(m, 6) for m in range(1, 13)] + [(10, 12)]


def period_matrix(daily, start_month, n_months):
    """
    Running totals over a period of `n_months` months starting on the 1st of `start_month`, for every year the period starts in (rows) by day of the period (columns,
    1 to its length, NaN beyond a shorter year's length). A period counts only if every one of its days has a value, so a gap is never taken for a dry spell.
    `daily` has date and rain_mm. Years are named by the year the period starts in.
    """
    d = pd.DataFrame({"date": pd.to_datetime(daily["date"]), "rain_mm": pd.to_numeric(daily["rain_mm"], errors="coerce")}).drop_duplicates("date").sort_values("date")
    if d.empty:
        return pd.DataFrame()
    rain = d.set_index("date")["rain_mm"]
    first, last = rain.index.min(), rain.index.max()
    full = rain.reindex(pd.date_range(first, last))
    rows = {}
    for year in range(first.year - 1, last.year + 1):
        start = pd.Timestamp(year=year, month=start_month, day=1)
        end = start + pd.DateOffset(months=n_months) - pd.Timedelta(days=1)
        if start < first or end > last:
            continue                                                       # the record does not cover the whole period
        vals = full.loc[start:end].to_numpy()
        if np.isnan(vals).any():
            continue                                                       # a gap: the year is left out, not read as dry
        rows[year] = np.cumsum(vals)
    if not rows:
        return pd.DataFrame()
    width = max(len(v) for v in rows.values())
    m = pd.DataFrame({y: pd.Series(v, index=range(1, len(v) + 1)) for y, v in rows.items()}).reindex(range(1, width + 1)).T.sort_index()
    return m


def period_reference(daily, start_month, n_months, normal=NORMAL):
    """
    The reference lines for one gauge and one period, by day of the period:
      mean                the mean over the normal period (default 1991 to 2020), or over every complete year when none starts inside it
      p5 p10 p90 p95      percentiles over every complete year
      lowest highest      the extremes over every complete year
    `years` is the number of complete years, `normal_years` how many start in the normal period. Day 366 comes from leap years only.
    """
    cols = [c for c in COLUMNS if c != "id"]
    if daily is None or len(daily) == 0:
        return pd.DataFrame(columns=cols)
    m = period_matrix(daily, start_month, n_months)
    if m.empty:
        return pd.DataFrame(columns=cols)
    in_normal = m[(m.index >= normal[0]) & (m.index <= normal[1])]
    mean_from = in_normal if len(in_normal) else m
    with np.errstate(all="ignore"):
        t = pd.DataFrame({"mean": mean_from.mean(), "p5": m.quantile(0.05), "p10": m.quantile(0.10), "p90": m.quantile(0.90), "p95": m.quantile(0.95),
                          "lowest": m.min(), "highest": m.max()})
    t.index.name = "day"
    t = t.reset_index()
    t["day"] = t["day"].astype(int)
    t.insert(0, "n_months", int(n_months))
    t.insert(0, "start_month", int(start_month))
    t["years"], t["normal_years"] = len(m), len(in_normal)
    t["first_year"], t["last_year"] = int(m.index.min()), int(m.index.max())
    return t[cols]


def gauge_reference(daily, normal=NORMAL, periods=PERIODS):
    """Every period's reference lines for one gauge, in one table (id is added by the caller)."""
    parts = [period_reference(daily, s, n, normal) for s, n in periods]
    parts = [p for p in parts if len(p)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=[c for c in COLUMNS if c != "id"])


def reference_table(daily, normal=NORMAL, periods=PERIODS):
    """Every gauge's reference lines in one table. `daily` has id, date and rain_mm (several gauges, as the pipeline's HadUK extract writes them)."""
    parts = []
    for gid, g in daily.groupby("id", sort=True):
        r = gauge_reference(g, normal, periods)
        if len(r):
            r.insert(0, "id", str(gid))
            parts.append(r)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)
