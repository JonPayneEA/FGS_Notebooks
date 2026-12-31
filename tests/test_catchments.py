# Tests for tracing the land above a river gauge, and for averaging a rain grid over it. Run locally with:  pytest tests
import os
import sys

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("shapely")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shapely.geometry import LineString, MultiLineString, box  # noqa: E402

import utils.catchments as c  # noqa: E402

KM2 = 1e6
# A river running south down x = 303000 to y = 500000, joined at y = 504000 by a beck from the east. Each square of land is 2 km by 2 km or more.
RIVER = [("top", [(303000.5, 508000.5), (303000.5, 504000.5)], 20, "Test Upper"), ("beck", [(306000.5, 504000.5), (303000.5, 504000.5)], 12, "Side Beck"),
         ("low", [(303000.5, 504000.5), (303000.5, 500000.5)], 60, "Test Lower")]
LAND = [box(300500, 504000, 305500, 508000), box(303500, 501600, 308500, 503999), box(300500, 500000, 303499, 503999)]


def features(lines):
    return [(MultiLineString([LineString(xy)]), {"maxflowacc": km2 * KM2, "wbname": name}) for _, xy, km2, name in lines]


def network(lines=RIVER, land=LAND):
    net = c.FlowNet(features(lines))
    return net, c.Pieces([(p, {}) for p in land], net)


def index(net, km2):
    return net.acc.index(km2 * KM2)


def gauge(ref, x, y, **more):
    return {"station_reference": ref, "easting": x, "northing": y, "river_name": None, "published_km2": None, **more}


def test_upstream_takes_every_feeder_and_nothing_below():
    net, _ = network()
    assert net.upstream(index(net, 60)) == {0, 1, 2}
    assert net.upstream(index(net, 20)) == {index(net, 20)}


def test_a_line_given_twice_is_kept_once():
    net = c.FlowNet(features(RIVER) + features(RIVER))
    assert len(net.lines) == 3


def test_a_short_break_is_bridged_only_when_the_water_carries_on():
    lines = [("a", [(303000.5, 508000.5), (303000.5, 504010.5)], 20, "x"), ("b", [(303000.5, 504000.5), (303000.5, 500000.5)], 21, "x")]
    net = c.FlowNet(features(lines))
    assert net.bridges == {0: 1} and net.upstream(1) == {0, 1} and net.below(0) == 1
    smaller = [lines[0], ("b", lines[1][1], 15, "x")]                       # the next line drains less land, so it is another stream
    assert not c.FlowNet(features(smaller)).bridges
    fed = lines + [("c", [(309000.5, 504000.5), (303000.5, 504000.5)], 20.5, "x")]       # its own feeder already accounts for it
    assert not c.FlowNet(features(fed)).bridges
    wide = [("a", [(303000.5, 508000.5), (303000.5, 504030.5)], 20, "x"), lines[1]]
    assert not c.FlowNet(features(wide)).bridges


def test_points_on_half_metres_still_join():
    net = c.FlowNet(features([("a", [(1.5, 20.5), (2.4999, 10.5)], 5, "x"), ("b", [(2.5001, 10.5), (2.5, 1.5)], 6, "x")]))
    assert net.upstream(1) == {0, 1}


def test_snap_near_a_confluence():
    net, _ = network()
    x, y = 303020, 504020                                                  # all three lines are within reach
    line, metres, doubt = net.snap(x, y)
    assert net.acc[line] == 60 * KM2 and doubt == 20 and metres < 30     # the biggest, but it says there is a second river
    assert net.acc[net.snap(x, y, river="Side Beck")[0]] == 12 * KM2       # the name settles it
    assert net.snap(x, y, river="Side Beck")[2] is None
    assert net.acc[net.snap(x, y, published_km2=19)[0]] == 20 * KM2        # and the published area beats the name
    assert net.snap(310000, 510000) is None


@pytest.mark.parametrize("river, word", [("River Eamont", "eamont"), ("St John's Beck", "st john's"), (None, ""), ("River", "")])
def test_river_word(river, word):
    assert c.river_word(river) == word


def test_outline_joins_the_land_upstream():
    net, pieces = network()
    assert c.outline(net.upstream(index(net, 20)), pieces).area == pytest.approx(20 * KM2)
    whole = c.outline(net.upstream(index(net, 60)), pieces)
    assert whole.geom_type == "Polygon" and not whole.interiors


@pytest.mark.parametrize("args, quality", [((95, 95, 100, None), "checked"), ((80, 80, 100, None), "doubtful"), ((95, 95, None, None), "unchecked"),
                                           ((50, 95, None, None), "doubtful"), ((95, 95, None, 30), "doubtful"), ((95, 60, 100, 30), "checked")])
def test_judge(args, quality):
    assert c.judge(*args)[0] == quality


def test_build_catchments():
    net, pieces = network()
    rows = {r["station_reference"]: r for r in c.build_catchments(
        [gauge("TOP", 303000, 506000, published_km2=20.5), gauge("LOW", 303010, 501000), gauge("AWAY", 320000, 520000)], net, pieces)}
    assert rows["TOP"]["quality"] == "checked" and rows["TOP"]["km2"] == 20
    assert rows["TOP"]["downstream_reference"] == "LOW" and rows["TOP"]["downstream_km"] == 4.0
    assert rows["LOW"]["downstream_reference"] is None
    assert rows["AWAY"]["quality"] == "none" and rows["AWAY"]["shape"] is None


def test_a_small_catchment_is_left_out():
    net, pieces = network([("t", [(303000.5, 508000.5), (303000.5, 504000.5)], 3, "x")])
    row = c.build_catchments([gauge("A", 303000, 506000)], net, pieces)[0]
    assert row["shape"] is None and "too small" in row["reason"]


def test_radar_weights_are_shares_of_the_right_cells():
    from utils import radar
    w = c.radar_weights(box(300000, 500000, 302000, 501000))               # two whole 1 km cells
    row, first = radar.Y1 - 501, 300 - radar.X0
    assert w == {row * radar.NC + first: 0.5, row * radar.NC + first + 1: 0.5}


def test_ukv_weights_add_up_and_sit_in_the_right_place():
    pytest.importorskip("pyproj")
    from utils import ukv
    w = c.ukv_weights(box(350000, 520000, 360000, 530000))
    assert sum(w.values()) == pytest.approx(1) and 25 <= len(w) <= 42
    assert int(ukv.cell_of(np.array([355000]), np.array([525000]))[0]) in w


def test_weights_mean_and_missing_data():
    w = c.Weights(pd.DataFrame({"station_reference": ["A", "A", "B"], "cell": [7, 3, 3], "weight": [0.9, 0.1, 1.0]}))
    assert w.codes == ["A", "B"] and list(w.cells) == [3, 7]
    assert w.mean([10, 20]) == pytest.approx([19, 10])
    a, b = w.mean([np.nan, 20])                                            # a tenth of A is missing, all of B is
    assert a == pytest.approx(20) and np.isnan(b)
    with pytest.raises(ValueError):
        c.Weights(pd.DataFrame({"station_reference": ["A"], "cell": [1], "weight": [0.7]}))


class Reply:
    def __init__(self, d, status=200):
        import json
        self.status_code, self.content, self.d = status, json.dumps(d).encode(), d
        self.text = self.content.decode()

    def json(self):
        return self.d


def test_fetch_layer_refuses_a_short_answer():
    f = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [1, 2]}, "properties": {"a": 1}}
    good = Reply({"features": [f], "numberMatched": 1})
    assert len(c.fetch_layer("u", "l", "q", "f", lambda *a, **k: good)) == 1
    for bad in (Reply({"features": [f], "numberMatched": 2}), Reply({"features": [], "numberMatched": 0}), Reply({"ExceptionReport": 1})):
        with pytest.raises(RuntimeError):
            c.fetch_layer("u", "l", "q", "f", lambda *a, **k: bad)


def frame(rows):
    return pd.DataFrame([dict(mancatch=m, wbname=w, geometry=None if g is None else g.wkb, maxflowacc=a) for m, w, g, a in rows])


def test_rows_of_the_file_become_features_in_an_order_of_their_own():
    a, b = LineString([(303000.5, 508000.5), (303000.5, 504000.5)]), LineString([(303000.5, 504000.5, 7), (303000.5, 500000.5, 3)])
    rows = [("Eden", "Upper", a, 5e6), ("Eden", None, b, 9e6)]
    got = c.features_of(frame(rows), ["Eden"], "flow line")
    assert [(g.wkb, p) for g, p in got] == [(g.wkb, p) for g, p in c.features_of(frame(rows[::-1]), ["Eden"], "flow line")]
    assert {p["maxflowacc"]: p["wbname"] for _, p in got} == {5e6: "Upper", 9e6: None} and not any(g.has_z for g, _ in got)
    assert c.FlowNet(got).upstream(next(i for i, (_, p) in enumerate(got) if p["maxflowacc"] == 9e6)) == {0, 1}


@pytest.mark.parametrize("rows, areas, says", [
    ([("Eden", "x", LineString([(3e5, 5e5), (3e5, 4e5)]), 1.0)], ["Eden", "Kent"], "nothing for Kent"),
    ([("Eden", "x", None, 1.0)], ["Eden"], "have no shape"),
    ([("Eden", "x", LineString(), 1.0)], ["Eden"], "are empty"),
    ([("Eden", "x", LineString([(-2.8, 54.6), (-2.7, 54.7)]), 1.0)], ["Eden"], "not in British National Grid"),
    ([], ["Eden"], "nothing for Eden")])
def test_a_file_that_is_not_what_we_expect_is_refused(rows, areas, says):
    table = frame(rows) if rows else pd.DataFrame(columns=["mancatch", "wbname", "geometry", "maxflowacc"])
    with pytest.raises(RuntimeError, match=says):
        c.features_of(table, areas, "flow line")
