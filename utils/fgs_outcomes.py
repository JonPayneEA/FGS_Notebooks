# =============================================================================
# utils/fgs_outcomes.py
# Pure pandas: for each FGS polygon and forecast day, were alerts or warnings in force in the areas under it?
# No Spark, so it can be tested without Databricks. Used by jobs/49_fgs_polygon_outcomes.
#
# THE QUESTION. utils/fgs_coverage.py starts from a warning and asks whether a polygon covered it. This starts
# from the polygon and asks whether a warning followed. Together they give the hits, the polygons that came to
# nothing and the warnings the polygons missed.
#
# LIKE FOR LIKE. Job 07 links a river polygon only to river areas, a coastal one to coastal and tidal areas and
# a groundwater one to groundwater areas. Surface water has no warning areas, so it cannot be tested.
#
# DAYS, NOT HOURS, and only days that are over. An area counts as in force on every day from the first to the
# last of its warning, as in utils/fgs_coverage.py.
#
# ALREADY IN FORCE. A statement issued during a flood is drawn by people who can see the warnings. areas_new
# counts only the areas whose warning began on a later day than the statement was issued, so it is the fairer
# test of a forecast. It is always zero for the day of issue, because hours are not compared.
#
# WHAT THIS IS NOT. A warning is not a flood, and a polygon that comes to nothing is not always wrong: a Low
# risk should often come to nothing. The fair test is whether a higher risk is followed by warnings more often.
# =============================================================================

import pandas as pd

from utils.fgs_coverage import episode_days

KEY = ["statement_id", "poly_id", "forecast_date", "source"]
COUNTS = ["areas", "areas_in_force", "areas_new", "warning_areas", "warning_areas_in_force"]
OUTCOME_COLUMNS = ["statement_id", "issued_date", "poly_id", "forecast_date", "lead_days", "source", "risk_rank",
                   *COUNTS, "any_in_force", "any_new", "any_warning"]


def _days(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series).dt.normalize()


def areas_in_force(episodes: pd.DataFrame, now) -> pd.DataFrame:
    """One row per area and day it had an alert or warning in force, with the day the first of them began:
    ea_area_code, d, began. `episodes` are job 25's."""
    days = episode_days(episodes, now)
    return days.groupby(["ea_area_code", "d"], as_index=False).agg(began=("issue_date", "min"))


def last_statement_of_day(statements: pd.DataFrame) -> set:
    """The statement_id of the last statement issued on each day. `statements` has statement_id and issued_at."""
    s = statements.assign(t=pd.to_datetime(statements["issued_at"], utc=True)).sort_values(["t", "statement_id"])
    return set(s.groupby(s["t"].dt.date)["statement_id"].last())


def polygon_outcomes(polygons: pd.DataFrame, links: pd.DataFrame, in_force: pd.DataFrame, first_day=None, today=None) -> pd.DataFrame:
    """
    One row per polygon, forecast date and flood source.

    Args:
        polygons:  statement_id, issued_date, poly_id, forecast_date, source, risk_rank (1 Very Low to 4 High).
        links:     statement_id, poly_id, forecast_date, source, ea_area_code, ea_area_type: the areas under each polygon.
        in_force:  from areas_in_force().
        first_day: forecast dates before this are left out: the warning record had not begun.
        today:     forecast dates on or after this are left out: the day is not over.

    Returns OUTCOME_COLUMNS. A polygon with no area under it is kept with areas = 0, and cannot be judged.
    """
    p = polygons.copy()
    p["forecast_date"], p["issued_date"] = _days(p["forecast_date"]), _days(p["issued_date"])
    if first_day is not None:
        p = p[p["forecast_date"] >= pd.Timestamp(first_day).normalize()]
    if today is not None:
        p = p[p["forecast_date"] < pd.Timestamp(today).tz_localize(None).normalize()]
    p = p.groupby(KEY, as_index=False).agg(issued_date=("issued_date", "min"), risk_rank=("risk_rank", "max"))

    k = links.drop_duplicates(KEY + ["ea_area_code"]).copy()
    k["forecast_date"] = _days(k["forecast_date"])
    k = k.astype({c: p[c].dtype for c in KEY}).merge(p[KEY + ["issued_date"]], on=KEY)
    k = k.merge(in_force.rename(columns={"d": "forecast_date"}), on=["ea_area_code", "forecast_date"], how="left")
    warning = k["ea_area_type"] == "flood_warning"
    on = k["began"].notna()
    k = k.assign(areas=1, areas_in_force=on.astype(int), areas_new=(k["began"] > k["issued_date"]).astype(int),
                 warning_areas=warning.astype(int), warning_areas_in_force=(warning & on).astype(int))

    out = p.merge(k.groupby(KEY, as_index=False)[COUNTS].sum(), on=KEY, how="left")
    out[COUNTS] = out[COUNTS].fillna(0).astype(int)
    out["lead_days"] = (out["forecast_date"] - out["issued_date"]).dt.days
    out["any_in_force"], out["any_new"], out["any_warning"] = (out["areas_in_force"] > 0, out["areas_new"] > 0, out["warning_areas_in_force"] > 0)
    return out[OUTCOME_COLUMNS].sort_values(KEY).reset_index(drop=True)


def summarise(outcomes: pd.DataFrame, by=("source", "risk_rank")) -> pd.DataFrame:
    """For each group: the polygon days with an area under them, and the share (per cent) followed by any alert or
    warning, by a new one, and by a flood warning. pct_areas_in_force is the share of all the areas
    under them: a large polygon catches a warning by chance more often, and this does not reward it for its size."""
    d = outcomes[outcomes["areas"] > 0]
    g = d.groupby(list(by), as_index=False).agg(polygon_days=("areas", "size"), pct_any_in_force=("any_in_force", "mean"),
                                                pct_any_new=("any_new", "mean"), pct_any_warning=("any_warning", "mean"),
                                                _on=("areas_in_force", "sum"), _all=("areas", "sum"))
    g["pct_areas_in_force"] = 100 * g.pop("_on") / g.pop("_all")
    for c in ("pct_any_in_force", "pct_any_new", "pct_any_warning", "pct_areas_in_force"):
        g[c] = (g[c] if c == "pct_areas_in_force" else 100 * g[c]).round(0)
    return g
