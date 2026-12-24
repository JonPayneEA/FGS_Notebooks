# =============================================================================
# utils/radar.py
# Intense rain from the Met Office radar: find the cells in each 15-minute picture, group them into clusters and follow each cluster from picture to picture.
# Plain functions with no Spark, so the tests can run them. Job 45 calls them.
#
#   list_pictures, fetch_rates      the pictures the open bucket holds, and one picture as mm/h on the crop below
#   find_cells, group_cells         the rule for an intense cell, and cells near each other as one cluster
#   steering                        how far the rain moved between pictures, used to match clusters
#   analyse_picture                 the clusters of one picture, carrying on from those of the picture before
#   pattern                         staying put, passing over again, or moving through
#   to_row, from_row                a cluster as a table row, and back
#   cells_touched, areas_under      target areas on the 1 km grid, and those under a cluster
#   encode_png, pack, unpack        a picture for the app, and the rates themselves for the next run
#
# GRID   1 km cells on the British National Grid, cropped to X0..X0+NC km east and Y1-NR..Y1 km north. Row 0 is the northern edge.
# RATES  Every total counts a rate above `cap` as `cap`: hail makes radar read far too high. A cell with no radar data counts as dry in the totals, so the
#        share of England without data is saved with each picture.
# TIMES  All UTC.
#
# LIMITS Radar shows intense rain, not its cause. Pictures are 15 minutes apart, so a short burst can fall between two. In the storms of 2 June 2026 radar read well
#        above the rain gauges; on 24 October 2026 it read below them in Cumbria. Nothing here corrects for that and nothing here is a forecast.
# =============================================================================

import base64
import io
import json
import re
import time
import zlib
from datetime import datetime, timedelta

import numpy as np

X0, Y1, NC, NR = -150, 760, 980, 820          # the crop: km east of its left edge, km north of its top edge, columns, rows
FULL_X0, FULL_Y1, FULL_SHAPE = -405, 1550, (2175, 1725)   # the whole Met Office composite
STEP = timedelta(minutes=15)
MAX_GAP = timedelta(minutes=30)               # a longer gap between pictures and no cluster is carried across it
WINDOW_3H, WINDOW_6H = timedelta(hours=3), timedelta(hours=6)
HEADINGS = ["north", "north east", "east", "south east", "south", "south west", "west", "north west"]

RULE = dict(rate=10.0,          # mm/h: a cell is at least this heavy everywhere
            ratio=3.0,          # and this many times the mean of the square around it
            square=23,          # km, the side of that square
            min_km2=4,          # and at least this big
            join_km=15.0,       # cells closer than this are one cluster
            gate_km=12.0,       # a cluster is matched to one within this distance in the picture before
            cap=100.0,          # mm/h: a higher rate counts as this in the totals
            edge_km=4.0)        # the outline is drawn this far beyond each cell


# ---- the pictures ------------------------------------------------------------------------------------------------------------

_KEY = re.compile(r"radar/\d{4}/\d{2}/\d{2}/(\d{12})_ODIM_ng_radar_rainrate_composite_1km_UK\.h5$")


def _get(url, params=None, tries=3, timeout=60):
    import requests
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            if r.status_code < 500:
                r.raise_for_status()
                return r.content
            error = requests.HTTPError(f"HTTP {r.status_code} from {r.url}")
        except (requests.ConnectionError, requests.Timeout) as e:
            error = e
        if i < tries - 1:
            time.sleep(2 * (i + 1))
    raise error


def parse_listing(xml):
    """{picture time: key} from one bucket listing. Only quarter hours: anything finer would break the totals, which count each picture as 15 minutes."""
    out = {}
    for key in re.findall(r"<Key>(.*?)</Key>", xml):
        hit = _KEY.search(key)
        if hit:
            t = datetime.strptime(hit.group(1), "%Y%m%d%H%M")
            if t.minute % 15 == 0:
                out[t] = key
    return out


def list_pictures(bucket_url, start, end):
    """{picture time: key} for the pictures from start to end, both included."""
    out, day = {}, start.date()
    while day <= end.date():
        xml = _get(bucket_url, {"list-type": "2", "prefix": f"radar/{day:%Y/%m/%d}/"}).decode()
        if "<IsTruncated>true" in xml:
            raise ValueError(f"The bucket listing for {day} is longer than one page, which 15-minute pictures never are")
        out.update(parse_listing(xml))
        day += timedelta(days=1)
    return {t: k for t, k in sorted(out.items()) if start <= t <= end}


def read_rates(content):
    """mm/h on the crop from the bytes of one ODIM file: 0 is dry, NaN is no radar data. Raises if the grid is not the one expected."""
    import h5py
    with h5py.File(io.BytesIO(content), "r") as f:
        where, what, data = f["where"].attrs, f["dataset1/data1/what"].attrs, f["dataset1/data1/data"]
        if data.shape != FULL_SHAPE or float(where["xscale"]) != 1000 or float(where["yscale"]) != 1000:
            raise ValueError(f"The radar grid has changed: {data.shape} cells")
        if round(float(where["UL_lon"]), 2) != -17.97 or round(float(where["UL_lat"]), 2) != 62.92:
            raise ValueError("The radar grid has moved: its top left corner is not where it was")
        r0, c0 = FULL_Y1 - Y1, X0 - FULL_X0
        raw = data[r0:r0 + NR, c0:c0 + NC].astype("float32")
        rates = raw * float(what["gain"]) + float(what["offset"])
        rates[raw == float(what["nodata"])] = np.nan
    return np.where(rates < 0, np.nan, rates).astype("float32")


def fetch_rates(bucket_url, key):
    return read_rates(_get(bucket_url.rstrip("/") + "/" + key))


def pack(rates):
    """The rates as compressed bytes, for the next run to read back (half precision: about 0.05 per cent)."""
    return zlib.compress(np.asarray(rates, "float16").tobytes(), 6)


def unpack(blob):
    return np.frombuffer(zlib.decompress(bytes(blob)), "float16").reshape(NR, NC).astype("float32")


def encode_png(rates):
    """
    The picture for the app, as base64 text: an 8-bit grey PNG holding a code, not a colour. 0 is under 0.1 mm/h, 255 is no radar data, and a code c from 1 to 60
    is 0.1 * 2 ** ((c - 1) / 4) mm/h.
    """
    from PIL import Image
    d = np.nan_to_num(rates, nan=0.0)
    code = np.where(d < 0.1, 0, np.clip(1 + np.round(4 * np.log2(np.clip(d, 0.1, None) / 0.1)), 1, 60))
    b = io.BytesIO()
    Image.fromarray(np.where(np.isnan(rates), 255, code).astype("uint8")).save(b, "PNG", optimize=True)
    return base64.b64encode(b.getvalue()).decode()


# ---- cells and clusters ------------------------------------------------------------------------------------------------------

def find_cells(rates, near_england, rule=RULE):
    """The intense cells of one picture as [x km, y km, peak mm/h, km2], from the heaviest down."""
    from scipy import ndimage
    d = np.nan_to_num(rates, nan=0.0)
    around = np.maximum(ndimage.uniform_filter(d.astype("float64"), rule["square"]), 1.0)
    core = (d >= rule["rate"]) & (d >= rule["ratio"] * around) & near_england
    label, _ = ndimage.label(core, np.ones((3, 3)))
    out = []
    for i, s in enumerate(ndimage.find_objects(label), 1):
        m = label[s] == i
        if m.sum() >= rule["min_km2"]:
            r, c = ndimage.center_of_mass(d[s] * m)
            out.append([round(float(X0 + 0.5 + s[1].start + c), 1), round(float(Y1 - 0.5 - s[0].start - r), 1), round(float(d[s][m].max()), 1), int(m.sum())])
    return sorted(out, key=lambda q: -q[2])


def group_cells(cells, join_km=RULE["join_km"]):
    """Cells joined into clusters: any two within join_km belong together, and so on along a chain."""
    if len(cells) < 2:
        return [cells] if cells else []
    from scipy.cluster.hierarchy import fcluster, linkage
    label = fcluster(linkage(np.array(cells)[:, :2], "single"), join_km, "distance")
    return [[c for c, q in zip(cells, label) if q == k] for k in sorted(set(label))]


def centre(cells):
    w = sum(c[3] for c in cells)
    return sum(c[0] * c[3] for c in cells) / w, sum(c[1] * c[3] for c in cells) / w


def _shift(a, b):
    from scipy import ndimage

    def coarse(d):
        return np.log1p(ndimage.uniform_filter(np.nan_to_num(d, nan=0.0), 4)[2::4, 2::4])
    f = np.fft.ifft2(np.fft.fft2(coarse(b)) * np.conj(np.fft.fft2(coarse(a)))).real
    f = ndimage.gaussian_filter(np.fft.fftshift(f), 1)
    r, c = np.array(f.shape) // 2
    w = f[r - 8:r + 9, c - 8:c + 9]
    if w.max() <= 0:
        return None
    p = np.unravel_index(w.argmax(), w.shape)
    return (p[1] - 8) * 4.0, (8 - p[0]) * 4.0


def steering(t, history, pairs=4):
    """How far the rain moved in 15 minutes, as km east and km north: the mean of the last few pairs of pictures, never of later ones."""
    got = []
    for i in range(pairs):
        b, a = t - i * STEP, t - (i + 1) * STEP
        if a in history and b in history:
            s = _shift(history[a], history[b])
            if s:
                got.append(s)
    return tuple(np.mean(got, axis=0)) if got else (0.0, 0.0)


def match(groups, previous, move, gate_km=RULE["gate_km"]):
    """
    For each group, (index of the cluster it carries on from, whether it is that same cluster). A cluster carries on as one group; a second group within reach of
    it has split off, so it takes the history but becomes a cluster of its own. (None, False) is a new cluster.
    """
    if not groups or not previous:
        return [(None, False)] * len(groups)
    from scipy.optimize import linear_sum_assignment
    far = np.array([[min(np.hypot(a[0] + f * move[0] - c[0], a[1] + f * move[1] - c[1]) for a in p["cells"] for c in g for f in (0, 1)) for g in groups] for p in previous])
    out = [(int(far[:, j].argmin()), False) if far[:, j].min() <= gate_km else (None, False) for j in range(len(groups))]
    for i, j in zip(*linear_sum_assignment(np.minimum(far, 1000))):
        if far[i, j] <= gate_km:
            out[j] = (int(i), True)
    return out


def outline(cells, edge_km=RULE["edge_km"]):
    """One polygon round the cells of a cluster, in km."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    g = unary_union([Point(c[0], c[1]).buffer((c[3] / np.pi) ** 0.5 + edge_km) for c in cells])
    if g.geom_type != "Polygon":
        g = g.buffer(5).buffer(-5)
    if g.geom_type != "Polygon":
        g = g.convex_hull
    return Polygon(g.exterior).simplify(0.4)


def pattern(hits, spells, speed_kmh):
    """What the rain is doing to its wettest spot, from the last 3 hours there: "staying", "repeating" or "moving"."""
    if (hits >= 4 and spells == 1) or (speed_kmh is not None and speed_kmh < 12 and hits >= 3):
        return "staying"
    return "repeating" if spells >= 2 and hits >= 3 else "moving"


def _motion(track):
    """Speed in km/h and heading over the last hour of a track, or (None, None) with under 30 minutes of it."""
    t1, x1, y1 = track[-1][:3]
    old = [q for q in track if timedelta(minutes=30) <= t1 - q[0] <= timedelta(hours=1)]
    if not old:
        return None, None
    t0, x0, y0 = old[0][:3]
    dx, dy = x1 - x0, y1 - y0
    return int(round(np.hypot(dx, dy) / ((t1 - t0).total_seconds() / 3600))), HEADINGS[int((np.degrees(np.arctan2(dx, dy)) + 382.5) % 360 // 45)]


def analyse_picture(t, history, previous, england, near_england, rule=RULE):
    """
    The clusters of the picture at time t, most rain on one spot first. history is {time: rates} and holds t and the pictures before it (6 hours for the full rate
    series). previous is what this function returned for the picture before (or [] to start afresh). Each cluster is a dict; track is a list of
    (time, x, y, km2) and spot_cells the rows and columns inside its outline.
    """
    from scipy import ndimage
    from shapely import contains_xy
    groups = group_cells(find_cells(history[t], near_england, rule), rule["join_km"])
    if not groups:
        return []
    times = sorted(q for q in history if t - WINDOW_6H < q <= t)
    recent = [q for q in times if q > t - WINDOW_3H]
    mean3 = {q: ndimage.uniform_filter(np.minimum(np.nan_to_num(history[q], nan=0.0), rule["cap"]), 3) for q in times}
    total = sum(mean3[q] for q in recent) * 0.25
    out, fresh = [], 0
    for cells, (i, same) in zip(groups, match(groups, previous, steering(t, history), rule["gate_km"])):
        old = previous[i] if i is not None else None
        km2 = sum(c[3] for c in cells)
        x, y = centre(cells)
        track = ([q for q in old["track"] if q[0] >= t - timedelta(hours=2)] if old else []) + [(t, round(x, 1), round(y, 1), km2)]
        shape = outline(cells, rule["edge_km"])
        x0, y0, x1, y1 = shape.bounds
        r0, r1 = max(0, int(Y1 - y1)), min(NR, int(Y1 - y0) + 1)
        c0, c1 = max(0, int(x0 - X0)), min(NC, int(x1 - X0) + 1)
        rr, cc = np.mgrid[r0:r1, c0:c1]
        inside = contains_xy(shape, X0 + 0.5 + cc, Y1 - 0.5 - rr) & england[r0:r1, c0:c1]
        if not inside.any():
            continue                    # wholly over Wales, Scotland or the sea: the service is England only
        rr, cc = rr[inside], cc[inside]
        k = int(total[rr, cc].argmax())
        r, c = int(rr[k]), int(cc[k])
        wet = [bool(mean3[q][r, c] >= rule["rate"]) for q in recent]
        hits, spells = sum(wet), sum(w and not (j and wet[j - 1]) for j, w in enumerate(wet))
        speed, heading = _motion(track)
        before = [q[3] for q in track if q[0] == t - timedelta(minutes=30)]
        if same:
            cluster_id, parent_id = old["cluster_id"], old["parent_id"]
        else:
            fresh += 1
            cluster_id, parent_id = f"{t:%Y%m%d%H%M}-{fresh:02d}", old["cluster_id"] if old else None
        out.append(dict(
            cluster_id=cluster_id, parent_id=parent_id, first_seen=old["first_seen"] if old else t, picture_time=t,
            cells=cells, n_cells=len(cells), intense_km2=km2, peak_mm_h=max(q[2] for q in cells), outline=shape, track=track,
            speed_kmh=speed, heading=heading, area_ratio_30min=round(km2 / before[0], 2) if before else None,
            spot_x=X0 + 0.5 + c, spot_y=Y1 - 0.5 - r, spot_mm_3h=round(float(total[r, c]), 1), spot_hits_3h=hits, spot_spells_3h=spells, pictures_3h=len(recent),
            pattern=pattern(hits, spells, speed), spot_rates=[(q, round(float(mean3[q][r, c]), 1)) for q in times], spot_cells=(rr, cc), total_3h=total))
    return sorted(out, key=lambda q: -q["spot_mm_3h"])


# ---- rows for the table ------------------------------------------------------------------------------------------------------

CLUSTER_COLUMNS = [("picture_time", "time"), ("cluster_id", "text"), ("parent_id", "text"), ("first_seen", "time"), ("pattern", "text"), ("n_cells", "int"), ("intense_km2", "int"),
                   ("peak_mm_h", "num"), ("speed_kmh", "int"), ("heading", "text"), ("area_ratio_30min", "num"), ("spot_x", "num"), ("spot_y", "num"), ("spot_mm_3h", "num"),
                   ("spot_hits_3h", "int"), ("spot_spells_3h", "int"), ("pictures_3h", "int"), ("near_town", "text"), ("near_town_km", "num"), ("n_warning_areas", "int"),
                   ("n_alert_areas", "int"), ("cells", "text"), ("outline", "text"), ("track", "text"), ("spot_rates", "text"), ("ingested_at", "time")]


def to_row(k):
    """A cluster as one row. Positions are km on the British National Grid. cells, outline, track and spot_rates are JSON lists."""
    stamp = "%Y-%m-%dT%H:%M"
    row = {n: k[n] for n, _ in CLUSTER_COLUMNS if n in k}
    row["cells"] = json.dumps(k["cells"])
    row["outline"] = json.dumps([[round(x, 1), round(y, 1)] for x, y in k["outline"].exterior.coords])
    row["track"] = json.dumps([[q[0].strftime(stamp), *q[1:]] for q in k["track"]])
    row["spot_rates"] = json.dumps([[q.strftime(stamp), v] for q, v in k["spot_rates"]])
    return row


def from_row(row):
    """What analyse_picture needs of a stored cluster to carry it on."""
    return dict(cluster_id=row["cluster_id"], parent_id=row["parent_id"], first_seen=row["first_seen"], cells=json.loads(row["cells"]),
                track=[(datetime.strptime(q[0], "%Y-%m-%dT%H:%M"), *q[1:]) for q in json.loads(row["track"])])


# ---- target areas on the grid ------------------------------------------------------------------------------------------------

def cells_touched(geom):
    """The rows and columns of the 1 km cells a polygon (metres, British National Grid) touches, inside the crop."""
    import shapely
    if geom is None or geom.is_empty:
        return np.empty(0, int), np.empty(0, int)
    x0, y0, x1, y1 = (v / 1000 for v in geom.bounds)
    r0, r1 = max(0, int(np.floor(Y1 - y1))), min(NR, int(np.floor(Y1 - y0)) + 1)
    c0, c1 = max(0, int(np.floor(x0 - X0))), min(NC, int(np.floor(x1 - X0)) + 1)
    if r0 >= r1 or c0 >= c1:
        return np.empty(0, int), np.empty(0, int)
    rr, cc = (q.ravel() for q in np.mgrid[r0:r1, c0:c1])
    shapely.prepare(geom)
    hit = shapely.intersects(geom, shapely.box((X0 + cc) * 1000.0, (Y1 - rr - 1) * 1000.0, (X0 + cc + 1) * 1000.0, (Y1 - rr) * 1000.0))
    return rr[hit], cc[hit]


def areas_under(cluster, lookup):
    """
    The target areas under a cluster's outline: [(kind, code, name, the most rain on any of its cells there in 3 h)], wettest first. lookup is a data frame with
    kind, code, name and cell (row * NC + column).
    """
    rr, cc = cluster["spot_cells"]
    hit = lookup[lookup["cell"].isin(rr * NC + cc)]
    if not len(hit):
        return []
    hit = hit.assign(mm=cluster["total_3h"].ravel()[hit["cell"].to_numpy()])
    g = hit.groupby(["kind", "code"], as_index=False).agg(name=("name", "first"), mm=("mm", "max")).sort_values(["mm", "code"], ascending=[False, True])
    return [(q.kind, q.code, q.name, round(float(q.mm), 1)) for q in g[["kind", "code", "name", "mm"]].itertuples(index=False)]


def nearest_town(x, y, towns):
    """(name, km) of the nearest of [(name, x km, y km)], or (None, None)."""
    if not towns:
        return None, None
    n, d = min(((q[0], np.hypot(q[1] - x, q[2] - y)) for q in towns), key=lambda q: q[1])
    return n, round(float(d), 1)
