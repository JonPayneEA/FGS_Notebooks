# =============================================================================
# utils/nafra_clip.py
# Clip the Environment Agency flood risk band polygons (NaFRA2, Risk of Flooding from Rivers and Sea) to each flood warning or alert area,
# so the app can draw the real band polygons inside one area instead of a 100 m grid. Pure shapely, pandas and pyproj, so it is tested without
# Spark. The notebook (jobs/39_clip_nafra_to_areas) feeds it one 50 km tile of band polygons at a time.
#
#   candidate_areas   which areas could touch a batch of polygons (an STRtree over the area boxes)
#   clip_batch        the pieces of a batch of band polygons that fall inside each area: (area index, band rank, geometry)
#   merge_pieces      the pieces of one tile or many, joined per (area, band), repaired and lightly simplified
#   to_geojson_wgs84  a BNG geometry as GeoJSON text in longitude and latitude, at a fixed precision, for the app
#
# Bands overlap in the source where a higher band lies inside a lower one. They are kept as they are (not cut out of each other), so the app
# draws Very Low first and High last and the worst band shows on top. The simplification tolerance is in metres and is small beside the
# 10 m raster the grid is built from, so the drawn edge is as true as the grid's.
# =============================================================================

import numpy as np
import pandas as pd
import shapely
from shapely.strtree import STRtree

BAND_LABEL = {1: "Very Low", 2: "Low", 3: "Medium", 4: "High"}


def areas_signature(kinds, ids, geojsons):
    """
    A short fingerprint of the area set: kind, id and boundary of every area. The weekly run compares it with the one stored beside the last clip and skips the
    clip when the areas have not changed. Order does not matter, and a changed boundary or an added or removed area changes it.
    """
    import hashlib
    rows = sorted(f"{k}|{i}|{hashlib.sha1(str(g).encode()).hexdigest()}" for k, i, g in zip(kinds, ids, geojsons))
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()[:32]


def candidate_areas(area_geoms, batch_geoms):
    """For each batch polygon, the indexes of the areas whose bounding boxes touch it. Returns two arrays (batch index, area index), as STRtree.query does."""
    tree = STRtree(area_geoms)
    return tree.query(batch_geoms, predicate="intersects")


def clip_batch(batch_geoms, ranks, area_geoms):
    """
    The parts of band polygons that fall inside each area.

    Args:
        batch_geoms: shapely geometries (British National Grid), one per source polygon.
        ranks:       the band rank (1 to 4) of each; 0 or an unknown rank is skipped.
        area_geoms:  the area polygons (British National Grid), one per area.

    Returns a list of (area index, rank, clipped geometry). Invalid source polygons are repaired first, and only polygonal parts are kept.
    """
    batch_geoms = np.asarray(batch_geoms, dtype=object)
    ranks = np.asarray(ranks, dtype="int64")
    keep = np.array([g is not None and not g.is_empty and r in BAND_LABEL for g, r in zip(batch_geoms, ranks)], dtype=bool)
    if not keep.any() or not len(area_geoms):
        return []
    geoms, rk = batch_geoms[keep], ranks[keep]
    geoms = np.array([shapely.make_valid(g) if not g.is_valid else g for g in geoms], dtype=object)
    b_idx, a_idx = candidate_areas(area_geoms, geoms)
    out = []
    for b, a in zip(b_idx, a_idx):
        piece = shapely.intersection(geoms[b], area_geoms[a])
        piece = _polygonal(piece)
        if piece is not None:
            out.append((int(a), int(rk[b]), piece))
    return out


def _polygonal(g):
    """Only the polygon parts of a geometry (an intersection can leave lines and points on a shared edge); None when nothing is left."""
    if g is None or g.is_empty:
        return None
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    if g.geom_type == "GeometryCollection":
        parts = [p for p in g.geoms if p.geom_type in ("Polygon", "MultiPolygon") and not p.is_empty]
        return shapely.union_all(parts) if parts else None
    return None


def merge_pieces(pieces, tolerance_m=5.0, min_area_m2=25.0):
    """
    Join the pieces per (area index, band rank) into one geometry each, simplified.

    Args:
        pieces:       iterable of (area index, rank, geometry), from one or many tiles and batches.
        tolerance_m:  simplification tolerance in metres (topology kept, so a thin band does not vanish into a line).
        min_area_m2:  parts smaller than this are dropped; they are slivers from the clip, not flood extent.

    Returns {(area index, rank): geometry}.
    """
    grouped = {}
    for a, r, g in pieces:
        grouped.setdefault((a, r), []).append(g)
    out = {}
    for key, geoms in grouped.items():
        merged = shapely.union_all(geoms)
        merged = shapely.make_valid(merged) if not merged.is_valid else merged
        merged = _polygonal(merged)
        if merged is None:
            continue
        merged = merged.simplify(tolerance_m, preserve_topology=True)
        parts = [p for p in getattr(merged, "geoms", [merged]) if p.geom_type == "Polygon" and p.area >= min_area_m2]
        if parts:
            out[key] = shapely.MultiPolygon(parts) if len(parts) > 1 else parts[0]
    return out


def to_geojson_wgs84(geom, precision=5):
    """A British National Grid geometry as GeoJSON text in WGS84 (longitude, latitude), coordinates rounded to `precision` decimals (about 1 m at 5)."""
    from pyproj import Transformer
    tr = Transformer.from_crs(27700, 4326, always_xy=True)
    g = shapely.transform(geom, lambda c: np.column_stack(tr.transform(c[:, 0], c[:, 1])))
    try:
        return shapely.to_geojson(shapely.set_precision(g, 10 ** -precision))
    except Exception:
        # set_precision rebuilds the topology and GEOS refuses some very complex shapes ("unable to assign free hole to a shell"). Round the
        # coordinates instead: the drawn shape is the same to a metre, and a thin sliver that touches itself still fills correctly on a map.
        r = shapely.transform(g, lambda c: np.round(c, precision))
        return shapely.to_geojson(r)


def pieces_table(merged, areas, built_at, signature=None):
    """
    One row per (area, band) for the output table.

    Args:
        merged: {(area index, rank): BNG geometry} from merge_pieces.
        areas:  DataFrame with kind, area_id and area_m2 (the area's own size), in the order the indexes refer to.
    """
    rows = []
    for (a, r), g in sorted(merged.items()):
        area = areas.iloc[a]
        rows.append({
            "kind": area["kind"], "area_id": area["area_id"], "band_rank": int(r), "band": BAND_LABEL[int(r)],
            "geojson": to_geojson_wgs84(g), "band_area_m2": round(float(g.area), 1),
            "share_of_area": round(float(g.area) / float(area["area_m2"]), 4) if area["area_m2"] else None,
            "n_parts": len(getattr(g, "geoms", [g])), "built_at": built_at, "areas_signature": signature,
        })
    return pd.DataFrame(rows, columns=["kind", "area_id", "band_rank", "band", "geojson", "band_area_m2", "share_of_area", "n_parts", "built_at", "areas_signature"])
