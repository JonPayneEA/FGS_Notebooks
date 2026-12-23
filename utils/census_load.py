# =============================================================================
# utils/census_load.py
# Pure pandas: read Census 2021 output-area tables (Nomis bulk downloads) and the English Indices of Deprivation 2025 into the shape
# the exposure grid needs. No Spark and no network here, so it can be tested without Databricks. jobs/29_load_census_deprivation does the
# downloading and the writing.
#
# CENSUS. A Nomis bulk table is a zip holding one CSV per geography level (census2021-ts001-oa.csv, -lsoa.csv ...). Each CSV has date,
# geography, geography code, then one column per category ("Age: Aged 65 to 69 years"). The column wording can change between releases,
# so columns are found by what they say, and a table that does not give a total says so instead of guessing.
#   population   TS001, usual residents, all categories
#   households   TS041, number of households
#   age65plus    TS007A, the five-year bands from 65 to 69 upwards (summed; the bands are found by their text)
#   no_car_households  TS045, households with no car or van (a count of households, not people)
#   bad_health         TS037, people in bad health plus people in very bad health
#   limited_lot        TS038, people disabled under the Equality Act whose day-to-day activities are limited a lot
# IoD2025. The "all ranks, scores, deciles and population denominators" file (File 7), one row per LSOA. Columns are found by text, not
# position.
# =============================================================================

import io
import re
import zipfile

import pandas as pd


def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def read_nomis_zip(content: bytes, level: str = "oa") -> pd.DataFrame:
    """The CSV for one geography level from a Nomis bulk zip held as bytes (the file whose name ends -<level>.csv)."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(f"-{level.lower()}.csv")]
        if not names:
            raise ValueError(f"No file ending -{level}.csv in the zip. It holds: {z.namelist()[:12]}")
        with z.open(names[0]) as f:
            return pd.read_csv(f)


def _code_column(df: pd.DataFrame) -> str:
    for c in df.columns:
        if _norm(c) == "geography code":
            return c
    raise ValueError(f"No 'geography code' column. Columns present: {list(df.columns)[:10]}")


def _total_column(df: pd.DataFrame, prefer: str = "total") -> str:
    """The all-categories column: the one whose category text is 'Total' (first match)."""
    cand = [c for c in df.columns if re.search(rf"(^|[:;] ?){prefer}\b", str(c), re.I) and "geography" not in str(c).lower() and str(c).lower() not in ("date",)]
    if not cand:
        raise ValueError(f"No '{prefer}' column. Columns present: {list(df.columns)[:10]}")
    return cand[0]


def _value_columns(df: pd.DataFrame) -> list:
    return [c for c in df.columns if "geography" not in str(c).lower() and str(c).lower() != "date"]


def _households_column(df: pd.DataFrame) -> str:
    """The households count. Census table ts041 has one value column, named 'Number of households: Number of households; measures: Value',
    with no 'Total' in it; an older layout had 'Number of households: Total'. Prefer a Total, then the households column, then the only
    value column."""
    try:
        return _total_column(df)
    except ValueError:
        pass
    cand = [c for c in _value_columns(df) if "household" in str(c).lower()]
    if cand:
        return cand[0]
    vals = _value_columns(df)
    if len(vals) == 1:
        return vals[0]
    raise ValueError(f"No households column. Columns present: {list(df.columns)[:10]}")


def age65plus_columns(df: pd.DataFrame) -> list:
    """The age-band columns for 65 and over: 'Aged 65 to 69 years' up to 'Aged 85 years and over'."""
    out = []
    for c in df.columns:
        t = str(c).lower()
        m = re.search(r"aged (\d+)(?: to (\d+))?(?: years)?(?: and (?:over|under))?", t)
        if not m or "age" not in t:
            continue
        lo = int(m.group(1))
        if "and under" in t:
            continue
        if lo >= 65:
            out.append(c)
    return out


def census_oa_table(ts001: pd.DataFrame, ts007a: pd.DataFrame, ts041: pd.DataFrame = None):
    """
    One row per output area: oa, population, households, age65plus, share_65plus. Returns (table, report). The report says which columns
    were used and flags an age table whose bands do not add up to the total (a sign a band was missed).
    """
    out = ts001[[_code_column(ts001), _total_column(ts001)]].copy()
    out.columns = ["oa", "population"]
    rep = {"population_column": _total_column(ts001)}
    a_code = _code_column(ts007a)
    bands = age65plus_columns(ts007a)
    if not bands:
        raise ValueError(f"No age 65 and over columns found. Columns present: {list(ts007a.columns)[:12]}")
    age = pd.DataFrame({"oa": ts007a[a_code], "age65plus": ts007a[bands].sum(axis=1)})
    rep["age_columns"] = bands
    try:
        tot = _total_column(ts007a)
        age["age_total"] = ts007a[tot].to_numpy()
        rep["age_total_column"] = tot
    except ValueError:
        pass
    out = out.merge(age, on="oa", how="left")
    if ts041 is not None:
        h = ts041[[_code_column(ts041), _households_column(ts041)]].copy()
        h.columns = ["oa", "households"]
        out = out.merge(h, on="oa", how="left")
        rep["households_column"] = _households_column(ts041)
    else:
        out["households"] = float("nan")
    if "age_total" in out:
        off = (pd.to_numeric(out["age_total"], errors="coerce") - pd.to_numeric(out["population"], errors="coerce")).abs()
        rep["age_total_differs_from_population_in"] = int((off > 0.5).sum())
        # Census 2021 perturbs each table separately (disclosure control), so small differences between tables are expected;
        # a large one would mean a column or a merge is wrong
        rep["age_total_max_difference"] = int(off.max()) if len(off) else 0
        rep["age_total_differs_by_more_than_5"] = int((off > 5).sum())
        rep["age_total_difference_in_people"] = int(pd.to_numeric(out["age_total"], errors="coerce").sum() - pd.to_numeric(out["population"], errors="coerce").sum())
        out = out.drop(columns=["age_total"])
    out["share_65plus"] = (out["age65plus"] / out["population"]).where(out["population"] > 0)
    for c in ("population", "households", "age65plus"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    rep["rows"] = int(len(out)); rep["england_rows"] = int(out["oa"].astype(str).str.startswith("E").sum())
    return out, rep


def _columns_with(df: pd.DataFrame, *needles, exclude=()) -> list:
    """Value columns whose normalised text holds every needle and none of the excluded words."""
    out = []
    for c in _value_columns(df):
        t = _norm(c)
        if all(n in t for n in needles) and not any(x in t for x in exclude):
            out.append(c)
    return out


def census_vulnerability_table(ts045: pd.DataFrame = None, ts037: pd.DataFrame = None, ts038: pd.DataFrame = None):
    """One row per output area: oa, no_car_households (TS045), bad_health (TS037, bad plus very bad), limited_lot (TS038, day-to-day activities
    limited a lot). A table passed as None gives a column of NaN. Returns (table, report); the report says which columns were summed, so a
    change of wording in a release shows up in the printed output. A table whose columns cannot be found raises, rather than count nothing."""
    rep, frames = {}, []

    def one(df, name, out_col, needles_list, exclude=()):
        if df is None:
            return
        cols = []
        for needles in needles_list:
            found = _columns_with(df, *needles, exclude=exclude)
            if not found:
                raise ValueError(f"{name}: no column holding {needles}. Columns present: {[str(c) for c in _value_columns(df)][:10]}")
            cols += found
        cols = list(dict.fromkeys(cols))
        t = pd.DataFrame({"oa": df[_code_column(df)], out_col: df[cols].apply(pd.to_numeric, errors="coerce").sum(axis=1, min_count=1)})
        rep[f"{out_col}_columns"] = [str(c) for c in cols]
        frames.append(t)

    one(ts045, "ts045", "no_car_households", [("no cars or vans",)])
    one(ts037, "ts037", "bad_health", [("bad health",)])                       # matches "Bad health" and "Very bad health"; "Very good health" has no "bad"
    one(ts038, "ts038", "limited_lot", [("limited a lot",)])
    out = pd.DataFrame({"oa": pd.Series([], dtype="object")})
    for t in frames:
        out = t if out.empty else out.merge(t, on="oa", how="outer")
    for c in ("no_car_households", "bad_health", "limited_lot"):
        if c not in out:
            out[c] = float("nan")
    rep["rows"] = int(len(out))
    return out[["oa", "no_car_households", "bad_health", "limited_lot"]], rep


def find_iod_links(html: str, base: str = "https://www.gov.uk") -> list:
    """Links on the gov.uk statistics page that look like the IoD2025 'all ranks, scores, deciles' file (File 7), best first.
    Relative links are made absolute, and gov.uk's csv-preview pages (which are web pages, not the file) are left out."""
    from urllib.parse import urljoin
    links = [urljoin(base, u) for u in re.findall(r'href="([^"]+\.(?:csv|xlsx|ods))"', html, flags=re.I)]
    links = [u for u in links if "csv-preview" not in u.lower()]
    def score(u):
        s = u.lower()
        return (("assets.publishing.service.gov.uk" in s) * 8 + ("file_7" in s or "file 7" in s) * 4
                + ("all_ranks" in s or "all ranks" in s or "scores" in s) * 2 + ("deciles" in s) * 1 + s.endswith(".csv") * 1)
    return sorted(set(links), key=score, reverse=True)


def iod_lsoa_table(raw: pd.DataFrame):
    """
    One row per LSOA from the IoD2025 file: lsoa, lsoa_name where present, imd_score, imd_rank (1 most deprived), imd_decile (1 most deprived 10 per cent), and each
    domain's decile where present (domain_<name>_decile). Columns are found by their text. Returns (table, report).
    """
    cols = {c: _norm(c) for c in raw.columns}
    def pick(*pats, exclude=()):
        for c, n in cols.items():
            if all(re.search(p, n) for p in pats) and not any(re.search(e, n) for e in exclude):
                return c
        return None
    code = pick(r"lsoa", r"code")
    imd = r"index of multiple deprivation|^imd"
    score = pick(imd, r"score")
    rank = pick(imd, r"rank")
    dec = pick(imd, r"decile")
    if code is None or dec is None:
        raise ValueError(f"Could not find the LSOA code and IMD decile columns. Columns present: {list(raw.columns)[:14]}")
    out = pd.DataFrame({"lsoa": raw[code], "imd_decile": pd.to_numeric(raw[dec], errors="coerce")})
    name = pick(r"lsoa", r"name")
    if name: out["lsoa_name"] = raw[name]
    if score: out["imd_score"] = pd.to_numeric(raw[score], errors="coerce")
    if rank: out["imd_rank"] = pd.to_numeric(raw[rank], errors="coerce")
    for c, n in cols.items():
        m = re.match(r"(income|employment|education.*|health.*|crime|barriers.*|living environment).* decile", n)
        if m and c != dec and "index of multiple" not in n:
            out["domain_" + re.sub(r"[^a-z]+", "_", m.group(1)).strip("_") + "_decile"] = pd.to_numeric(raw[c], errors="coerce")
    rep = {"code_column": code, "decile_column": dec, "rows": int(len(out)), "decile_values": sorted(out["imd_decile"].dropna().unique().tolist())[:12],
           "england_lsoas": int(out["lsoa"].astype(str).str.startswith("E01").sum())}
    return out, rep
