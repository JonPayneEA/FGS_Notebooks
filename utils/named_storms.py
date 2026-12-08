# =============================================================================
# utils/named_storms.py
# Read the Met Office named storm tables (https://weather.metoffice.gov.uk/warnings-and-advice/uk-storm-centre) into rows: one per named storm,
# with the date it was named, who named it when it was not the UK, Ireland and the Netherlands group, and the first and last day of its impact. Plain Python (re, html, datetime), so it is tested without Spark or the
# network. The notebook (jobs/40_load_named_storms) fetches the pages and writes the rows.
#
#   parse_dates        "27 - 28 September 2023" -> (2023-09-27, 2023-09-28); one date, a range, a range across months or years
#   parse_storm_table  the first table on a page -> one dict per storm
#   season_links       the past season pages linked from the main page
#   season_of          the storm season (September to August) a date falls in, as "2023-24"
#
# A date that cannot be read is returned as None and the row is marked "unparsed", never guessed. A storm named but with no impact yet
# (a name held in reserve, or a storm still to arrive) is kept, as "named_only".
# =============================================================================

import html as _html
import re
from datetime import date

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], start=1)}
SEASON_LINK = re.compile(r'href="([^"]*uk-storm-season-(\d{4})-(\d{2}))"', re.I)
_SEPARATOR = re.compile(r"\s*[-‐-―]\s*|\s+to\s+|\s+and\s+|\s*&\s*", re.I)
_NOTE = re.compile(r"\(([^)]*)\)")
_PART = re.compile(r"^(\d{1,2})(?:\s+([A-Za-z]+))?(?:\s+(\d{4}))?$")


def clean(text):
    """Cell text without tags, with entities decoded (non-breaking spaces included) and spaces collapsed."""
    t = re.sub(r"<[^>]+>", " ", str(text))
    t = _html.unescape(t).replace(" ", " ")
    return re.sub(r"\s+", " ", t).strip()


def split_note(text):
    """
    A date cell with the note the Met Office adds when another agency named the storm: "11 October 2017 (Named by NHC )" gives ("11 October 2017", "NHC").
    The note is returned without the words "named by", or None when there is none.
    """
    t = clean(text)
    notes = [re.sub(r"^\s*named\s+by\s+", "", n, flags=re.I).strip() for n in _NOTE.findall(t)]
    notes = [n for n in notes if n]
    return clean(_NOTE.sub(" ", t)), (notes[0] if notes else None)


def season_of(d):
    """The storm season a date falls in. Seasons run September to August, so 22 August 2024 is in 2023-24."""
    start = d.year if d.month >= 9 else d.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def parse_dates(text):
    """
    The first and last day in a date cell, as (start, end) dates; (None, None) for an empty cell; raises ValueError for text that cannot be read.
    One date gives the same day twice. A range may give the month and year once, at the end ("27 - 28 September 2023"), or leave out the year on
    the first part ("30 December - 2 January 2024"), which then falls in the year before.
    """
    t = clean(text)
    if not t:
        return None, None
    parts = [p for p in _SEPARATOR.split(t) if p]
    if not 1 <= len(parts) <= 2:
        raise ValueError(f"cannot read dates from {t!r}")
    read = []
    for p in parts:
        m = _PART.match(p.strip())
        if not m:
            raise ValueError(f"cannot read dates from {t!r}")
        day, month, year = m.groups()
        if month is not None and month.lower() not in MONTHS:
            raise ValueError(f"cannot read dates from {t!r}")
        read.append([int(day), MONTHS[month.lower()] if month else None, int(year) if year else None])
    last = read[-1]
    if last[1] is None or last[2] is None:
        raise ValueError(f"cannot read dates from {t!r}")
    first = read[0]
    own_month, own_year = first[1] is not None, first[2] is not None
    if first[1] is None:
        first[1] = last[1]
    if first[2] is None:
        first[2] = last[2]
    try:
        end = date(last[2], last[1], last[0])
        start = date(first[2], first[1], first[0])
        if start > end and own_month and not own_year and first[1] > last[1]:      # "30 December - 2 January 2024": the first part is the year before
            start = date(first[2] - 1, first[1], first[0])
    except ValueError as e:
        raise ValueError(f"cannot read dates from {t!r}") from e
    if start > end:
        raise ValueError(f"the dates in {t!r} run backwards")
    return start, end


def parse_storm_table(page_html, source_url="", season=None):
    """
    One dict per row of the first table on the page: season, name, named_date, impact_start, impact_end, named_text, impact_text, source_url and
    status ("impact", "named_only" or "unparsed"). `season` is used when given; otherwise it comes from the first date named.
    """
    tables = re.findall(r"<table.*?</table>", page_html, flags=re.S | re.I)
    if not tables:
        raise ValueError("no table on the page")
    rows = []
    for tr in re.findall(r"<tr.*?</tr>", tables[0], flags=re.S | re.I):
        cells = [clean(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, flags=re.S | re.I)]
        if len(cells) < 3 or cells[0].lower() == "name" or not cells[0]:
            continue
        name, named_text, impact_text = cells[0], cells[1], cells[2]
        named = start = end = None
        named_core, named_by = split_note(named_text)
        impact_core, _ = split_note(impact_text)
        try:
            named, _ = parse_dates(named_core)
            start, end = parse_dates(impact_core)
            status = "impact" if start else "named_only"
        except ValueError:
            status = "unparsed"
        rows.append({"season": None, "name": name, "named_date": named, "impact_start": start, "impact_end": end,
                     "named_by": named_by, "named_text": named_text, "impact_text": impact_text, "source_url": source_url, "status": status})
    one = season or next((season_of(r["named_date"]) for r in rows if r["named_date"]), None)
    for r in rows:
        r["season"] = season or (season_of(r["named_date"]) if r["named_date"] else one)
    return rows


def season_links(page_html, base="https://weather.metoffice.gov.uk"):
    """The past season pages linked from a page, as {season: absolute URL}, for example {"2023-24": "https://.../uk-storm-season-2023-24"}."""
    out = {}
    for href, y1, y2 in SEASON_LINK.findall(page_html):
        url = href if href.startswith("http") else base + (href if href.startswith("/") else "/" + href)
        out[f"{y1}-{y2}"] = url
    return dict(sorted(out.items()))


ROW_COLUMNS = ["season", "name", "named_date", "impact_start", "impact_end", "named_by", "named_text", "impact_text", "status", "source_url", "loaded_at"]


def to_rows(records, loaded_at):
    """
    Tuples for Spark, in ROW_COLUMNS order, with plain Python types: dates as date, text as str, a missing value as None, and loaded_at as a plain datetime.
    pandas Timestamps and NaT are the reason this exists: Spark refuses a tz-naive pandas Timestamp, and NaT is not None.
    """
    def plain(v):
        if v is None or (not isinstance(v, (str, date)) and v != v):       # None, NaN or NaT
            return None
        return v.date() if hasattr(v, "date") and callable(v.date) and not isinstance(v, date) else v
    out = []
    for r in records:
        out.append(tuple(loaded_at if c == "loaded_at" else plain(r.get(c)) for c in ROW_COLUMNS))
    return out
