# =============================================================================
# utils/catchments.py
# The land draining to each river gauge, traced from the Environment Agency's lidar flow lines and watershed pieces. Plain functions with no Spark, so the
# tests can run them. Jobs 46, 47 and 48 call them.
#
#   features_of                  rows of the EA flow line or watershed file as features, checked
#   fetch_layer                  the same from the open EA map service, for tracing away from Databricks. No job uses it
#   FlowNet                      the flow lines as a network: what runs into what
#   FlowNet.snap                 the line a gauge sits on
#   FlowNet.upstream             every line above it
#   FlowNet.next_gauge           the first gauge downstream, and how far
#   outline                      the watershed pieces those lines cross, joined
#   judge                        checked, unchecked, doubtful or none, and why
#   build_catchments             all of the above for a list of gauges
#   radar_weights, ukv_weights   the share of a catchment in each cell of a rain grid
#   Weights                      the average over each catchment of the values in those cells
#
# ALL COORDINATES are British National Grid metres.
# LIMITS  The lines follow the shape of the ground. A culvert, an embankment, a reservoir transfer or a missing line sends water somewhere the lines do not know
#         about, so an outline is only as good as its check against the published catchment area. The land is the surface catchment: groundwater can differ.
# =============================================================================

import collections
import math
import re

import numpy as np
import shapely
from shapely.geometry import MultiPolygon, Point, Polygon, shape
from shapely.strtree import STRtree

RULE = dict(snap_m=160.0,          # a gauge is matched to a line within this distance
            min_line_m2=250_000,   # flow lines draining less than this are not read
            bridge_m=15.0,         # a break in the lines up to this wide can be bridged
            min_km2=5.0,           # a smaller catchment is not used: it is about one cell of the 2 km forecast
            piece_share=0.5,       # a watershed piece counts when at least this share of its line length is upstream
            agree=0.10)            # two areas agree when they are within this of each other


# ---- reading the lines and the pieces -------------------------------------------------------------------------------------------

def features_of(table, areas, what):
    """
    [(geometry, properties)] from a frame with `geometry` as WKB and `mancatch`, in an order that does not depend on how the file was read. Raises, naming `what`,
    when a management catchment in `areas` has no rows, a shape is missing, or the coordinates are not British National Grid metres.
    """
    count = table["mancatch"].value_counts()
    none = [a for a in areas if not count.get(a)]
    if none:
        raise RuntimeError(f"The {what} file has nothing for {', '.join(none)}")
    if table["geometry"].isna().any():
        raise RuntimeError(f"{int(table['geometry'].isna().sum())} rows of the {what} file have no shape")
    raw = [bytes(b) for b in table["geometry"]]
    shapes = shapely.force_2d(shapely.from_wkb(np.array(raw, dtype=object)))
    if shapely.is_empty(shapes).any():
        raise RuntimeError(f"{int(shapely.is_empty(shapes).sum())} shapes in the {what} file are empty")
    west, south, east, north = shapely.total_bounds(shapes)
    if not (1_000 < west <= east < 700_000 and 1_000 < south <= north < 1_300_000):      # degrees would be under 100
        raise RuntimeError(f"The {what} file is not in British National Grid metres: it runs from {west:.6g}, {south:.6g} to {east:.6g}, {north:.6g}")
    fields = [c for c in table.columns if c not in ("geometry", "mancatch")]
    values = [[None if v is None or v != v else v for v in table[c].tolist()] for c in fields]
    order = sorted(range(len(raw)), key=lambda i: raw[i])
    return [(shapes[i], {c: v[i] for c, v in zip(fields, values)}) for i in order]


def fetch_layer(url, layer, cql, fields, get, timeout=180):
    """The features of one layer as [(geometry, properties)]. Raises if the service returns an error page, no features, or fewer than it says it has."""
    r = get(url, params={"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": layer, "srsName": "EPSG:27700", "outputFormat": "application/json",
                         "propertyName": fields, "cql_filter": cql, "count": "500000"}, timeout=timeout, attempts=4, backoff=5)
    if r.status_code != 200 or b"ExceptionReport" in r.content[:1000]:
        raise RuntimeError(f"The map service refused {layer} where {cql}: HTTP {r.status_code} {r.text[:300]}")
    d = r.json()
    if not d["features"] or len(d["features"]) < int(d.get("numberMatched") or 0):
        raise RuntimeError(f"The map service sent {len(d['features'])} of {d.get('numberMatched')} features of {layer} where {cql}")
    return [(shape(f["geometry"]), f["properties"]) for f in d["features"] if f.get("geometry")]


# ---- the network ----------------------------------------------------------------------------------------------------------------

def _end(c):
    return math.floor(c[0]), math.floor(c[1])       # the points sit on half metres, so rounding down keeps two copies of one point together


def river_word(river):
    """The telling part of a river's name: 'River Eamont' gives 'eamont', "St John's Beck" gives "st john's"."""
    word = re.sub(r"\b(river|beck|burn|brook|stream|water|the)\b", " ", str(river or "").lower())
    return " ".join(word.split())


class FlowNet:
    """
    Flow lines drawn downhill, each with the area draining to it in m2 (maxflowacc). Two lines join where one ends and the other begins, to the metre.
    The published lines have breaks of about 10 m, the River Irthing's among them. A line that ends at nothing is joined to one that begins within bridge_m when
    that one drains at least as much land and its own feeders do not account for it. `bridges` lists them.
    """

    def __init__(self, features):
        self.lines, self.acc, self.names, seen = [], [], [], set()
        for g, p in features:
            for part in (g.geoms if g.geom_type == "MultiLineString" else [g]):
                if part.is_empty or part.wkb in seen:     # a line on the edge of two management catchments can come twice
                    continue
                seen.add(part.wkb)
                self.lines.append(part)
                self.acc.append(float(p.get("maxflowacc") or 0))
                self.names.append(str(p.get("wbname") or "").lower())      # the water body the line lies in, which often carries the river's name
        self.start, self.stop = collections.defaultdict(list), collections.defaultdict(list)
        for i, l in enumerate(self.lines):
            self.start[_end(l.coords[0])].append(i)
            self.stop[_end(l.coords[-1])].append(i)
        self.tree = STRtree(self.lines)
        self.bridges = self._bridge()

    def _bridge(self):
        found, heads = {}, STRtree([Point(l.coords[0]) for l in self.lines])
        for i, l in enumerate(self.lines):
            if self.start.get(_end(l.coords[-1])):
                continue
            p, best = Point(l.coords[-1]), None
            for j in heads.query(p.buffer(RULE["bridge_m"])):
                j = int(j)
                gap = p.distance(Point(self.lines[j].coords[0]))
                fed = sum(self.acc[k] for k in self.stop.get(_end(self.lines[j].coords[0]), ()))
                if j != i and gap <= RULE["bridge_m"] and self.acc[j] >= self.acc[i] and self.acc[j] - fed >= 0.9 * self.acc[i] and (best is None or gap < best[0]):
                    best = gap, j
            if best:
                found[i] = best[1]
        for i, j in found.items():       # after the search, so one bridge cannot hide the need for another
            self.stop[_end(self.lines[j].coords[0])].append(i)
            self.start[_end(self.lines[i].coords[-1])].append(j)
        return found

    def snap(self, x, y, published_km2=None, river=None):
        """
        (line, metres away, doubt), or None with no line near. Near a confluence more than one river is within reach. The published area settles it where there is
        one, then the river's name, then the line draining the most land. `doubt` is the area in km2 of a second river that could be the right one, else None.
        """
        p, reach = Point(x, y), RULE["snap_m"]
        near = [int(i) for i in self.tree.query(p.buffer(reach)) if self.lines[int(i)].distance(p) <= reach]
        if not near:
            return None
        doubt = None
        if published_km2:
            best = min(near, key=lambda i: abs(math.log(max(self.acc[i], 1) / (published_km2 * 1e6))))
        else:
            word = river_word(river)
            named = [i for i in near if word and re.search(rf"\b{re.escape(word)}\b", self.names[i])]
            best = max(named or near, key=lambda i: self.acc[i])
            if not named:
                other = [self.acc[i] for i in near if RULE["min_km2"] * 1e6 <= self.acc[i] < 0.7 * self.acc[best]]
                doubt = max(other) / 1e6 if other else None
        return best, float(self.lines[best].distance(p)), doubt

    def upstream(self, line):
        found, todo = {line}, [line]
        while todo:
            for j in self.stop.get(_end(self.lines[todo.pop()].coords[0]), ()):
                if j not in found:
                    found.add(j)
                    todo.append(j)
        return found

    def below(self, line):
        """The line this one runs into: the biggest, where it splits."""
        after = [j for j in self.start.get(_end(self.lines[line].coords[-1]), ()) if j != line]
        return max(after, key=lambda j: self.acc[j]) if after else None

    def next_gauge(self, line, at):
        """(gauge, km along the river) for the first line downstream with a gauge on it. `at` is {line: gauge}. (None, None) where there is none."""
        i, seen, metres = line, {line}, 0.0
        while True:
            i = self.below(i)
            if i is None or i in seen:
                return None, None
            seen.add(i)
            metres += self.lines[i].length
            if i in at:
                return at[i], round(metres / 1000, 1)


# ---- the outline ----------------------------------------------------------------------------------------------------------------

class Pieces:
    """The watershed pieces, with the length of flow line each one holds."""

    def __init__(self, features, net):
        self.shapes, seen = [], set()
        for g, _ in features:
            g = g if g.is_valid else shapely.make_valid(g)
            if g.is_empty or g.wkb in seen:
                continue
            seen.add(g.wkb)
            self.shapes.append(g)
        pairs = STRtree(self.shapes).query(np.array(net.lines, dtype=object), predicate="intersects")
        length = shapely.length(shapely.intersection(np.array(net.lines, dtype=object)[pairs[0]], np.array(self.shapes, dtype=object)[pairs[1]]))
        self.by_line = collections.defaultdict(list)
        self.total = np.zeros(len(self.shapes))
        for i, j, m in zip(pairs[0], pairs[1], length):
            self.by_line[int(i)].append((int(j), float(m)))
            self.total[j] += m


def outline(lines, pieces):
    """The pieces that lie mostly upstream, joined, with holes filled. None if there are none."""
    inside = collections.Counter()
    for i in lines:
        for j, m in pieces.by_line.get(i, ()):
            inside[j] += m
    use = [j for j, m in inside.items() if pieces.total[j] > 0 and m / pieces.total[j] >= RULE["piece_share"]]
    if not use:
        return None
    joined = shapely.union_all([pieces.shapes[j] for j in use])
    parts = [p for p in (joined.geoms if hasattr(joined, "geoms") else [joined]) if p.geom_type == "Polygon"]
    if not parts:
        return None
    return Polygon(max(parts, key=lambda p: p.area).exterior)


def close(a, b):
    return abs(a / b - 1) <= RULE["agree"]


def judge(km2, line_km2, published_km2, doubt):
    """(quality, reason). checked: agrees with the published area. unchecked: nothing published to check it against. doubtful: something disagrees."""
    if published_km2:
        if close(km2, published_km2):
            return "checked", f"Within {RULE['agree']:.0%} of the published {published_km2:g} km2"
        return "doubtful", f"The outline is {km2:.0f} km2 and the published area is {published_km2:g} km2"
    if not close(km2, line_km2):
        return "doubtful", f"The outline is {km2:.0f} km2 and the flow line drains {line_km2:.0f} km2"
    if doubt:
        return "doubtful", f"Two rivers are within {RULE['snap_m']:.0f} m of the gauge, draining {line_km2:.0f} and {doubt:.0f} km2"
    return "unchecked", "No published area to check it against"


def build_catchments(gauges, net, pieces):
    """
    One dict per gauge. gauges: dicts with station_reference, easting, northing, river_name and published_km2 (None where there is none). `shape` is the outline, or
    None with quality 'none' and the reason. A catchment under min_km2 is left out: it is about one cell of the 2 km forecast.
    """
    rows, at = [], {}
    for g in gauges:
        row = {**g, "line_m": None, "line_km2": None, "km2": None, "shape": None, "quality": "none", "reason": f"No flow line within {RULE['snap_m']:.0f} m", "line": None}
        rows.append(row)
        hit = net.snap(g["easting"], g["northing"], g.get("published_km2"), g.get("river_name"))
        if hit is None:
            continue
        line, metres, doubt = hit
        row.update(line=line, line_m=round(metres), line_km2=round(net.acc[line] / 1e6, 1))
        at.setdefault(line, g["station_reference"])
        if row["line_km2"] < RULE["min_km2"]:
            row["reason"] = f"Drains {row['line_km2']:g} km2, too small for the rain grids"
            continue
        s = outline(net.upstream(line), pieces)
        if s is None:
            row["reason"] = "No watershed piece lies mostly upstream"
            continue
        row.update(shape=s, km2=round(s.area / 1e6, 1))
        row["quality"], row["reason"] = judge(row["km2"], row["line_km2"], g.get("published_km2"), doubt)
    for row in rows:
        row["downstream_reference"], row["downstream_km"] = net.next_gauge(row["line"], at) if row["line"] is not None else (None, None)
    return rows


# ---- the rain grids -------------------------------------------------------------------------------------------------------------

def _points(s, step=250.0):
    """Points every `step` metres inside the outline, each standing for the same area."""
    a, b, c, d = s.bounds
    x, y = np.meshgrid(np.arange(math.floor(a / step) * step + step / 2, c, step), np.arange(math.floor(b / step) * step + step / 2, d, step))
    inside = shapely.contains_xy(s, x, y)
    return x[inside], y[inside]


def _shares(cells):
    cell, n = np.unique(cells, return_counts=True)
    return {int(c): float(k) / len(cells) for c, k in zip(cell, n)}


def radar_weights(s):
    """{cell: share} on the 1 km radar crop of utils/radar.py, where cell is row * NC + column."""
    from utils import radar
    x, y = _points(s)
    row, col = np.floor(radar.Y1 - y / 1000).astype(int), np.floor(x / 1000 - radar.X0).astype(int)
    if row.min() < 0 or col.min() < 0 or row.max() >= radar.NR or col.max() >= radar.NC:
        raise ValueError("The catchment reaches past the edge of the radar crop")
    return _shares(row * radar.NC + col)


def ukv_weights(s):
    """{cell: share} on the 2 km forecast grid of utils/ukv.py, where cell is row * NX + column."""
    from utils import ukv
    return _shares(ukv.cell_of(*_points(s)))


class Weights:
    """The average over each catchment. cells: a frame with station_reference, cell and weight for ONE grid, the weights of a catchment adding up to 1."""

    def __init__(self, cells):
        self.codes = sorted(cells["station_reference"].unique())
        self.cells = np.sort(cells["cell"].unique())
        self.matrix = np.zeros((len(self.codes), len(self.cells)))
        self.matrix[np.searchsorted(self.codes, cells["station_reference"]), np.searchsorted(self.cells, cells["cell"])] = cells["weight"]
        if not np.allclose(self.matrix.sum(1), 1, atol=1e-6):
            raise ValueError("The weights of a catchment do not add up to 1: run job 46 again")

    def mean(self, values, most_missing=0.2):
        """values in the order of self.cells, NaN where there is no data. A catchment with more than most_missing of its area without data gives NaN."""
        values = np.asarray(values, float)
        have = np.isfinite(values)
        share = self.matrix @ have
        out = np.full(len(self.codes), np.nan)
        enough = share >= 1 - most_missing
        out[enough] = (self.matrix @ np.where(have, values, 0))[enough] / share[enough]
        return out
