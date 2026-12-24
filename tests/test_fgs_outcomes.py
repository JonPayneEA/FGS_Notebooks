# Tests for whether warnings followed each FGS polygon. Run with:  pytest tests
# Needs pandas only.
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.fgs_outcomes import areas_in_force, last_statement_of_day, polygon_outcomes, summarise  # noqa: E402

NOW = pd.Timestamp("2026-10-21 12:00")


def episodes(rows):
    """rows: (area, start, end or None)."""
    return pd.DataFrame({"episode_id": [f"e{i}" for i in range(len(rows))], "ea_area_code": [r[0] for r in rows], "area_type": "x",
                         "start_time": pd.to_datetime([r[1] for r in rows]), "end_time": pd.to_datetime([r[2] for r in rows]), "stale_open": False})


def polygons(rows):
    """rows: (statement, issue day, polygon, forecast date, source, rank)."""
    return pd.DataFrame(rows, columns=["statement_id", "issued_date", "poly_id", "forecast_date", "source", "risk_rank"])


def links(rows):
    """rows: (statement, polygon, forecast date, source, area, area type)."""
    return pd.DataFrame(rows, columns=["statement_id", "poly_id", "forecast_date", "source", "ea_area_code", "ea_area_type"])


def run(pol, lnk, eps):
    return polygon_outcomes(pol, lnk, areas_in_force(eps, NOW))


def test_a_polygon_counts_the_areas_under_it_that_had_a_warning_on_the_forecast_date():
    pol = polygons([(1, "2026-10-09", 7, "2026-10-10", "river", 3)])
    lnk = links([(1, 7, "2026-10-10", "river", "W1", "flood_warning"), (1, 7, "2026-10-10", "river", "W2", "flood_warning"),
                 (1, 7, "2026-10-10", "river", "A1", "flood_alert")])
    r = run(pol, lnk, episodes([("W1", "2026-10-10 08:00", "2026-10-11 09:00"), ("A1", "2026-10-08 08:00", "2026-10-12 09:00"),
                                ("W2", "2026-10-14 08:00", "2026-10-15 09:00")])).iloc[0]
    assert (r.areas, r.areas_in_force, r.warning_areas, r.warning_areas_in_force) == (3, 2, 2, 1)
    assert r.lead_days == 1
    assert r.any_in_force and r.any_warning


def test_areas_already_in_force_when_the_statement_was_issued_are_not_counted_as_new():
    pol = polygons([(1, "2026-10-09", 7, "2026-10-10", "river", 3)])
    lnk = links([(1, 7, "2026-10-10", "river", "W1", "flood_warning"), (1, 7, "2026-10-10", "river", "W2", "flood_warning")])
    r = run(pol, lnk, episodes([("W1", "2026-10-08 08:00", "2026-10-11 09:00"), ("W2", "2026-10-10 08:00", "2026-10-11 09:00")])).iloc[0]
    assert (r.areas_in_force, r.areas_new) == (2, 1)


def test_a_polygon_with_no_warning_is_kept_and_so_is_one_with_no_area_under_it():
    pol = polygons([(1, "2026-10-09", 7, "2026-10-10", "river", 2), (1, "2026-10-09", 8, "2026-10-10", "river", 2)])
    r = run(pol, links([(1, 7, "2026-10-10", "river", "W1", "flood_warning")]), episodes([("Z", "2026-10-01", "2026-10-20")])).set_index("poly_id")
    assert (r.loc[7, "areas"], bool(r.loc[7, "any_in_force"])) == (1, False)
    assert (r.loc[8, "areas"], bool(r.loc[8, "any_in_force"])) == (0, False)


def test_one_polygon_is_one_row_for_each_day_and_source_and_a_repeated_link_counts_once():
    pol = polygons([(1, "2026-10-09", 7, "2026-10-10", "river", 2), (1, "2026-10-09", 7, "2026-10-11", "river", 2),
                    (1, "2026-10-09", 7, "2026-10-10", "coastal", 3)])
    lnk = links([(1, 7, "2026-10-10", "river", "W1", "flood_warning")] * 2)
    r = run(pol, lnk, episodes([("W1", "2026-10-10", "2026-10-10 20:00")]))
    assert len(r) == 3
    assert r.set_index(["forecast_date", "source"]).loc[(pd.Timestamp("2026-10-10"), "river"), "areas"] == 1
    assert r["any_in_force"].sum() == 1


def test_days_that_are_not_over_or_come_before_the_warning_record_are_left_out():
    pol = polygons([(1, "2026-10-20", 7, "2026-10-20", "river", 2), (1, "2026-10-20", 7, "2026-10-21", "river", 2),
                    (1, "2026-10-20", 7, "2026-10-22", "river", 2), (0, "2026-09-01", 7, "2026-09-01", "river", 2)])
    eps = episodes([("W1", "2026-10-01", "2026-10-20")])
    out = polygon_outcomes(pol, links([]), areas_in_force(eps, NOW), first_day="2026-10-01", today=NOW)
    assert list(out["forecast_date"]) == [pd.Timestamp("2026-10-20")]


def test_only_the_last_statement_of_a_day_is_marked():
    s = pd.DataFrame({"statement_id": [1, 2, 3], "issued_at": ["2026-10-09T10:30:00", "2026-10-09T19:00:00", "2026-10-10T10:30:00"]})
    assert last_statement_of_day(s) == {2, 3}


def test_the_summary_leaves_out_polygons_with_no_area_and_gives_shares_by_risk():
    pol = polygons([(1, "2026-10-09", 1, "2026-10-10", "river", 2), (1, "2026-10-09", 2, "2026-10-10", "river", 2),
                    (1, "2026-10-09", 3, "2026-10-10", "river", 3), (1, "2026-10-09", 4, "2026-10-10", "river", 3)])
    lnk = links([(1, p, "2026-10-10", "river", a, "flood_warning") for p, a in ((1, "X"), (2, "W1"), (3, "W1"))])
    s = summarise(run(pol, lnk, episodes([("W1", "2026-10-10", "2026-10-11")]))).set_index("risk_rank")
    assert s.loc[2, "polygon_days"] == 2 and s.loc[2, "pct_any_in_force"] == 50
    assert s.loc[3, "polygon_days"] == 1 and s.loc[3, "pct_any_in_force"] == 100


def test_the_share_of_areas_does_not_reward_a_large_polygon():
    pol = polygons([(1, "2026-10-09", 1, "2026-10-10", "river", 2)])
    lnk = links([(1, 1, "2026-10-10", "river", a, "flood_warning") for a in ("W1", "X", "Y", "Z")])
    s = summarise(run(pol, lnk, episodes([("W1", "2026-10-10", "2026-10-11")]))).iloc[0]
    assert (s.pct_any_in_force, s.pct_areas_in_force) == (100, 25)
