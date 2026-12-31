# =============================================================================
# utils/river_diagram.py
# Lays out each river system as a line diagram, with its gauges on level lines and the water running from left to right. Plain functions with no Spark, so the
# tests can run them. Job 46 calls build_diagrams() with what utils/catchments.py traced and stores the result; the app only draws it.
#
#   systems           the gauges whose water ends in the same place
#   choose            which gauges to draw, and why the others are left out
#   Tree              the chosen gauges as a main river with its tributaries: the order they join in, and from which bank
#   place             where each line and gauge goes
#   problems          what is wrong with a layout: a link the trace does not have, a crossing, gauges too close. None is stored with a problem
#   build_diagrams    all of the above for everything traced
#   rows              the same as rows for the table
#
# RULES   Going up from the mouth, the main river is the arm that carries the same river name, else the one draining the most land. A tributary is drawn above the
#         line when it joins from the left bank, looking downstream, and below it when it joins from the right. The higher up the river it joins, the nearer it is
#         drawn, so no two lines can cross.
# LIMITS  A diagram, not a map: distances mean nothing. It is as good as the trace (see catchments.py). The gauges are chosen by the land they drain, not by
#         whether they have a flood warning threshold: those are restricted, and this goes into an open table.
# =============================================================================

import collections
import math
import re

RULE = dict(most=24,            # gauges on one diagram
            fewest=3,           # a system with fewer has no diagram
            own=6,              # when a system has more than `most`, a tributary with at least this many also gets its own
            same=0.05,          # two gauges measure nearly the same water when their areas are this close ...
            same_km=5.0,        # ... and they are no further apart than this along the river
            look_m=400.0)       # how far from a join to look when telling one bank from the other
GAP, ROW, TOP, LETTER = 120, 88, 72, 8.8      # least distance between gauges, height of a row, room above the first, width of a letter. All in the units of the drawing
WORKS = re.compile(r"\b(washlands?|storage|basin|sluices?|compartment|ings|pumping)\b", re.I)      # a structure beside the river rather than the river


def short_name(name, most=24):
    """The name as drawn: up to the first comma or bracket, and no more than `most` letters unless one word is longer."""
    name = re.split(r",| \(", str(name or ""))[0].strip()
    while len(name) > most and " " in name:
        name = name.rsplit(" ", 1)[0]
    return name


def _word(river):
    return " ".join(re.sub(r"\b(river|beck|burn|brook|stream|water|the)\b", " ", str(river or "").lower()).split())


def _land(g):
    return g.get("km2") or g.get("line_km2") or 0.0


def _half(g):
    return max(len(short_name(g["station_name"])) * LETTER / 2, 48)


class Trace:
    """The gauges that sit on a line, by reference, with the lines each one's water runs along."""

    def __init__(self, built, net):
        self.net, self.gauges, self.paths = net, {}, {}
        for g in built:
            if g.get("line") is not None:
                self.gauges[g["station_reference"]] = g
                self.paths[g["station_reference"]] = self._path(g["line"])

    def _path(self, line):
        out, seen = [], set()
        while line is not None and line not in seen:
            seen.add(line)
            out.append(line)
            line = self.net.below(line)
        return out

    def next_of(self, ref, chosen):
        """(the next chosen gauge downstream, km along the river), or (None, None). A gauge on the same line has no order against this one."""
        here, metres = {self.paths[c][0]: c for c in chosen}, 0.0
        for i in self.paths[ref][1:]:
            metres += self.net.lines[i].length
            if i in here:
                return here[i], metres / 1000
        return None, None


def systems(trace):
    """Lists of gauges whose water ends on the same line, the largest list first."""
    out = collections.defaultdict(list)
    for ref in sorted(trace.gauges):
        out[trace.paths[ref][-1]].append(ref)
    return sorted(out.values(), key=lambda v: (-len(v), v[0]))


def choose(trace, refs, most=None):
    """
    (chosen, {gauge left out: why}, {chosen: the gauges on the same line it stands for}). No outline: left out. Several on one line: one is kept. Two that measure
    nearly the same water: the one on the river with more gauges is kept, else the lower. Then the ones draining the least land go, until `most` are left.
    """
    most, G = RULE["most"] if most is None else most, trace.gauges
    why = {r: "no outline" for r in refs if G[r]["quality"] == "none" or not _land(G[r])}
    keep = [r for r in refs if r not in why]
    rivers = collections.Counter(_word(G[r].get("river_name")) for r in refs)
    rivers[""] = 0

    def rank(r):
        return not WORKS.search(f"{G[r]['station_name']} {G[r].get('river_name') or ''}"), rivers[_word(G[r].get("river_name"))]

    lines, stands = collections.defaultdict(list), {}
    for r in keep:
        lines[trace.paths[r][0]].append(r)
    keep = []
    for v in lines.values():
        v.sort(key=lambda r: (rank(r), r), reverse=True)
        keep.append(v[0])
        why.update({r: f"on the same stretch as {v[0]}" for r in v[1:]})
    for r in sorted(keep, key=lambda r: (_land(G[r]), r)):
        if r not in keep:
            continue
        d, km = trace.next_of(r, keep)
        if d and _land(G[r]) >= (1 - RULE["same"]) * _land(G[d]) and km <= RULE["same_km"]:
            out, stay = (d, r) if rank(d) < rank(r) else (r, d)
            keep.remove(out)
            why[out] = f"nearly the same water as {stay}"
    keep.sort(key=lambda r: (-_land(G[r]), r))
    why.update({r: "among the smallest" for r in keep[most:]})
    keep = keep[:most]
    for r in keep:                # everything traced to that line, also those with no outline: a stored link can point at any of them
        stands[r] = [q for q in refs if q != r and trace.paths[q][0] == trace.paths[r][0]]
    return keep, why, stands


class Tree:
    """`branches`: dicts with `items` from the mouth up, each ("stop", gauge) or ("join", branch), and for a tributary `parent` and `left`. The first is the main river."""

    def __init__(self, trace, chosen):
        self.t, self.G, self.kids, self.at, self.branches = trace, trace.gauges, collections.defaultdict(list), {}, []
        ends = {trace.paths[r][-1] for r in chosen}
        if len(ends) != 1:
            raise ValueError("The gauges are not on one river system")
        self.down = {}
        for r in chosen:
            p = trace.paths[r]
            if p[0] in self.at:
                raise ValueError(f"{r} and {self.at[p[0]]} are on the same line")
            self.at[p[0]] = r
            self.down.update(zip(p, p[1:]))
        for a in sorted(self.down):
            self.kids[self.down[a]].append(a)
        self._first, self._names = {}, {}
        self._branch(ends.pop(), None)

    def first(self, line):
        """The first gauge met going up from a line, along the arm that drains the most."""
        todo = [line]
        while todo:                          # not recursive: a river can be thousands of lines long
            i = todo[-1]
            wait = [] if i in self.at else [k for k in self.kids[i] if k not in self._first]
            if wait:
                todo += wait
                continue
            self._first[i] = self.at[i] if i in self.at else max((self._first[k] for k in self.kids[i]), key=lambda r: (_land(self.G[r]), r))
            todo.pop()
        return self._first[line]

    def names(self, line):
        """Every river name met going up from a line."""
        if line not in self._names:
            out, todo = set(), [line]
            while todo:
                i = todo.pop()
                if i in self.at:
                    out.add(_word(self.G[self.at[i]].get("river_name")))
                todo += self.kids[i]
            self._names[line] = out - {""}
        return self._names[line]

    def _toward(self, lines, up):
        """The direction from a join to a point look_m along a run of lines."""
        left, first = RULE["look_m"], None
        for i in lines:
            c = self.t.net.lines[i]
            first = first or c.coords[-1 if up else 0]
            if c.length >= left or i == lines[-1]:
                p = c.interpolate(max(c.length - left, 0) if up else min(left, c.length))
                return math.atan2(p.y - first[1], p.x - first[0])
            left -= c.length

    def _run(self, line, up, most=60):
        out = [line]
        while len(out) < most:
            n = max(self.kids[out[-1]], key=lambda k: (_land(self.G[self.first(k)]), k), default=None) if up else self.down.get(out[-1])
            if n is None:
                break
            out.append(n)
        return out

    def is_left(self, below, main, side):
        """Whether `side` joins from the left bank, looking downstream. Turning left from the way the water leaves, the left bank's tributary comes before the main river."""
        d, m, s = self._toward(self._run(below, False), False), self._toward(self._run(main, True), True), self._toward(self._run(side, True), True)
        return (s - d) % (2 * math.pi) < (m - d) % (2 * math.pi)

    def _branch(self, line, parent):
        todo = [(line, parent, None)]
        while todo:
            i, up, left = todo.pop(0)
            b = dict(items=[], parent=up, left=left, line=i)
            self.branches.append(b)
            if up is not None:
                up["items"][up["items"].index(("join", i))] = ("join", b)
            river = _word(self.G[self.first(i)].get("river_name"))
            while True:
                if i in self.at:
                    b["items"].append(("stop", self.at[i]))
                    river = river or _word(self.G[self.at[i]].get("river_name"))
                arms = self.kids[i]
                if not arms:
                    break
                main = max(arms, key=lambda k: (river != "" and river in self.names(k), _land(self.G[self.first(k)]), k))
                for k in arms:
                    if k != main:
                        b["items"].append(("join", k))
                        todo.append((k, b, self.is_left(i, main, k)))
                i = main


def _labels(tree, b):
    """{gauge: the river name to write under it}, going down the branch: at the top, and where the name changes for good. Structures beside the river do not count."""
    stops = [r for kind, r in reversed(b["items"]) if kind == "stop"]
    named = [(r, str(tree.G[r]["river_name"]).strip()) for r in stops if tree.G[r].get("river_name") and not WORKS.search(str(tree.G[r]["river_name"]))]
    if not named:
        return {}
    out, now = {stops[0]: named[0][1]}, named[0][1]
    for n, (r, name) in enumerate(named):
        if _word(name) != _word(now) and _word(now) not in {_word(x) for _, x in named[n:]}:
            out[r] = now = name
    return out


def place(tree):
    """{w, h, branches: [{n, y, x0, to, at, left, stops: {gauge: x}, labels: {gauge: river}}]}, with branches and stops running downstream."""
    G, order = tree.G, tree.branches

    def reach(b, r):                     # how far the river's name under a gauge runs past it
        return len(b["labels"].get(r, "")) * 7.2 - (48 if r == b["top"] else 26) + 10 if r in b["labels"] else 0

    def gap(b, low, high):               # least distance between two neighbours on a branch, `low` being downstream
        (a, p), (c, q) = low, high
        if a == c == "stop":
            return max(GAP, _half(G[p]) + _half(G[q]) + 14, len(b["labels"].get(q, "")) * 7.2 + 10 if p in b["labels"] else 0)
        if a == c == "join":
            return 40 if p["left"] == q["left"] else 26
        r, j, above = (p, q, False) if a == "stop" else (q, p, True)        # above: the gauge is upstream of the join
        if j["left"]:                    # its line comes down past the gauge's name
            return _half(G[r]) + 14
        return max(36, reach(b, r)) if above else 36      # its line comes up past the river's name

    for b in order:                      # x, from the mouth up: everything as far right as its neighbours let it. A parent always comes before its tributaries
        b["labels"], b["top"], b["x"], done = _labels(tree, b), b["items"][-1][1], [], []
        for item in b["items"]:
            if done:
                x = min(q - gap(b, it, item) for it, q in done)
            elif b["parent"] is None:
                x = 0.0
            else:
                x = b["at"] - (36 if item[0] == "join" else _half(G[item[1]]) + 16)
            if b["parent"] is not None and item[0] == "stop":
                x = min(x, b["at"] - max(reach(b, item[1]), _half(G[item[1]]) + 8))
            done.append((item, x))
            if item[0] == "join":
                item[1]["at"] = x
        b["x"] = done
        b["x0"] = done[-1][1] - 48
        b["from"] = min([b["x0"]] + [x - _half(G[r]) for (kind, r), x in done if kind == "stop"]) - 10
        b["till"] = (b["at"] if b["parent"] is not None else max([58] + [x + max(reach(b, r), _half(G[r]) + 6) for (kind, r), x in done if kind == "stop"])) + 6

    def rows(b):                         # {row: [(from, till)]}, with the branch itself on row 0
        used = collections.defaultdict(list)
        used[0] = [(b["from"], b["till"])]
        for left in (True, False):
            s = -1 if left else 1
            for c in sorted((q for kind, q in b["items"] if kind == "join" and q["left"] == left), key=lambda q: q["at"]):
                block, n = rows(c), 1
                while not (all((r + s * n) * s > 0 for r in block)
                           and all(not (l < q and p < t) for r, v in block.items() for l, t in v for p, q in used.get(r + s * n, []))
                           and all(not p < c["at"] < q for r in range(1, n) for p, q in used.get(s * r, []))):
                    n += 1
                c["off"] = s * n
                for r, v in block.items():
                    used[r + s * n] += v
                for r in range(1, n):
                    used[s * r].append((c["at"] - 8, c["at"] + 8))
        return used

    rows(order[0])
    order[0]["row"] = 0
    for b in order[1:]:
        b["row"] = b["parent"]["row"] + b["off"]
    levels = sorted({b["row"] for b in order})
    right = 24 - min(b["from"] for b in order)
    out = []
    for n, b in enumerate(order):
        b["n"] = n
        stops = {r: round(x + right) for (kind, r), x in reversed(b["x"]) if kind == "stop"}
        out.append(dict(n=n, y=TOP + ROW * levels.index(b["row"]), x0=round(b["x0"] + right), stops=stops, labels=b["labels"], left=b["left"],
                        to=None if b["parent"] is None else b["parent"]["n"], at=None if b["parent"] is None else round(b["at"] + right)))
    return dict(w=round(right + order[0]["till"] - 6), h=TOP + ROW * (len(levels) - 1) + 58, branches=out)


def next_drawn(layout):
    """{gauge: the next one downstream}, read from the drawing itself."""
    by = {b["n"]: b for b in layout["branches"]}

    def after(b, x):
        s = [(v, r) for r, v in b["stops"].items() if v > x]
        return min(s)[1] if s else None if b["to"] is None else after(by[b["to"]], b["at"])
    return {r: after(b, x) for b in layout["branches"] for r, x in b["stops"].items()}


def problems(layout, trace):
    """Sentences, none when the layout is sound."""
    out, G, B = [], trace.gauges, {b["n"]: b for b in layout["branches"]}
    drawn = next_drawn(layout)
    for r, d in drawn.items():
        want = trace.next_of(r, drawn)[0]
        if want != d:
            out.append(f"{r} leads to {want} and is drawn leading to {d}")
    flat = [(b["x0"], layout["w"] if b["at"] is None else b["at"], b["y"], b["n"]) for b in B.values()]
    drop = [(b["at"], *sorted((b["y"], B[b["to"]]["y"])), b["n"], b["to"]) for b in B.values() if b["to"] is not None]
    out += [f"line {n} crosses line {m}" for x, low, high, n, to in drop for l, r, y, m in flat if m not in (n, to) and l <= x <= r and low < y < high]
    text = [(x - _half(G[r]), b["y"] - 52, x + _half(G[r]), b["y"] - 14, f"the name of {r}") for b in B.values() for r, x in b["stops"].items()]
    text += [(x, b["y"] + 15, x + len(name) * 7, b["y"] + 32, f"the river at {r}") for b in B.values() for r, name in b["labels"].items()
             for x in [b["x0"] if r == next(iter(b["stops"])) else b["stops"][r] - 26]]
    out += [f"{p[4]} overlaps {q[4]}" for n, p in enumerate(text) for q in text[n + 1:] if p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3]]
    out += [f"line {n} runs through {p[4]}" for x, low, high, n, _ in drop for p in text if p[0] < x < p[2] and low < p[3] and p[1] < high]
    for b in B.values():
        xs = [b["x0"], *b["stops"].values()] + ([] if b["at"] is None else [b["at"]])
        if any(q <= p for p, q in zip(xs, xs[1:])) or any(q - p < GAP - 1 for p, q in zip(xs[1:], list(b["stops"].values())[1:])):
            out.append(f"line {b['n']} has gauges out of order or too close")
    return out


def tell_apart(diagrams, names):
    """Where diagrams share a river's name, adds the lowest gauge to each. names: {gauge: its name}. Used again when several regions are put together."""
    count = collections.Counter(d["name"] for d in diagrams)
    for d in diagrams:
        if count[d["name"]] > 1:
            d["name"] += f", to {short_name(names[d['id']])}"


def build_diagrams(built, net):
    """
    (diagrams, notes). A diagram is what place() gives with id (its lowest gauge), name, flows_to (the river a tributary's own diagram runs into, else None),
    traced (how many gauges its system has) and stands_for. A system that cannot be laid out soundly is left out, with a sentence in `notes`.
    """
    trace, diagrams, notes = Trace(built, net), [], []

    def make(refs, flows_to=None):
        chosen, _, stands = choose(trace, refs)
        if len(chosen) < RULE["fewest"]:
            return None
        d = place(Tree(trace, chosen))
        foot = max((r for r, n in next_drawn(d).items() if n is None), key=lambda r: (_land(trace.gauges[r]), r))
        bad = problems(d, trace)
        if bad:
            notes.append(f"No diagram for the river past {trace.gauges[foot]['station_name']}: {bad[0]}" + (f", and {len(bad) - 1} more" if len(bad) > 1 else ""))
            return None
        rivers = list(d["branches"][0]["labels"].values())             # the last is the name at the mouth
        d.update(id=foot, name=rivers[-1] if rivers else short_name(trace.gauges[foot]["station_name"]), flows_to=flows_to, traced=len(refs), stands_for=stands)
        diagrams.append(d)
        return d

    for refs in systems(trace):
        d = make(refs)
        every = choose(trace, refs, most=len(refs))[0]
        if d is None or len(every) <= RULE["most"]:
            continue
        for b in Tree(trace, every).branches[1:]:              # the system did not fit: its big tributaries on their own as well
            if b["parent"]["parent"] is not None:
                continue
            above = [r for r in refs if b["line"] in trace.paths[r]]
            if len([r for r in every if r in above]) >= RULE["own"]:
                make(above, flows_to=d["name"])
    tell_apart(diagrams, {r: g["station_name"] for r, g in trace.gauges.items()})
    return diagrams, notes


COLUMNS = ("diagram_id", "diagram_name", "flows_to", "gauges_traced", "width", "height", "branch", "branch_y", "branch_x0", "joins_branch", "join_x", "bank",
           "station_reference", "stop_x", "river_label", "stands_for")


def rows(diagrams):
    """One tuple per gauge on a diagram, in the order of COLUMNS. What belongs to a branch or a diagram is repeated on each of its gauges."""
    return [(d["id"], d["name"], d["flows_to"], d["traced"], d["w"], d["h"], b["n"], b["y"], b["x0"], b["to"], b["at"], None if b["to"] is None else "left" if b["left"] else "right",
             r, x, b["labels"].get(r), ",".join(d["stands_for"][r]) or None) for d in diagrams for b in d["branches"] for r, x in b["stops"].items()]
