# =============================================================================
# utils/rain_maps.py
# The small rain maps jobs 47 and 48 keep for the app: one grid of mm for each step of a forecast run, or each hour that has passed. Plain functions with no Spark,
# so the tests can run them.
#
#   box, centres        the grid that covers the catchments, and the middle of each of its cells
#   pack, unpack        a grid as one short piece of text, and back
#   blend               what fell in each cell: the gauges where they are near, the radar where they are not
#
# GRID     Square, on the British National Grid, CELL_KM to a cell, rows from the north and columns from the west. Both jobs work it out from the same catchments, so
#          their maps lie on top of each other. Each row of a table carries its own grid: it moves if job 46 is run again for more catchments.
# TEXT     Hundredths of a mm as 16-bit whole numbers, low byte first, squeezed with zlib and written as base64. NO_DATA marks a cell with no figure, never dry.
# LIMITS   A picture of where the rain was. The figures to quote are the catchment averages in the other tables of these jobs.
# =============================================================================

import base64
import zlib

import numpy as np

CELL_KM = 2
NO_DATA = 65535
GAUGE_KM = (8.0, 16.0)       # the gauges alone up to the first distance, the radar alone past the second, a mix between, so no edge shows. 12 km is the catchments' rule
FAR_KM = 25.0                # with no radar, a cell further than this from every gauge that reported has no figure


def box(x, y):
    """(west, south, cells across, cells up) in km, round points in km: the square the app draws, which is 8 per cent wider than the catchments, and a little over."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    half = max(np.ptp(x), np.ptp(y)) * 0.54 + 3
    west, south = (int(np.floor((v.min() + v.max() - 2 * half) / 2 / CELL_KM) * CELL_KM) for v in (x, y))
    n = int(np.ceil((2 * half + CELL_KM) / CELL_KM))
    return west, south, n, n


def centres(grid):
    """The middle of every cell in km, one row each: the top row first, from west to east."""
    west, south, across, up = grid
    row, col = np.divmod(np.arange(across * up), across)
    return np.column_stack([west + (col + 0.5) * CELL_KM, south + (up - row - 0.5) * CELL_KM])


def pack(mm):
    v = np.asarray(mm, float).ravel()
    have = np.isfinite(v)
    n = np.where(have, np.clip(np.rint(np.where(have, v, 0) * 100), 0, NO_DATA - 1), NO_DATA).astype("<u2")
    return base64.b64encode(zlib.compress(n.tobytes(), 9)).decode("ascii")


def unpack(text):
    n = np.frombuffer(zlib.decompress(base64.b64decode(text)), "<u2").astype(float)
    return np.where(n == NO_DATA, np.nan, n / 100)


def blend(gauge_mm, km, radar_mm=None):
    """mm in each cell. gauge_mm and km are from catchment_rain.nearest_gauges, radar_mm is the radar scaled to the gauges, or None."""
    g, km = np.asarray(gauge_mm, float), np.asarray(km, float)
    alone = np.where(km <= FAR_KM, g, np.nan)
    if radar_mm is None:
        return alone
    r = np.asarray(radar_mm, float)
    share = np.where(np.isfinite(g), np.clip((GAUGE_KM[1] - km) / (GAUGE_KM[1] - GAUGE_KM[0]), 0, 1), 0)
    mixed = np.where(share == 1, g, np.where(share == 0, r, share * np.nan_to_num(g) + (1 - share) * r))
    return np.where(np.isfinite(mixed), mixed, alone)
