# =============================================================================
# utils/hazard_raster.py
# Turn the Environment Agency flood polygons (NaFRA2 bands, Flood Zones 2 and 3) into 10 m rasters, one per 50 km tile, and
# read them back as (a) the band at any point and (b) the share of each 100 m cell in each band. Pure numpy and rasterio plus
# shapely, so it can be tested without Databricks.
#
# WHY A RASTER: a national point-in-polygon join over tens of millions of address points against these polygon layers is slow
# and heavy. Painting the polygons once onto a 10 m grid makes every later question a lookup, and the cell shares fall out of
# adding up 10 x 10 blocks. The cost is a position error of at most 7 m at a polygon edge, stated in the docs.
#
# WORST BAND WINS at a pixel where polygons overlap, which is the right rule for a point (a home is as at risk as its worst
# band) and is only applied at 10 m, never to a whole 100 m cell: cell shares count pixels, so one patch of surface water
# does not turn a cell High.
#
# TILES: the source folders are named by OS grid tile, for example RoFRS_SE50_v202606. Two letters name a 100 km square, then
# two digits: the first is the easting offset in tens of km (0 or 5), the second the northing offset. Each tile is 50 km.
#
#   tile_code / is_present_day   read a folder name; folders with Climate_Change in the name are the future scenario
#   tile_bounds / tile_code_at   (xmin, ymin, xmax, ymax) of a tile, and the tile containing each point
#   RasterAccumulator            paint polygons batch by batch (so a tile larger than memory still works), then finalize
#   sample_ranks                 the rank at points (0 outside the tile or outside any flood area)
#   cell_shares                  per 100 m cell, the share of its area in each band (cells with no band are left out)
#   save_raster / load_raster    compressed .npz with the bounds and resolution inside, so the file is self-describing
# =============================================================================

import re

import numpy as np
import pandas as pd
import shapely

OS_LETTERS = "ABCDEFGHJKLMNOPQRSTUVWXYZ"   # no I
TILE_M = 50_000
_TILE_RE = re.compile(r"_([A-Z]{2}\d{2})_v\d+")


def tile_code(name):
    """'RoFRS_SE50_v202606' -> 'SE50'. None if the name has no tile."""
    m = _TILE_RE.search(str(name))
    return m.group(1) if m else None


def is_present_day(name) -> bool:
    return "climate_change" not in str(name).lower()


def tile_bounds(code):
    """Bounds of a 50 km tile such as 'NT50': (xmin, ymin, xmax, ymax). The first digit is the easting offset, the second the
    northing offset, each in tens of km."""
    code = str(code).upper()
    if not re.fullmatch(r"[A-HJ-Z]{2}\d{2}", code):
        raise ValueError(f"not a tile code: {code!r}")
    big, small = OS_LETTERS.index(code[0]), OS_LETTERS.index(code[1])
    x0 = (big % 5 - 2) * 500_000 + (small % 5) * 100_000
    y0 = (3 - big // 5) * 500_000 + (4 - small // 5) * 100_000
    x0 += int(code[2]) * 10_000
    y0 += int(code[3]) * 10_000
    return float(x0), float(y0), float(x0 + TILE_M), float(y0 + TILE_M)


def tile_code_at(easting, northing):
    """The 50 km tile code containing each point (the inverse of tile_bounds). Arrays in, an array of strings out; points outside the
    lettered grid give an empty string."""
    e, n = np.asarray(easting, dtype="float64"), np.asarray(northing, dtype="float64")
    big_col = np.floor(e / 500_000).astype("int64") + 2
    big_row = 3 - np.floor(n / 500_000).astype("int64")
    e_in, n_in = np.mod(e, 500_000), np.mod(n, 500_000)
    small_col = np.floor(e_in / 100_000).astype("int64")
    small_row = 4 - np.floor(n_in / 100_000).astype("int64")
    d1 = (np.floor(np.mod(e, 100_000) / 50_000).astype("int64")) * 5
    d2 = (np.floor(np.mod(n, 100_000) / 50_000).astype("int64")) * 5
    ok = (big_col >= 0) & (big_col < 5) & (big_row >= 0) & (big_row < 5)
    letters = np.array(list(OS_LETTERS))
    big = np.where(ok, big_row * 5 + big_col, 0)
    small = np.where(ok, small_row * 5 + small_col, 0)
    out = np.char.add(np.char.add(letters[big], letters[small]), np.char.add(d1.astype(str), d2.astype(str)))
    return np.where(ok, out, "")


def _shape(bounds, res):
    xmin, ymin, xmax, ymax = bounds
    return int(round((ymax - ymin) / res)), int(round((xmax - xmin) / res))


class RasterAccumulator:
    """Paint polygons onto a raster for one tile. One mask per rank, so polygons can arrive in any order and in batches, and the
    worst (highest) rank wins at a pixel when the masks are combined."""

    def __init__(self, bounds, res=10, ranks=(1, 2, 3, 4)):
        from rasterio.transform import from_origin
        self.bounds, self.res, self.ranks = tuple(bounds), res, tuple(ranks)
        self.shape = _shape(self.bounds, res)
        self.transform = from_origin(self.bounds[0], self.bounds[3], res, res)
        self.masks = {r: np.zeros(self.shape, dtype="uint8") for r in self.ranks}
        self.n_polygons = 0

    def add(self, wkb_values, rank_values):
        """Paint a batch: geometries as WKB (bytes) and a rank for each. Rank 0 or an unknown rank is skipped."""
        from rasterio.features import rasterize
        geoms = shapely.from_wkb(np.asarray(list(wkb_values), dtype=object))
        ranks = np.asarray(list(rank_values), dtype="int64")
        for r in self.ranks:
            sel = [g for g, k in zip(geoms, ranks) if k == r and g is not None and not g.is_empty]
            if not sel:
                continue
            sel = [shapely.make_valid(g) if not g.is_valid else g for g in sel]
            rasterize([(g, 1) for g in sel], out=self.masks[r], transform=self.transform, all_touched=False)
            self.n_polygons += len(sel)

    def finalize(self):
        """One uint8 array: 0 for no band, otherwise the highest rank painted at that pixel."""
        out = np.zeros(self.shape, dtype="uint8")
        for r in sorted(self.ranks):
            out[self.masks[r] > 0] = r
        return out


def sample_ranks(arr, bounds, res, easting, northing):
    """The rank at each point. 0 for a point outside the tile or outside every flood area."""
    e, n = np.asarray(easting, dtype="float64"), np.asarray(northing, dtype="float64")
    col = np.floor((e - bounds[0]) / res).astype("int64")
    row = np.floor((bounds[3] - n) / res).astype("int64")
    ok = (col >= 0) & (col < arr.shape[1]) & (row >= 0) & (row < arr.shape[0])
    out = np.zeros(len(e), dtype="uint8")
    out[ok] = arr[row[ok], col[ok]]
    return out


def cell_shares(arr, bounds, res, labels, cell=100) -> pd.DataFrame:
    """Per 100 m cell and band, the share of the cell's pixels in that band. `labels` maps rank to a name, for example
    {1: "Very Low", 2: "Low", 3: "Medium", 4: "High"}. Long format: cell_key, band, share. Cells with no band are omitted,
    so the result is sparse. The tile bounds must sit on the cell grid, which 50 km tiles do."""
    if cell % res:
        raise ValueError("the cell size must be a whole number of pixels")
    b = cell // res
    ny, nx = arr.shape
    if ny % b or nx % b:
        raise ValueError("the raster does not divide into whole cells")
    blocks = arr.reshape(ny // b, b, nx // b, b)
    xmin, _, _, ymax = bounds
    frames = []
    for rank, label in labels.items():
        counts = (blocks == rank).sum(axis=(1, 3))
        rows, cols = np.nonzero(counts)
        if not len(rows):
            continue
        # row 0 is the northern edge; a cell's south-west corner is its row's lower edge
        east = xmin + cols * cell
        north = ymax - (rows + 1) * cell
        frames.append(pd.DataFrame({
            "cell_key": (north // cell).astype("int64") * 10_000 + (east // cell).astype("int64"),
            "band": label,
            "share": counts[rows, cols] / float(b * b),
        }))
    if not frames:
        return pd.DataFrame({"cell_key": np.array([], dtype="int64"), "band": [], "share": np.array([], dtype="float64")})
    return pd.concat(frames, ignore_index=True)


def save_raster(path, arr, bounds, res):
    np.savez_compressed(path, arr=arr, bounds=np.asarray(bounds, dtype="float64"), res=np.asarray(res))


def load_raster(path):
    """(arr, bounds, res) from a file written by save_raster."""
    with np.load(path) as z:
        return z["arr"], tuple(float(v) for v in z["bounds"]), float(z["res"])


def unit_bounds(code):
    """Bounds (xmin, ymin, xmax, ymax) of a source unit: a 50 km tile such as 'SE50', or a whole 100 km square such as 'SE'."""
    code = str(code).upper()
    if len(code) == 2:
        x0, y0, _, _ = tile_bounds(code + "00")
        return x0, y0, x0 + 2 * TILE_M, y0 + 2 * TILE_M
    return tile_bounds(code)


def find_band_files(ls, root, file_start="RoFRS_4band", max_depth=3):
    """
    {unit code: band file path} for the present-day band files under `root`, and a list of messages about anything skipped. A unit is a 100 km square
    ('SE') or a 50 km tile ('SE50'), whichever the source is split into; unit_bounds() gives either one's bounds.

    The source arrives in more than one layout, so the search goes down to `max_depth` folders instead of assuming one:
      root/SE/RoFRS_4band.parquet                               one band file per 100 km square folder (the layout seen on the platform)
      root/SE/RoFRS_SE50_v202606/RoFRS_4band_....parquet        a folder per tile inside the square folder
      root/RoFRS_SE50_v202606/RoFRS_4band_....parquet           tile folders directly under the root
      root/SE/RoFRS_4band_SE50_v202606.parquet                  tile named band files in the square folder
    `ls(path)` returns [(name, path)] for the entries of a folder (folders end in "/"); in a notebook it wraps dbutils.fs.ls, so this stays testable.
    A file counts when its name starts with `file_start` and is not a depth file, so RoFRS_4band_0_2m_depth.parquet and RoFRS_CC01_4band.parquet (climate
    change) are never taken. A unit with more than one candidate is skipped and reported, never guessed.
    """
    found, notes = {}, []

    def band_file(name):
        return name.endswith(".parquet") and name.startswith(file_start) and "depth" not in name

    def walk(path, level, square=None):
        for name, child in ls(path):
            if not is_present_day(name):
                continue
            if name.endswith("/"):
                if tile_code(name):
                    files = [(n, p) for n, p in ls(child) if band_file(n)]
                    if len(files) == 1:
                        found.setdefault(tile_code(name), []).append(files[0][1])
                    else:
                        notes.append(f"{name}: expected one band file, found {[n for n, _ in files] or 'none'}. Skipped.")
                elif level < max_depth:
                    walk(child, level + 1, name[:-1] if re.fullmatch(r"[A-HJ-Z]{2}/", name) else square)
            elif band_file(name):
                unit = tile_code(name) or square
                if unit:
                    found.setdefault(unit, []).append(child)

    walk(root, 1)
    out = {}
    for unit, paths in found.items():
        if len(paths) == 1:
            out[unit] = paths[0]
        else:
            notes.append(f"{unit}: {len(paths)} band files found. Skipped.")
    return dict(sorted(out.items())), notes


def tile_masks(wkb_values, bounds_by_tile):
    """
    For a batch of polygons (WKB), which of them touch each tile: {tile: boolean array}. Used when one source file covers several tiles (a 100 km square file
    covers four 50 km tiles), so the file is read once and each polygon is painted only into the tiles it touches. A missing geometry touches none.
    """
    geoms = shapely.from_wkb(np.asarray(list(wkb_values), dtype=object))
    b = shapely.bounds(geoms)                      # NaN rows for a missing or empty geometry, which no comparison below accepts
    out = {}
    for tile, (xmin, ymin, xmax, ymax) in bounds_by_tile.items():
        out[tile] = (b[:, 2] >= xmin) & (b[:, 0] <= xmax) & (b[:, 3] >= ymin) & (b[:, 1] <= ymax)
    return out


def square_tiles(code):
    """The four 50 km tile codes of a 100 km square ('SE' -> SE00, SE05, SE50, SE55); a tile code is returned as it is."""
    code = str(code).upper()
    return [f"{code}{a}{b}" for a in "05" for b in "05"] if len(code) == 2 else [code]
