"""Lazy players: shortcuts a player could use without thinking, scored the way the game scores.

Used by pipeline.days (to pick scored sets that blunt them) and pipeline.validate (to measure them on the
day files). Each player sees only what the screen shows before the answer (the reasons' words and the
cards), plus, for "read the reasons", which way each reason points (a fair stand-in for a reader who
takes each fact at its word).

A question is described by a small dict ("view"):
  kind      "trade" | "fa" | "rule5"
  verdict   0..3 (Do it .. Walk away)
  key       accepted key inputs
  reasons   [{"f", "text", "dir"}] in screen order; dir +1 toward yes, -1 toward no, 0 neither
  minors_in, minors_out   prospects on the GET and GIVE sides (trades)

Points are on the game's scale for one question: 7 / 4 / 1 / 0 for the call, +3 for a key reason (10 max),
so a player's average x 10 is his score out of 100.
"""
from __future__ import annotations

import re

CALL_POINTS = (7, 4, 1, 0)
KEY_POINTS = 3
LEAN_YES, LEAN_NO = 1, 2
ORDER_A = {"trade": ("age", "talent", "control", "risk", "money"),
           "fa": ("price", "length", "risk", "age", "race"),
           "rule5": ("risk", "age", "race", "roster")}
COMMON_KEY = {"trade": "age", "fa": "price", "rule5": "risk"}
_NUM = re.compile(r"-?\d+(?:\.\d+)?")
_SCARY = re.compile(r"\b(best|worst|weakest|free agent)\b", re.I)


def points(view: dict, call: int, f: str | None) -> float:
    return CALL_POINTS[abs(int(call) - int(view["verdict"]))] + (KEY_POINTS if f in view["key"] else 0)


def call_points(view: dict, call: int) -> float:
    return CALL_POINTS[abs(int(call) - int(view["verdict"]))]


def _first_dir(R, want: int):
    for r in R:
        if r["dir"] == want:
            return r
    return R[0]


def players(view: dict) -> dict:
    """{player name: points on this question}."""
    R = view["reasons"]
    out = {}
    for c, name in enumerate(("always Do it", "always Lean yes", "always Lean no", "always Walk away")):
        out[name] = points(view, c, R[0]["f"])
    out["random"] = (sum(CALL_POINTS[abs(c - view["verdict"])] for c in range(4)) / 4
                     + KEY_POINTS * sum(1 for r in R if r["f"] in view["key"]) / len(R))
    first = R[0]
    out["first reason"] = points(view, LEAN_YES if first["dir"] >= 0 else LEAN_NO, first["f"])
    s = sum(r["dir"] for r in R)
    call = LEAN_YES if s >= 0 else LEAN_NO
    out["read the reasons"] = points(view, call, _first_dir(R, 1 if call == LEAN_YES else -1)["f"])
    mt = next((r for r in R if r["f"] in ("money", "talent", "price")), R[0])
    out["money or talent"] = points(view, LEAN_YES if mt["dir"] >= 0 else LEAN_NO, mt["f"])

    def biggest(r):
        n = [abs(float(x)) for x in _NUM.findall(r["text"])]
        return max(n) if n else -1.0
    big = max(R, key=biggest)
    out["biggest number"] = points(view, LEAN_YES if big["dir"] >= 0 else LEAN_NO, big["f"])
    sc = next((r for r in R if _SCARY.search(r["text"])), R[0])
    out["best/worst words"] = points(view, LEAN_NO if re.search(r"worst|weakest", sc["text"], re.I) else LEAN_YES,
                                     sc["f"])
    order = ORDER_A.get(view["kind"], ())
    pick = next((r for o in order for r in R if r["f"] == o), R[0])
    out["(a) commonest-key order"] = points(view, LEAN_YES if pick["dir"] >= 0 else LEAN_NO, pick["f"])
    # the 15 December review's rule players: contract length and "yes to trades", then the opening words of
    # the money and talent reasons (no cards read)
    out["(r1) contract length / yes to trades"] = points(view, *_r1(view))
    out["(r2) r1 + money and talent wording"] = points(view, *_r2(view))
    out["(r3) r2 + 'You lost N games'"] = points(view, *_r3(view))
    # the 15 December check's player: on a trade, do more of the reasons talk about the man you get or the man
    # leaving? (each reason names the man its input turns on, so the count can track the call)
    for strong in (False, True):
        out[f"(s) side the reasons talk about{', strong' if strong else ''}"] = points(view, *_side_call(view, strong))
    if view["kind"] == "trade":
        mi, mo = view.get("minors_in", 0), view.get("minors_out", 0)
        shape_call = LEAN_YES if mi > mo else LEAN_NO if mo > mi else LEAN_YES
        out["(b) deal shape"] = points(view, shape_call, R[0]["f"])
        out["(c) Lean yes + age / Lean no + price"] = points(view, LEAN_YES, "age")
    else:
        out["(b) deal shape"] = points(view, LEAN_YES, R[0]["f"])
        out["(c) Lean yes + age / Lean no + price"] = points(view, LEAN_NO, "price")
    return out


_NEWMAN = re.compile(r"^(Your new|The two .* you get|Two of the .* you get|You get)|\bnew\b|\byou get\b|\bcoming in\b", re.I)
_LEAVING = re.compile(r"\bleaving\b|\byou give\b|\bgoing out\b", re.I)


def side_count(view) -> tuple:
    """(reasons that name only a man you get, reasons that name only a man leaving)."""
    n = o = 0
    for r in view["reasons"]:
        a, b = bool(_NEWMAN.search(r["text"])), bool(_LEAVING.search(r["text"]))
        n += a and not b
        o += b and not a
    return n, o


def _side_call(view, strong: bool):
    if view["kind"] != "trade":
        p, rc = _has(view, "price"), _has(view, "race")
        call = LEAN_YES
        if (p and "WAR last year" in p["text"]) or (rc and rc["text"].startswith("You lost")) \
                or int(view.get("years") or 1) >= 4:
            call = LEAN_NO
        return call, _pick(view, "price", "length")
    n, o = side_count(view)
    if n > o:
        call = 0 if strong and n - o >= 2 else LEAN_YES
    elif o > n:
        call = 3 if strong and o - n >= 2 else LEAN_NO
    else:
        call = LEAN_YES
    t = _has(view, "talent")
    return call, ("talent" if t and t["text"].startswith("WAR last year") else _pick(view, "talent", "age"))


def _has(view, f):
    return next((r for r in view["reasons"] if r["f"] == f), None)


def _pick(view, *order):
    return next((o for o in order if _has(view, o)), view["reasons"][0]["f"])


def _r1(view):
    if view["kind"] == "fa":
        yrs = int(view.get("years") or 1)
        if yrs >= 3:
            return 3, _pick(view, "length", "price")
        if yrs == 2:
            return 2, _pick(view, "price", "length")
        return 1, _pick(view, "price", "risk")
    return 1, _pick(view, "talent", "age")


# the 15 December reviewer's R2, carried over to the shortened wording ("The man leaving", "The newcomer")
_OUT_MONEY = re.compile(r"^(the man you give|the man leaving|the \w+ leaving|your man) is paid", re.I)
_IN_MONEY = re.compile(r"paid (near|below)", re.I)


def _r2(view):
    if view["kind"] != "trade":
        return _r1(view)
    m, t = _has(view, "money"), _has(view, "talent")
    if m and _OUT_MONEY.search(m["text"]):
        return 2, _pick(view, "talent", "age")
    if m and _IN_MONEY.search(m["text"]) and not re.match(r"^(the |pay:|both|everyone you get)", m["text"], re.I):
        return 0, _pick(view, "talent", "age")
    if m and m["text"].lower().startswith("everyone you give up is paid below"):
        return 0, _pick(view, "talent", "age")
    if t and t["text"].startswith("You get the deal's"):
        return 0, "talent"
    if t and t["text"].startswith("You give up the"):
        return 2, "talent"
    return 1, _pick(view, "talent", "age")


def _r3(view):
    """R2 plus: a one-year signing by a club whose race reason says it lost N games -> Lean no."""
    c, f = _r2(view)
    if view["kind"] == "fa" and int(view.get("years") or 1) == 1:
        r = _has(view, "race")
        if r and r["text"].startswith("You lost"):
            return 2, f
    return c, f


# ------------------------------------------------------------------ a wording model, fitted on half the days
def _tokens(view) -> list:
    t = [f"kind={view['kind']}"]
    if view["kind"] == "fa":
        t.append(f"years={min(int(view.get('years') or 1), 4)}")
    if view["kind"] == "trade":
        t.append(f"shape={'in' if view.get('minors_in', 0) > view.get('minors_out', 0) else 'out' if view.get('minors_out', 0) > view.get('minors_in', 0) else 'even'}")
        n, o = side_count(view)                      # which side the reasons talk about (15 December check)
        t.append(f"side={max(-2, min(2, n - o))}")
    for i, r in enumerate(view["reasons"]):
        words = re.sub(r"-?\d+(?:\.\d+)?½?", "#", r["text"].lower()).split()[:3]
        t.append(f"offer={r['f']}")
        t.append(f"pos{i}={r['f']}")
        t.append(f"{r['f']}:{' '.join(words)}")
        a, b = bool(_NEWMAN.search(r["text"])), bool(_LEAVING.search(r["text"]))
        t.append(f"{r['f']}:about={'both' if a and b else 'in' if a else 'out' if b else 'none'}")
    return t


class WordModel:
    """Naive Bayes over the four calls from the question's kind, contract length, deal shape, which inputs are
    offered and in what order, and the first three words of each reason; the reason is the offered input most
    often a key in training. A stand-in for a player who learns the game's tells without reading the cards."""

    def fit(self, views: list) -> "WordModel":
        from collections import Counter, defaultdict
        self.prior = Counter(int(v["verdict"]) for v in views)
        self.tok = defaultdict(Counter)
        self.keyrate = defaultdict(lambda: [0, 0])
        for v in views:
            for t in set(_tokens(v)):
                self.tok[t][int(v["verdict"])] += 1
            for r in v["reasons"]:
                kr = self.keyrate[(v["kind"], r["f"])]
                kr[0] += r["f"] in v["key"]
                kr[1] += 1
        self.n = len(views)
        return self

    def predict(self, view: dict) -> tuple:
        import math
        best = None
        probs = []
        for c in range(4):
            lp = math.log((self.prior[c] + 1) / (self.n + 4))
            for t in set(_tokens(view)):
                cnt = self.tok.get(t)
                if not cnt:
                    continue
                lp += math.log((cnt[c] + 1) / (self.prior[c] + 2))
            probs.append(lp)
        m = max(probs)
        ps = [math.exp(x - m) for x in probs]
        z = sum(ps)
        ps = [x / z for x in ps]
        for call in range(4):        # the call with the most expected points
            e = sum(ps[v] * CALL_POINTS[abs(call - v)] for v in range(4))
            if best is None or e > best[0]:
                best = (e, call)
        f = max(view["reasons"], key=lambda r: (lambda kr: (kr[0] + 0.5) / (kr[1] + 1))(
            self.keyrate.get((view["kind"], r["f"]), [0, 0])))["f"]
        return best[1], f


MODEL_NAME = "(m) wording model"
SIDE_MODEL_NAME = "(l) side model"
_INPUTS = ("talent", "need", "race", "control", "money", "age", "risk", "price", "length")


def _side_features(view) -> list:
    """The 15 December check's held-out player: for each input whether it is offered and whether its reason names
    a man you get, a man leaving or both; the counts of each; the kind; for signings the years and two openings."""
    R = view["reasons"]
    f = [view["kind"] == "trade", view["kind"] == "fa"]
    for inp in _INPUTS:
        r = next((x for x in R if x["f"] == inp), None)
        a = bool(r and _NEWMAN.search(r["text"]))
        b = bool(r and _LEAVING.search(r["text"]))
        f += [r is not None, a and not b, b and not a, a and b]
    n, o = side_count(view)
    f += [n, o, n - o]
    if view["kind"] == "fa":
        p, rc = _has(view, "price"), _has(view, "race")
        f += [int(view.get("years") or 1), bool(p and "WAR last year" in p["text"]),
              bool(rc and rc["text"].startswith("You lost")), bool(rc and "postseason" in rc["text"])]
    else:
        f += [0, 0, 0, 0]
    return [float(x) for x in f]


class SideModel:
    """A four-call logistic regression on _side_features (numpy, L2), and the offered input most often a key in
    training as its reason. The call is the one with the most expected points."""

    def fit(self, views: list, l2: float = 1.0, steps: int = 400, lr: float = 0.5) -> "SideModel":
        import numpy as np
        from collections import Counter
        X = np.array([_side_features(v) for v in views])
        y = np.array([int(v["verdict"]) for v in views])
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-9
        Z = np.hstack([(X - self.mu) / self.sd, np.ones((len(X), 1))])
        W = np.zeros((Z.shape[1], 4))
        Y = np.eye(4)[y]
        for _ in range(steps):
            L = Z @ W
            L -= L.max(1, keepdims=True)
            P = np.exp(L)
            P /= P.sum(1, keepdims=True)
            grad = Z.T @ (P - Y) / len(Z) + l2 * W / len(Z)
            W -= lr * grad
        self.W = W
        self.order = {}
        for kind in ("trade", "fa", "rule5"):
            c = Counter(k for v in views if v["kind"] == kind for k in v["key"])
            self.order[kind] = [k for k, _ in c.most_common()]
        return self

    def predict(self, view: dict) -> tuple:
        import numpy as np
        z = np.append((np.array(_side_features(view)) - self.mu) / self.sd, 1.0)
        L = z @ self.W
        P = np.exp(L - L.max())
        P /= P.sum()
        e = [sum(P[v] * CALL_POINTS[abs(c - v)] for v in range(4)) for c in range(4)]
        call = int(np.argmax(e))
        offered = {r["f"] for r in view["reasons"]}
        f = next((k for k in self.order.get(view["kind"], []) if k in offered), view["reasons"][0]["f"])
        return call, f


def heldout(views_by_day: dict, model=None) -> dict:
    """A model (the wording model unless given) fitted on one half of the days and scored on the other, four
    ways: odd and even days, first and second half (out of 100)."""
    model = model or WordModel
    odd = [v for d, vs in views_by_day.items() if d % 2 for v in vs]
    even = [v for d, vs in views_by_day.items() if not d % 2 for v in vs]
    mid = sorted(views_by_day)[len(views_by_day) // 2] if views_by_day else 0
    first = [v for d, vs in views_by_day.items() if d < mid for v in vs]
    second = [v for d, vs in views_by_day.items() if d >= mid for v in vs]
    out = {}
    for name, tr, te in (("fit odd, test even", odd, even), ("fit even, test odd", even, odd),
                         ("fit first half, test second", first, second), ("fit second half, test first", second, first)):
        if not tr or not te:
            continue
        m = model().fit(tr)
        out[name] = round(10 * sum(points(v, *m.predict(v)) for v in te) / len(te), 1)
    if out:
        out["average"] = round(sum(out.values()) / len(out), 1)
    return out


def read_gap(view: dict) -> float:
    """Call points of "read the reasons" minus call points of always Lean yes (the +5 check, game scale)."""
    s = sum(r["dir"] for r in view["reasons"])
    return call_points(view, LEAN_YES if s >= 0 else LEAN_NO) - call_points(view, LEAN_YES)


LIMIT = 55.0          # no lazy player may average above this (out of 100) over the scored sets
READ_GAP_LIMIT = 5.0  # "read the reasons" may not beat always Lean yes by more than this (out of 100)


def table(views: list) -> dict:
    """{player: average out of 100} over a list of views, plus the read gap."""
    if not views:
        return {}
    acc: dict = {}
    for v in views:
        for k, p in players(v).items():
            acc[k] = acc.get(k, 0.0) + p
    out = {k: round(10 * s / len(views), 1) for k, s in acc.items()}
    out["read gap vs always Lean yes"] = round(10 * sum(read_gap(v) for v in views) / len(views), 1)
    return out


def view_of(q: dict, ans: dict) -> dict:
    """A view from a day file's public question and its opened answer."""
    dirs = {r["f"]: r["dir"] for r in ans["reasons"]}
    R = [{"f": r["f"], "text": r["text"], "dir": dirs.get(r["f"], 0)} for r in q["reasons"]]
    v = {"kind": q["kind"], "verdict": ans["verdict"], "key": list(ans["key"]), "reasons": R}
    if q["kind"] == "fa":
        v["years"] = int(q["contract"]["years"])
    if q["kind"] == "trade":
        v["minors_in"] = sum(1 for c in q["get"] if c.get("type") == "prospect")
        v["minors_out"] = sum(1 for c in q["give"] if c.get("type") == "prospect")
    return v
