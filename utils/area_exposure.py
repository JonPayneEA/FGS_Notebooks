# =============================================================================
# utils/area_exposure.py
# Exposure of flood warning and alert areas, counted from the address points (plan: docs/EXPOSURE_AND_RISK_GRID_PLAN.md). Pure numpy, pandas,
# shapely and pyproj, so it is tested without Spark. The notebook (jobs/35_build_warning_area_exposure) feeds it one 50 km tile of points at a time.
#
# WHY POINTS: a point is in an area or it is not (no 50 m cell edge error, which matters for small areas), and the band is looked up at the
# point. Areas overlap, so a person can be in several: warnings within warnings and alerts within alerts. Each KIND (flood_warning,
# flood_alert) is counted separately, and within a kind a point has a DEPTH, the number of areas of that kind that cover it.
#
# FOR EACH AREA, FOUR VIEWS OF A MEASURE (people, households, addresses, over-65s, people in the High or Medium band):
#   gross    everyone in the area. Summing gross over areas counts a person in two overlapping areas twice, so it is for one area, not for a total.
#   unique   those covered by this area alone (depth 1). Unique figures can be added across areas without double counting.
#   split    each person shared equally among the areas that cover them (1 / depth). Split figures add up to the true total.
#   shared   gross minus unique: who else is also covered.
# And per kind: the distinct total covered by any area (the union), and the people the areas miss.
#
#   point_values        the measures per point: people, households, over-65s, deprivation, and by rivers and sea band and Flood Zone
#   to_bng_polygons     GeoJSON text (WGS84) -> valid polygons in British National Grid, with the reason for any dropped
#   tile_stats          one tile's points against all areas: per-area sums, overlapping pairs, area by constituency, coverage, constituency totals
#   finish_areas        add the derived columns (mean deprivation, shared, shares of the area's people)
#   site_stats          critical sites per area, by group, and in the higher bands
# =============================================================================

import numpy as np
import pandas as pd
import shapely

RS_BANDS = {1: "very_low", 2: "low", 3: "medium", 4: "high"}
BASE = ["addresses", "people", "households", "over65"]
BAND_PEOPLE = [f"people_rs_{b}" for b in RS_BANDS.values()]
BAND_HOUSEHOLDS = [f"households_rs_{b}" for b in RS_BANDS.values()]
FZ_PEOPLE = ["people_fz2", "people_fz3", "people_fz3_sea", "people_fz3_river", "people_fz3_both"]
OTHER = ["people_rs_high_medium", "households_rs_high_medium", "people_imd_1_2", "imd_w", "imd_wsum"]
# surface water by band: a separate hazard, shown as context and never added to the rivers and sea figures
SW_PEOPLE = [f"people_sw_{b}" for b in RS_BANDS.values()] + ["people_sw_high_medium"]
# Census vulnerability, as counts: households with no car or van, people in bad or very bad health, people whose day-to-day activities are
# limited a lot; and the same counts inside the rivers and sea High or Medium band
VULN = ["no_car_households", "people_bad_health", "people_limited_lot",
        "no_car_households_rs_high_medium", "people_bad_health_rs_high_medium", "people_limited_lot_rs_high_medium"]
VALUE_COLS = BASE + BAND_PEOPLE + BAND_HOUSEHOLDS + FZ_PEOPLE + OTHER + SW_PEOPLE + VULN
# the measures that also get a unique and a split view
UNIQUE_SPLIT = ["addresses", "people", "households", "over65", "people_rs_high_medium"]
KINDS = ("flood_warning", "flood_alert")
SOURCE_BY_CODE = {"F": "fluvial", "C": "coastal", "T": "tidal", "G": "groundwater", "B": "fluvial and coastal"}


# Which address point column holds the code of each geography responders work to (the same names as job 32's GEOGRAPHIES).
GEO_COLUMNS = {"local_authority_district": "lad", "county_or_unitary": "ctyua", "ward": "ward", "constituency": "pcon",
               "police_force_area": "pfa", "region": "rgn", "neighbourhood": "lsoa"}
NEIGHBOURHOOD = "neighbourhood"      # counted with the geographies, then written to its own table with the deprivation scores (area_neighbourhoods)
GEO_VALUE_COLS = ["addresses", "people", "households", "over65", "people_rs_high_medium"]


def point_values(points: pd.DataFrame) -> pd.DataFrame:
    """The measures carried by each address point, one column each (float). `points` has people, households, over65, imd_decile, rofrs_rank and
    the fz_*_rank columns, and optionally rofsw_rank, no_car_hh, bad_health and limited_lot (absent: zeros). `addresses` is 1 for a real address and 0 for an output area centre point (which carries people but is not an address)."""
    d = pd.DataFrame(index=points.index)
    people = pd.to_numeric(points["people"], errors="coerce").fillna(0.0)
    hh = pd.to_numeric(points["households"], errors="coerce").fillna(0.0)
    d["addresses"] = (points["point_source"] == "nsul").astype(float) if "point_source" in points else 1.0
    d["people"], d["households"] = people, hh
    d["over65"] = pd.to_numeric(points["over65"], errors="coerce").fillna(0.0)
    rank = pd.to_numeric(points["rofrs_rank"], errors="coerce").fillna(0)
    for r, name in RS_BANDS.items():
        d[f"people_rs_{name}"] = people.where(rank == r, 0.0)
        d[f"households_rs_{name}"] = hh.where(rank == r, 0.0)
    d["people_rs_high_medium"] = people.where(rank >= 3, 0.0)
    d["households_rs_high_medium"] = hh.where(rank >= 3, 0.0)
    fz = pd.to_numeric(points["fz_rank"], errors="coerce").fillna(0)
    d["people_fz2"] = people.where(fz == 1, 0.0)
    d["people_fz3"] = people.where(fz == 2, 0.0)
    for col, name in (("fz_sea_rank", "people_fz3_sea"), ("fz_river_rank", "people_fz3_river"), ("fz_river_and_sea_rank", "people_fz3_both")):
        d[name] = people.where(pd.to_numeric(points[col], errors="coerce").fillna(0) == 2, 0.0) if col in points else 0.0
    sw = pd.to_numeric(points["rofsw_rank"], errors="coerce").fillna(0) if "rofsw_rank" in points else pd.Series(0, index=points.index)
    for r, name in RS_BANDS.items():
        d[f"people_sw_{name}"] = people.where(sw == r, 0.0)
    d["people_sw_high_medium"] = people.where(sw >= 3, 0.0)
    for src, name in (("no_car_hh", "no_car_households"), ("bad_health", "people_bad_health"), ("limited_lot", "people_limited_lot")):
        v = pd.to_numeric(points[src], errors="coerce").fillna(0.0) if src in points else pd.Series(0.0, index=points.index)
        d[name] = v
        d[f"{name}_rs_high_medium"] = v.where(rank >= 3, 0.0)
    dec = pd.to_numeric(points["imd_decile"], errors="coerce")
    d["people_imd_1_2"] = people.where(dec <= 2, 0.0)
    d["imd_w"] = np.where(dec.notna(), people * dec.fillna(0), 0.0)
    d["imd_wsum"] = np.where(dec.notna(), people, 0.0)
    return d[VALUE_COLS]


def _polygonal_parts(g):
    """Every non-empty Polygon inside a geometry of any kind (recursing through multi-part geometries and collections)."""
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    if g.geom_type in ("MultiPolygon", "GeometryCollection"):
        return [p for member in g.geoms for p in _polygonal_parts(member)]
    return []


def _repair(g):
    """(valid polygon or multipolygon, reason) from a possibly invalid polygon. make_valid first; if it fails or leaves nothing polygonal (GEOS
    versions differ: some raise 'Overlay input is mixed-dimension' on malformed input), buffer(0). The parts of a make_valid result do not overlap,
    so they are assembled directly, with no overlay. The reason, when there is no polygon, is 'empty after repair' (a repair ran and left no area:
    a collapsed polygon) or 'could not be repaired' (every repair raised an error)."""
    if g.is_valid:
        return g, "ok"
    ran = False
    for fix in (shapely.make_valid, lambda x: x.buffer(0)):
        try:
            parts = _polygonal_parts(fix(g))
        except Exception:
            continue
        ran = True
        if parts:
            return (parts[0] if len(parts) == 1 else shapely.MultiPolygon(parts)), "ok"
    return None, ("empty after repair" if ran else "could not be repaired")


def to_bng_polygons(geojson_texts, source_epsg: int = 4326):
    """GeoJSON text (WGS84 unless `source_epsg` says otherwise) -> (polygons in British National Grid, status) per input. status is 'ok', 'no geometry',
    'not a polygon' (a line or point: it has no area to count addresses in), 'empty after repair' or 'could not be repaired'. Invalid polygons are
    repaired one at a time, so one bad polygon cannot stop the run, and only the polygonal part is kept."""
    from pyproj import Transformer
    tr = Transformer.from_crs(source_epsg, 27700, always_xy=True) if source_epsg != 27700 else None
    out, status = [], []
    for t in geojson_texts:
        if t is None or not isinstance(t, str) or not t.strip():
            out.append(None); status.append("no geometry"); continue
        try:
            g = shapely.from_geojson(t)
        except Exception:
            out.append(None); status.append("no geometry"); continue
        if g is None or g.is_empty:
            out.append(None); status.append("no geometry"); continue
        if g.geom_type not in ("Polygon", "MultiPolygon"):
            out.append(None); status.append("not a polygon"); continue
        try:
            if tr is not None:
                g = shapely.transform(g, lambda c: np.column_stack(tr.transform(c[:, 0], c[:, 1])))
            fixed, why = _repair(g)
        except Exception:
            out.append(None); status.append("could not be repaired"); continue
        out.append(fixed); status.append(why)
    return out, status


def _sum_by(frame: pd.DataFrame, by, cols) -> pd.DataFrame:
    return frame.groupby(by, sort=False)[list(cols)].sum()


def tile_stats(points: pd.DataFrame, geoms, area_ids, kinds, min_pair_people: float = 0.0, extra_maps: dict = None) -> dict:
    """One tile's points against all areas. `geoms` is a list of polygons (British National Grid), `area_ids` and `kinds` are parallel to it.
    `extra_maps` adds geographies reached through a lookup (see the area_geo code below).
    Returns a dict of frames, each a sum that can be added across tiles (concatenate, then groupby the key columns and sum):
      area      (kind, area_id): gross VALUE_COLS, then <measure>_unique and <measure>_split for UNIQUE_SPLIT
      pairs     (kind, area_a, area_b): shared addresses and people (a < b)
      area_pcon (kind, area_id, pcon): addresses, people, households, over65, people_rs_high_medium, people_fz3
      area_geo  (kind, area_id, geography, code): addresses, people, households, over65, people_rs_high_medium, for every geography in GEO_COLUMNS
                (the neighbourhoods too, which area_neighbourhoods takes out)
      coverage  (kind): the distinct total covered by any area of the kind, and 'all' (every point), for the gap
      pcon      (pcon): all points, and those covered by a warning and by an alert area, for the gap by constituency
    """
    vals = point_values(points)
    n = len(points)
    pcon = points["pcon"].astype("object").where(points["pcon"].notna(), "") if "pcon" in points else pd.Series([""] * n, index=points.index)
    pcon = pcon.to_numpy()
    tree = shapely.STRtree(np.asarray(geoms, dtype=object))
    pt = shapely.points(points["easting"].to_numpy(dtype="float64"), points["northing"].to_numpy(dtype="float64"))
    pi, ai = tree.query(pt, predicate="intersects")
    area_ids, kinds = np.asarray(area_ids, dtype=object), np.asarray(kinds, dtype=object)
    arr = vals.to_numpy()

    pairs = pd.DataFrame({"point": pi, "area": ai})
    pairs["kind"], pairs["area_id"] = kinds[ai], area_ids[ai]
    pairs["depth"] = pairs.groupby(["kind", "point"])["area"].transform("size").to_numpy()
    D = pd.DataFrame(arr[pi], columns=VALUE_COLS)
    D["kind"], D["area_id"] = pairs["kind"].to_numpy(), pairs["area_id"].to_numpy()

    gross = _sum_by(D, ["kind", "area_id"], VALUE_COLS)
    one = pairs["depth"].to_numpy() == 1
    uniq = _sum_by(D[one], ["kind", "area_id"], UNIQUE_SPLIT).add_suffix("_unique")
    inv = 1.0 / pairs["depth"].to_numpy()
    S = D[UNIQUE_SPLIT].mul(inv, axis=0)
    S["kind"], S["area_id"] = D["kind"].to_numpy(), D["area_id"].to_numpy()
    split = _sum_by(S, ["kind", "area_id"], UNIQUE_SPLIT).add_suffix("_split")
    area = gross.join(uniq, how="left").join(split, how="left").fillna(0.0)

    # overlapping pairs of areas of the same kind, with what they share
    ov = pairs[pairs["depth"] > 1][["kind", "point", "area_id"]]
    if len(ov):
        m = ov.merge(ov, on=["kind", "point"], suffixes=("_a", "_b"))
        m = m[m["area_id_a"] < m["area_id_b"]]
        m["addresses"] = arr[m["point"].to_numpy(), VALUE_COLS.index("addresses")]
        m["people"] = arr[m["point"].to_numpy(), VALUE_COLS.index("people")]
        prs = m.groupby(["kind", "area_id_a", "area_id_b"], sort=False)[["addresses", "people"]].sum()
    else:
        prs = pd.DataFrame(columns=["addresses", "people"], index=pd.MultiIndex.from_arrays([[], [], []], names=["kind", "area_id_a", "area_id_b"]))

    # each area split by constituency
    ap_cols = ["addresses", "people", "households", "over65", "people_rs_high_medium", "people_fz3"]
    AP = pd.DataFrame(vals[ap_cols].to_numpy()[pi], columns=ap_cols)
    AP["kind"], AP["area_id"], AP["pcon"] = pairs["kind"].to_numpy(), pairs["area_id"].to_numpy(), pcon[pi]
    area_pcon = _sum_by(AP, ["kind", "area_id", "pcon"], ap_cols)

    # each area split by every geography responders work to (district, county, ward, constituency, police force, region)
    geo_parts = []
    for geography, col in GEO_COLUMNS.items():
        if col not in points:
            continue
        code = points[col].astype("object").where(points[col].notna(), "").to_numpy()
        G = pd.DataFrame(vals[GEO_VALUE_COLS].to_numpy()[pi], columns=GEO_VALUE_COLS)
        G["kind"], G["area_id"], G["geography"], G["code"] = pairs["kind"].to_numpy(), pairs["area_id"].to_numpy(), geography, code[pi]
        geo_parts.append(_sum_by(G, ["kind", "area_id", "geography", "code"], GEO_VALUE_COLS))
    # geographies the address points do not carry, reached through a lookup on a column they do (fire and rescue authority from the output area,
    # combined authority from the district): extra_maps is {geography: (point column, {key: code})}. A point whose key is not in the map has no code.
    for geography, (col, mapping) in (extra_maps or {}).items():
        if col not in points:
            continue
        code = points[col].astype("object").map(mapping).fillna("").to_numpy()
        G = pd.DataFrame(vals[GEO_VALUE_COLS].to_numpy()[pi], columns=GEO_VALUE_COLS)
        G["kind"], G["area_id"], G["geography"], G["code"] = pairs["kind"].to_numpy(), pairs["area_id"].to_numpy(), geography, code[pi]
        geo_parts.append(_sum_by(G, ["kind", "area_id", "geography", "code"], GEO_VALUE_COLS))
    area_geo = (pd.concat(geo_parts) if geo_parts else
                pd.DataFrame(columns=GEO_VALUE_COLS, index=pd.MultiIndex.from_arrays([[], [], [], []], names=["kind", "area_id", "geography", "code"])))

    # the distinct total covered by any area of a kind, against every point
    # the four rivers and sea bands are carried too (BAND_PEOPLE), so the gap can be read for every band, not only High and Medium
    cov_cols = ["addresses", "people", "households", "over65", "people_rs_high_medium", "households_rs_high_medium", "people_fz3"] + BAND_PEOPLE
    cov_rows = {"all": vals[cov_cols].sum()}
    covered = {}
    for k in KINDS:
        idx = np.unique(pi[kinds[ai] == k])
        covered[k] = idx
        cov_rows[k] = vals[cov_cols].iloc[idx].sum()
    # a point covered by an area of either kind: what neither a warning nor an alert area reaches is all minus this
    any_idx = np.unique(np.concatenate([covered[k] for k in KINDS])) if KINDS else np.array([], dtype=int)
    cov_rows["any"] = vals[cov_cols].iloc[any_idx].sum()
    coverage = pd.DataFrame(cov_rows).T
    coverage.index.name = "kind"

    # by constituency: all points, and those a warning or an alert area covers
    PC = vals[cov_cols].copy()
    PC["pcon"] = pcon
    for k, short in (("flood_warning", "warning"), ("flood_alert", "alert")):
        flag = np.zeros(n, dtype=bool)
        flag[covered[k]] = True
        for c in ("people", "people_rs_high_medium", "households_rs_high_medium", "people_fz3") + tuple(BAND_PEOPLE):
            PC[f"{c}_in_{short}_area"] = vals[c].where(flag, 0.0)
    flag_any = np.zeros(n, dtype=bool)
    flag_any[any_idx] = True
    for c in ("people", "people_rs_high_medium") + tuple(BAND_PEOPLE):
        PC[f"{c}_in_any_area"] = vals[c].where(flag_any, 0.0)
    pc_cols = [c for c in PC.columns if c != "pcon"]
    pcon_tot = _sum_by(PC, "pcon", pc_cols)
    return {"area": area, "pairs": prs, "area_pcon": area_pcon, "area_geo": area_geo, "coverage": coverage, "pcon": pcon_tot}


def combine_tiles(parts, key_levels) -> pd.DataFrame:
    """Add up one kind of tile_stats frame across tiles (they are all sums)."""
    parts = [p for p in parts if p is not None and len(p)]
    if not parts:
        return pd.DataFrame()
    d = pd.concat(parts)
    return d.groupby(level=list(range(d.index.nlevels)), sort=False).sum() if d.index.nlevels > 1 else d.groupby(level=0, sort=False).sum()


def finish_areas(area: pd.DataFrame, meta: pd.DataFrame) -> pd.DataFrame:
    """Join the area details (`meta`: kind, area_id and anything else) to the summed figures and add the derived columns: mean deprivation decile,
    people shared with another area, the share of the area's people in a High or Medium band, and addresses and people that are zero."""
    a = area.reset_index()
    d = meta.merge(a, on=["kind", "area_id"], how="left")
    for c in [c for c in d.columns if c in VALUE_COLS or c.endswith("_unique") or c.endswith("_split")]:
        d[c] = d[c].fillna(0.0)
    d["imd_mean_decile"] = (d["imd_w"] / d["imd_wsum"].where(d["imd_wsum"] > 0)).round(2)
    d["people_shared"] = d["people"] - d["people_unique"]
    d["share_people_shared"] = (d["people_shared"] / d["people"].where(d["people"] > 0)).round(4)
    d["share_people_high_medium"] = (d["people_rs_high_medium"] / d["people"].where(d["people"] > 0)).round(4)
    d["share_people_imd_1_2"] = (d["people_imd_1_2"] / d["people"].where(d["people"] > 0)).round(4)
    return d.drop(columns=["imd_w", "imd_wsum"])


def site_stats(sites: pd.DataFrame, geoms, area_ids, kinds) -> pd.DataFrame:
    """Critical sites per area (kind, area_id): all, by group, and in the rivers and sea band High or Medium and in Flood Zone 3.
    `sites` has easting, northing, site_group, rofrs_rank, fz_rank."""
    cols = ["sites", "sites_health", "sites_education", "sites_emergency", "sites_utilities", "sites_rs_high_medium", "sites_fz3"]
    if sites is None or not len(sites):
        return pd.DataFrame(columns=cols, index=pd.MultiIndex.from_arrays([[], []], names=["kind", "area_id"]))
    tree = shapely.STRtree(np.asarray(geoms, dtype=object))
    pi, ai = tree.query(shapely.points(sites["easting"].to_numpy(dtype="float64"), sites["northing"].to_numpy(dtype="float64")), predicate="intersects")
    g = sites["site_group"].astype(str).str.lower().to_numpy()
    f = pd.DataFrame({"sites": 1.0}, index=range(len(sites)))
    for grp in ("health", "education", "emergency", "utilities"):
        f[f"sites_{grp}"] = (g == grp).astype(float)
    f["sites_rs_high_medium"] = (pd.to_numeric(sites["rofrs_rank"], errors="coerce").fillna(0).to_numpy() >= 3).astype(float)
    f["sites_fz3"] = (pd.to_numeric(sites["fz_rank"], errors="coerce").fillna(0).to_numpy() == 2).astype(float)
    D = f.iloc[pi].reset_index(drop=True)
    D["kind"], D["area_id"] = np.asarray(kinds, dtype=object)[ai], np.asarray(area_ids, dtype=object)[ai]
    return _sum_by(D, ["kind", "area_id"], cols)


SITE_BAND = {4: "High", 3: "Medium", 2: "Low", 1: "Very Low"}


def site_membership(sites: pd.DataFrame, geoms, area_ids, kinds) -> pd.DataFrame:
    """One row per critical site inside an area (a site in two areas has two rows): the area, the site's name, group and type, and its rivers and
    sea band. `sites` has site_id, name, site_group, site_type, easting, northing, rofrs_rank. The list the app shows under an area."""
    cols = ["kind", "area_id", "site_id", "name", "site_group", "site_type", "band", "rofrs_rank", "easting", "northing"]
    if sites is None or not len(sites):
        return pd.DataFrame(columns=cols)
    tree = shapely.STRtree(np.asarray(geoms, dtype=object))
    pi, ai = tree.query(shapely.points(sites["easting"].to_numpy(dtype="float64"), sites["northing"].to_numpy(dtype="float64")), predicate="intersects")
    d = sites.iloc[pi].reset_index(drop=True).copy()
    d["kind"], d["area_id"] = np.asarray(kinds, dtype=object)[ai], np.asarray(area_ids, dtype=object)[ai]
    d["rofrs_rank"] = pd.to_numeric(d["rofrs_rank"], errors="coerce").fillna(0).astype(int)
    d["band"] = d["rofrs_rank"].map(SITE_BAND).fillna("None")
    return d[cols].sort_values(["kind", "area_id", "rofrs_rank", "name"], ascending=[True, True, False, True]).reset_index(drop=True)


def tile_signature(areas: pd.DataFrame, tile_counts: pd.DataFrame) -> dict:
    """What a saved set of tile results was made from: the areas (ids and kinds) and the tiles with their point counts. If either changes
    the saved results are stale and must be recomputed."""
    ids = "|".join(sorted(areas["kind"].astype(str) + ":" + areas["area_id"].astype(str)))
    tiles = {str(t): int(n) for t, n in zip(tile_counts["tile"], tile_counts["count"])}
    import hashlib
    # the measure columns are part of the signature, so results saved before a measure was added are recomputed, not reused with the column missing
    return {"areas": len(areas), "areas_hash": hashlib.sha1(ids.encode()).hexdigest(), "tiles": tiles,
            "measures_hash": hashlib.sha1("|".join(VALUE_COLS + ["coverage:bands+any:v2", "geo:neighbourhood"]).encode()).hexdigest()}


def checkpoint_to_bytes(results, log, signature: dict) -> bytes:
    """The per-tile sums (not address-level data), the log and the signature they were made from, as bytes, for a table or a file. The reader is
    this module's checkpoint_from_bytes, and the table is written only by the job's own owners, so a pickle is acceptable here."""
    import pickle
    return pickle.dumps({"signature": signature, "results": results, "log": log}, protocol=pickle.HIGHEST_PROTOCOL)


def checkpoint_from_bytes(blob: bytes, signature: dict):
    """(results, log, '') if `blob` holds results made from the same areas and tiles; otherwise (None, None, the reason)."""
    import pickle
    if not blob:
        return None, None, "the saved results are empty"
    try:
        saved = pickle.loads(bytes(blob))
    except Exception as e:                      # a corrupt or foreign payload
        return None, None, f"the saved results could not be read ({str(e)[:80]})"
    if not isinstance(saved, dict) or saved.get("signature") != signature:
        return None, None, "the areas or the address points have changed since the results were saved"
    return saved["results"], saved["log"], ""


def save_tile_checkpoint(path: str, results, log, signature: dict) -> None:
    """The same, to a file: written to a temporary name and renamed, so a half-written file is never trusted."""
    import os
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(checkpoint_to_bytes(results, log, signature))
    os.replace(tmp, path)


def load_tile_checkpoint(path: str, signature: dict):
    """(results, log, '') from a file made by save_tile_checkpoint, or (None, None, the reason)."""
    import os
    if not os.path.exists(path):
        return None, None, "no saved results at that path"
    with open(path, "rb") as f:
        return checkpoint_from_bytes(f.read(), signature)


def finish_area_geographies(area_geo: pd.DataFrame, exposure: pd.DataFrame, names: pd.DataFrame = None) -> pd.DataFrame:
    """The summed area by geography frame as rows: the responder's name (from `names`: geography, code, name), and the share of the area's people
    in it. Rows with no code (points outside the lookup) are dropped. Biggest share first within each area and geography."""
    g = area_geo.reset_index()
    g = g[(g["code"].astype(str).str.len() > 0) & (g["geography"] != NEIGHBOURHOOD)]
    if names is not None and len(names):
        g = g.merge(names[["geography", "code", "name"]].drop_duplicates(["geography", "code"]), on=["geography", "code"], how="left")
    else:
        g["name"] = None
    tot = exposure.set_index(["kind", "area_id"])["people"]
    g["share_of_area_people"] = (g["people"] / tot.reindex(pd.MultiIndex.from_frame(g[["kind", "area_id"]])).to_numpy()).round(4)
    return g.sort_values(["kind", "area_id", "geography", "people"], ascending=[True, True, True, False]).reset_index(drop=True)


def area_neighbourhoods(area_geo: pd.DataFrame, exposure: pd.DataFrame, imd: pd.DataFrame) -> pd.DataFrame:
    """Each area split by neighbourhood (LSOA), with the neighbourhood's own deprivation figures from `imd` (job 29: lsoa, imd_score, imd_rank,
    imd_decile, and lsoa_name where the table has it). The counts are the part of the neighbourhood inside the area; the score, rank and decile
    are the whole neighbourhood's. One with no row in `imd` keeps its counts and has blank scores. Most deprived first within each area."""
    g = area_geo.reset_index()
    g = g[(g["geography"] == NEIGHBOURHOOD) & (g["code"].astype(str).str.len() > 0)].drop(columns="geography").rename(columns={"code": "lsoa"})
    m = imd.drop_duplicates("lsoa").set_index("lsoa")
    for c in ("lsoa_name", "imd_score", "imd_rank", "imd_decile"):
        g[c] = g["lsoa"].map(m[c]) if c in m else (None if c == "lsoa_name" else np.nan)
    tot = exposure.set_index(["kind", "area_id"])["people"]
    g["share_of_area_people"] = (g["people"] / tot.reindex(pd.MultiIndex.from_frame(g[["kind", "area_id"]])).to_numpy()).round(4)
    return g.sort_values(["kind", "area_id", "imd_rank", "lsoa"], na_position="last").reset_index(drop=True)


def area_cell_scores(cells: pd.DataFrame, geoms, area_ids, kinds, chunk: int = 2_000_000) -> pd.DataFrame:
    """A risk score for each area from the 100 m grid: the cells whose centre lies inside the area, their people, the people-weighted mean of the
    cell risk score (an area full of people in flooded cells scores high; an area of mostly dry cells scores low) and the highest cell score.
    `cells` has easting, northing (the south-west corner), people and risk_score. Returns (kind, area_id): grid_cells, risk_score, risk_score_max.
    A big grid is read in chunks of `chunk` cells so the points and the matches stay small."""
    cols = ["grid_cells", "grid_people", "score_x_people", "risk_score_max"]
    tree = shapely.STRtree(np.asarray(geoms, dtype=object))
    kinds_a, ids_a = np.asarray(kinds, dtype=object), np.asarray(area_ids, dtype=object)
    parts = []
    for i in range(0, len(cells), chunk):
        c = cells.iloc[i:i + chunk]
        x = c["easting"].to_numpy(dtype="float64") + 50.0
        y = c["northing"].to_numpy(dtype="float64") + 50.0
        pi, ai = tree.query(shapely.points(x, y), predicate="intersects")
        if not len(pi):
            continue
        people = pd.to_numeric(c["people"], errors="coerce").fillna(0.0).to_numpy()[pi]
        score = pd.to_numeric(c["risk_score"], errors="coerce").fillna(0.0).to_numpy()[pi]
        d = pd.DataFrame({"kind": kinds_a[ai], "area_id": ids_a[ai], "grid_cells": 1.0, "grid_people": people, "score_x_people": score * people, "risk_score_max": score})
        parts.append(d.groupby(["kind", "area_id"], sort=False).agg(grid_cells=("grid_cells", "sum"), grid_people=("grid_people", "sum"),
                                                                    score_x_people=("score_x_people", "sum"), risk_score_max=("risk_score_max", "max")))
    if not parts:
        return pd.DataFrame(columns=["grid_cells", "risk_score", "risk_score_max"], index=pd.MultiIndex.from_arrays([[], []], names=["kind", "area_id"]))
    t = pd.concat(parts).groupby(level=[0, 1]).agg({"grid_cells": "sum", "grid_people": "sum", "score_x_people": "sum", "risk_score_max": "max"})
    t["risk_score"] = (t["score_x_people"] / t["grid_people"].where(t["grid_people"] > 0)).round(2)
    t["risk_score_max"] = t["risk_score_max"].round(2)
    return t[["grid_cells", "risk_score", "risk_score_max"]]


def coverage_with_gap(cov_sum: pd.DataFrame) -> pd.DataFrame:
    """The summed coverage frame (index kind: 'all', 'flood_warning', 'flood_alert') as rows with the gap added: the people, and the people in the
    rivers and sea High or Medium band, that no area of the kind covers."""
    c = cov_sum.reset_index()
    allr = c[c["kind"] == "all"].iloc[0]
    c["people_not_in_area"] = np.where(c["kind"] == "all", 0.0, allr["people"] - c["people"])
    c["people_high_medium_not_in_area"] = np.where(c["kind"] == "all", 0.0, allr["people_rs_high_medium"] - c["people_rs_high_medium"])
    for col in BAND_PEOPLE:
        if col in c:
            c[f"{col}_not_in_area"] = np.where(c["kind"] == "all", 0.0, allr[col] - c[col])
    return c


def constituency_with_gap(pcon_sum: pd.DataFrame) -> pd.DataFrame:
    """Per constituency code: the summed columns with the High or Medium people that no warning (or alert) area covers."""
    c = pcon_sum.reset_index().rename(columns={"pcon": "constituency_code"})
    for short in ("warning", "alert"):
        c[f"people_high_medium_not_in_{short}_area"] = c["people_rs_high_medium"] - c[f"people_rs_high_medium_in_{short}_area"]
    for col in BAND_PEOPLE:
        for short in ("warning", "alert", "any"):
            if f"{col}_in_{short}_area" in c:
                c[f"{col}_not_in_{short}_area"] = c[col] - c[f"{col}_in_{short}_area"]
    if "people_rs_high_medium_in_any_area" in c:
        c["people_high_medium_not_in_any_area"] = c["people_rs_high_medium"] - c["people_rs_high_medium_in_any_area"]
    return c
