# =============================================================================
# utils/ctyua.py
# County and unitary authority boundaries for job 42. The pure parts: which columns hold the code and name (they carry the release year, CTYUA24CD), the English
# authorities only (ONS codes E06, E08, E09 and E10), and the rows to write. The download and the spatial work stay in the notebook.
# =============================================================================

import re

ENGLAND_PREFIXES = ("E06", "E08", "E09", "E10")


def pick_columns(columns):
    """The code and name columns of an ONS CTYUA file: CTYUA24CD and CTYUA24NM for December 2024, and the same pattern for another year. Raises if either is missing."""
    cols = [str(c) for c in columns]
    code = next((c for c in cols if re.fullmatch(r"CTYUA\d{2}CD", c, re.IGNORECASE)), None)
    name = next((c for c in cols if re.fullmatch(r"CTYUA\d{2}NM", c, re.IGNORECASE)), None)
    if not code or not name:
        raise ValueError(f"No CTYUA code and name columns in {cols}. Expected names like CTYUA24CD and CTYUA24NM.")
    return code, name


def is_english(code):
    return str(code).startswith(ENGLAND_PREFIXES)


def ctyua_rows(records, code_col, name_col, refreshed_at):
    """
    One row per English authority from an iterable of dicts (code, name, geometry as a GeoJSON string). Authorities outside England are dropped. A duplicated code keeps
    its first row, and a row with no code or no geometry is dropped and counted, so a short download shows up in the numbers.
    """
    rows, seen, dropped = [], set(), 0
    for r in records:
        code = str(r.get(code_col) or "").strip()
        geom = r.get("geometry")
        if not code or not is_english(code):
            continue
        if not geom or code in seen:
            dropped += 1
            continue
        seen.add(code)
        rows.append({"ctyua_id": code, "name": str(r.get(name_col) or "").strip(), "geometry": geom, "last_refreshed_at": refreshed_at})
    return rows, dropped
