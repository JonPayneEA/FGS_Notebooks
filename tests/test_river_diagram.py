# Tests for laying out a river system as a line diagram. Run locally with:  pytest tests
import os
import random
import sys

import pytest

pytest.importorskip("shapely")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shapely.geometry import LineString  # noqa: E402

import utils.river_diagram as rd  # noqa: E402


class Net:
    """Lines and what each runs into."""

    def __init__(self, lines, below):
        self.lines, self.to = {k: LineString(v) for k, v in lines.items()}, below

    def below(self, i):
        return self.to.get(i)


def gauge(ref, line, km2, river="River Main", name=None, quality="checked"):
    return dict(station_reference=ref, station_name=name or f"Gauge {ref}", river_name=river, km2=km2, line_km2=km2, quality=quality, line=line)


# A river running south in three lines, m1 to m3. A beck joins from the east at the top of m2, and a brook from the west at the top of m3.
NET = Net({"m1": [(0, 9000), (0, 6000)], "m2": [(0, 6000), (0, 3000)], "m3": [(0, 3000), (0, 0)], "beck": [(4000, 7000), (0, 6000)], "brook": [(-4000, 4000), (0, 3000)]},
          {"m1": "m2", "m2": "m3", "beck": "m2", "brook": "m3"})
ALL = [gauge("A", "m1", 50), gauge("B", "m2", 90), gauge("C", "m3", 140), gauge("E", "beck", 30, "East Beck"), gauge("W", "brook", 40, "West Brook")]


def only(built, net=NET):
    diagrams, notes = rd.build_diagrams(built, net)
    assert notes == []
    return diagrams[0]


def test_the_main_river_the_joins_and_the_banks():
    d = only(ALL)
    main, *rest = d["branches"]
    assert (d["id"], d["name"], d["flows_to"], d["traced"]) == ("C", "River Main", None, 5)
    assert list(main["stops"]) == ["A", "B", "C"]
    side = {next(iter(b["stops"])): b for b in rest}
    assert side["E"]["left"] and not side["W"]["left"]                      # running south, the left bank is the east one
    assert side["E"]["y"] < main["y"] < side["W"]["y"]                      # left is drawn above, right below
    assert main["stops"]["A"] < side["E"]["at"] < main["stops"]["B"] < side["W"]["at"] < main["stops"]["C"]
    assert rd.next_drawn(d) == {"A": "B", "B": "C", "C": None, "E": "B", "W": "C"}


def test_the_main_river_keeps_its_name_against_a_bigger_arm_even_past_a_structure():
    built = [gauge("A", "m1", 50), gauge("B", "m2", 200, "Main Washlands", "Test Ings"), gauge("C", "m3", 500), gauge("W", "brook", 290, "West Brook")]
    d = only(built)
    assert list(d["branches"][0]["stops"]) == ["A", "B", "C"]
    assert d["branches"][0]["labels"] == {"A": "River Main"}                # the washland beside it is not a new river
    unnamed = [dict(g, river_name=None) for g in built]
    assert list(only(unnamed)["branches"][0]["stops"]) == ["W", "C"]        # with no names to go by, the arm draining more


def test_the_name_changes_down_the_line_and_the_diagram_has_the_name_at_the_mouth():
    d = only([gauge("A", "m1", 50, "River Upper"), gauge("B", "m2", 90, "River Lower"), gauge("C", "m3", 140, "River Lower")])
    assert d["branches"][0]["labels"] == {"A": "River Upper", "B": "River Lower"} and d["name"] == "River Lower"


def test_one_gauge_is_kept_for_a_stretch_and_the_others_are_named():
    built = ALL + [gauge("B2", "m2", 90, "River Main", "Test Pumping Station"), gauge("B3", "m2", None, quality="none")]
    kept, why, stands = rd.choose(rd.Trace(built, NET), [g["station_reference"] for g in built])
    assert "B" in kept and why["B2"] == "on the same stretch as B" and why["B3"] == "no outline"
    assert sorted(stands["B"]) == ["B2", "B3"] and stands["A"] == []


def test_two_gauges_on_nearly_the_same_water():
    refs = ["A", "B", "C"]
    choose = lambda built: rd.choose(rd.Trace(built, NET), refs)
    kept, why, _ = choose([gauge("A", "m1", 88), gauge("B", "m2", 90), gauge("C", "m3", 140)])
    assert sorted(kept) == ["B", "C"] and why["A"] == "nearly the same water as B"
    kept, why, _ = choose([gauge("A", "m1", 88), gauge("B", "m2", 90, "Side Channel"), gauge("C", "m3", 140)])
    assert sorted(kept) == ["A", "C"] and why["B"] == "nearly the same water as A"       # the river's own name wins
    far = Net({**{k: v.coords for k, v in NET.lines.items()}, "m2": [(0, 6000), (0, 0)]}, NET.to)
    kept, _, _ = rd.choose(rd.Trace([gauge("A", "m1", 88), gauge("B", "m2", 90)], far), ["A", "B"])
    assert sorted(kept) == ["A", "B"]                                       # 6 km apart: far enough to tell people something


def test_too_few_gauges_make_no_diagram_and_separate_rivers_are_separate():
    other = Net({**{k: v.coords for k, v in NET.lines.items()}, "x": [(9e4, 0), (9e4, -900)]}, NET.to)
    diagrams, _ = rd.build_diagrams(ALL + [gauge("X", "x", 80)], other)
    assert len(diagrams) == 1 and "X" not in rd.next_drawn(diagrams[0])
    with pytest.raises(ValueError):
        rd.Tree(rd.Trace(ALL + [gauge("X", "x", 80)], other), ["A", "X"])


def test_a_fault_is_found_and_the_diagram_is_not_kept(monkeypatch):
    t = rd.Trace(ALL, NET)
    d = rd.place(rd.Tree(t, list(t.gauges)))
    assert rd.problems(d, t) == []
    side = next(b for b in d["branches"] if "E" in b["stops"])
    side["at"] = d["branches"][0]["stops"]["B"] + 60                        # drawn joining below the next gauge
    assert any(p == "E leads to B and is drawn leading to C" for p in rd.problems(d, t))
    monkeypatch.setattr(rd, "problems", lambda *a: ["something is wrong"])
    assert rd.build_diagrams(ALL, NET) == ([], ["No diagram for the river past Gauge C: something is wrong"])


def random_river(seed):
    r = random.Random(seed)
    lines, below, built, n = {0: [(0, 0), (0, -1000)]}, {}, [], r.randint(5, 220)
    for i in range(1, n):
        j = r.choice(range(max(0, i - r.choice([1, 3, 30])), i))
        x, y = lines[j][0]
        lines[i], below[i] = [(x + r.uniform(-900, 900), y + r.uniform(200, 900)), (x, y)], j
    land = {i: 1.0 for i in lines}
    for i in range(n - 1, 0, -1):
        land[below[i]] += land[i] + r.random()
    words = ["Aye", "Bee", "Glenmoreton Long", "Dee", None]
    for i in lines:
        for k in range(r.choice([0, 1, 1, 2]) if i else 1):
            built.append(gauge(f"{i}-{k}", i, land[i] * 6, r.choice(words) and f"River {r.choice(words[:4])}", r.choice(["Ox", "Long Bridge Road Footbridge", "BRIDGEWORTH GUNNERY UPSTREAM", "Mill"]) + f" {i}"))
    return built, Net(lines, below)


def test_no_random_river_gives_a_faulty_drawing():
    drawn = own = 0
    for seed in range(300):
        built, net = random_river(seed)
        diagrams, notes = rd.build_diagrams(built, net)
        assert notes == [], (seed, notes)
        g = {b["station_reference"]: b for b in built}
        for d in diagrams:
            stops = [r for b in d["branches"] for r in b["stops"]]
            assert len(stops) == len(set(stops)) <= rd.RULE["most"] and d["w"] > 0
            assert all(x - rd._half(g[r]) >= 0 and x + rd._half(g[r]) <= d["w"] for b in d["branches"] for r, x in b["stops"].items())      # no name is cut off
            assert all(40 < b["y"] < d["h"] - 30 for b in d["branches"]) and all(0 < x < d["w"] for b in d["branches"] for x in b["stops"].values())
        drawn, own = drawn + len(diagrams), own + sum(d["flows_to"] is not None for d in diagrams)
    assert drawn > 300 and own > 20


def test_rows_match_the_columns_and_rebuild_the_drawing():
    got = [dict(zip(rd.COLUMNS, r)) for r in rd.rows([only(ALL)])]
    assert len(got) == 5 and all(len(r) == len(rd.COLUMNS) for r in rd.rows([only(ALL)]))
    east = next(r for r in got if r["station_reference"] == "E")
    assert east["bank"] == "left" and east["joins_branch"] == 0 and east["river_label"] == "East Beck" and east["stands_for"] is None
    assert [r["bank"] for r in got if r["branch"] == 0] == [None] * 3


def test_diagrams_that_share_a_name_are_told_apart():
    d = [dict(id="1", name="River Avon"), dict(id="2", name="River Avon"), dict(id="3", name="River Exe")]
    rd.tell_apart(d, {"1": "Bath, weir", "2": "Evesham", "3": "Exeter"})
    assert [x["name"] for x in d] == ["River Avon, to Bath", "River Avon, to Evesham", "River Exe"]
