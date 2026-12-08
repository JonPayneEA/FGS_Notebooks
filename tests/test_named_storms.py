# Tests for reading the Met Office named storm tables. Run with:  pytest tests
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime  # noqa: E402

from utils.named_storms import ROW_COLUMNS, parse_dates, parse_storm_table, season_links, season_of, split_note, to_rows  # noqa: E402

# Rows as the 2023-24 page gives them, including the non-breaking spaces, a range across two months and a single day.
PAGE = """
<table>
<tr><th>Name</th><th>Date named</th><th>Date of impact on UK and/or Ireland and/or Netherlands</th></tr>
<tr><td>Agnes</td><td>25 September 2023&nbsp;&nbsp;</td><td>27 - 28 September 2023</td></tr>
<tr><td>Babet</td><td>16 October 2023</td><td>18 - 21 October 2023</td></tr>
<tr><td>Ciarán</td><td>29 October 2023</td><td>1 - 2 November 2023</td></tr>
<tr><td>Elin</td><td>9 December 2023</td><td>9 December 2023</td></tr>
<tr><td>Lilian</td><td>22 August 2024</td><td>22 - 23 August 2024</td></tr>
</table>
"""


def test_one_day_and_a_range():
    assert parse_dates("9 December 2023") == (date(2023, 12, 9), date(2023, 12, 9))
    assert parse_dates("27 - 28 September 2023") == (date(2023, 9, 27), date(2023, 9, 28))
    assert parse_dates("24-25 October 2026") == (date(2026, 10, 24), date(2026, 10, 25))


def test_a_range_across_months_and_years():
    assert parse_dates("31 October - 2 November 2023") == (date(2023, 10, 31), date(2023, 11, 2))
    assert parse_dates("30 December - 2 January 2024") == (date(2023, 12, 30), date(2024, 1, 2))
    assert parse_dates("30 December 2023 - 2 January 2024") == (date(2023, 12, 30), date(2024, 1, 2))


def test_entities_and_an_empty_cell():
    assert parse_dates("25 September 2023&nbsp;&nbsp;") == (date(2023, 9, 25), date(2023, 9, 25))
    assert parse_dates("") == (None, None)
    assert parse_dates("&nbsp;") == (None, None)


def test_text_that_cannot_be_read_is_refused_not_guessed():
    for bad in ["soon", "31 February 2023", "5 - 4 March 2023", "March 2023"]:
        with pytest.raises(ValueError):
            parse_dates(bad)


def test_season_runs_september_to_august():
    assert season_of(date(2023, 9, 25)) == "2023-24"
    assert season_of(date(2024, 8, 22)) == "2023-24"
    assert season_of(date(2024, 9, 1)) == "2024-25"
    assert season_of(date(2026, 1, 5)) == "2025-26"


def test_the_table_becomes_one_row_per_storm():
    rows = parse_storm_table(PAGE, "u")
    assert [r["name"] for r in rows] == ["Agnes", "Babet", "Ciarán", "Elin", "Lilian"]
    assert {r["season"] for r in rows} == {"2023-24"}
    babet = rows[1]
    assert (babet["named_date"], babet["impact_start"], babet["impact_end"], babet["status"]) == (date(2023, 10, 16), date(2023, 10, 18), date(2023, 10, 21), "impact")
    assert rows[2]["impact_start"] == date(2023, 11, 1)                    # named in one month, impact in the next
    assert rows[0]["named_text"] == "25 September 2023"                    # entities cleaned


def test_a_name_held_in_reserve_is_kept_and_an_unreadable_row_is_marked():
    page = """<table><tr><th>Name</th><th>Date named</th><th>Impact</th></tr>
    <tr><td>Austen</td><td>20 October 2026</td><td>23 October 2026</td></tr>
    <tr><td>Chloe</td><td></td><td></td></tr>
    <tr><td>Dano</td><td>5 November 2026</td><td>to be confirmed</td></tr></table>"""
    rows = parse_storm_table(page, "u")
    assert [r["status"] for r in rows] == ["impact", "named_only", "unparsed"]
    assert rows[1]["season"] == "2026-27" and rows[2]["season"] == "2026-27"
    assert rows[2]["impact_start"] is None


def test_no_table_is_an_error():
    with pytest.raises(ValueError):
        parse_storm_table("<p>moved</p>")


def test_season_links():
    page = '<a href="/warnings-and-advice/uk-storm-centre/uk-storm-season-2016-17">a</a><a href="https://weather.metoffice.gov.uk/warnings-and-advice/uk-storm-centre/uk-storm-season-2015-16">b</a>'
    got = season_links(page)
    assert list(got) == ["2015-16", "2016-17"]
    assert got["2016-17"].startswith("https://weather.metoffice.gov.uk/")


def test_rows_for_spark_use_plain_python_types():
    pd = pytest.importorskip("pandas")
    rows = parse_storm_table(PAGE, "u")
    rows.append({"season": "2026-27", "name": "Chloe", "named_date": None, "impact_start": None, "impact_end": None, "named_text": "", "impact_text": "", "status": "named_only", "source_url": "u"})
    df = pd.DataFrame(rows)                                                  # pandas turns missing dates into NaN or NaT
    now = datetime(2026, 12, 8, 10, 0)
    out = to_rows(df.to_dict("records"), now)
    assert len(out) == len(rows) and all(len(r) == len(ROW_COLUMNS) for r in out)
    babet = out[1]
    assert babet[2] == date(2023, 10, 16) and type(babet[2]) is date
    assert babet[-1] == now and type(babet[-1]) is datetime
    chloe = out[-1]
    assert chloe[2] is None and chloe[3] is None and chloe[4] is None


def test_a_storm_named_by_another_agency_keeps_its_date_and_says_who():
    assert split_note("11 October 2017 (Named by NHC )") == ("11 October 2017", "NHC")
    assert split_note("3 October 2020 (named by Meteo France )") == ("3 October 2020", "Meteo France")
    assert split_note("9 December 2023") == ("9 December 2023", None)
    page = """<table><tr><th>Name</th><th>Date named</th><th>Impact</th></tr>
    <tr><td>Ex-Hurricane Ophelia</td><td>11 October 2017 (Named by NHC )</td><td>16 - 17 October 2017</td></tr>
    <tr><td>Alex</td><td>3 October 2020 (named by Meteo France )</td><td>02 - 04 October 2020</td></tr>
    <tr><td>Jorge</td><td>7 February 2020 (Named by AEMet )</td><td>28 February - 01 March 2020</td></tr></table>"""
    rows = parse_storm_table(page, "u", season="2020-21")
    assert [r["status"] for r in rows] == ["impact", "impact", "impact"]
    assert [r["named_by"] for r in rows] == ["NHC", "Meteo France", "AEMet"]
    assert rows[1]["impact_start"] == date(2020, 10, 2) and rows[1]["impact_end"] == date(2020, 10, 4)
    assert rows[2]["impact_start"] == date(2020, 2, 28) and rows[2]["impact_end"] == date(2020, 3, 1)
    assert "Named by NHC" in rows[0]["named_text"]                          # the text is kept as the page gives it
