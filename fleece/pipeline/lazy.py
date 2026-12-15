"""Lazy players: shortcuts a player could use without thinking, scored the way the game scores.

Used by pipeline.days (to pick scored sets that blunt them) and pipeline.validate (to measure them on the
day files).

The call locks when it is tapped (site/config.json "lock_call", pass 4), so a lazy player is a PAIR:
  * a CALL RULE, which sees only what the question screen shows before the call: the club panel, the
    GET / GIVE row, the cards, the contract, the month. Each rule is one cue, no weighing, used in a strong
    form (Do it / Walk away) and a lean form (Lean yes / Lean no).
  * a REASON RULE, which sees everything, the four reasons and the player's own call included.
Every pairing of a call rule with a reason rule is scored on the scored sets, and none may average above
LIMIT (55 of 100). One reason rule is a model (the key given the call and the reasons' wording), fitted on
half of the days and scored on the other half, four ways.

For information only, with no limit:
  * a held-out model that WEIGHS the card (kind, month, men and prospects each way, ages, last-season WAR in
    and out, control and pay, the club's record and strong / weak spots, contract years and pay-as-wins).
    That is playing the game, not dodging it; its score says how much of the sharp call can be read off the
    question screen before the reasons.
  * "only if the call could be changed": the old players that read the reasons to choose the call (read the
    reasons, the two side players, the side model, the wording model's call). With lock_call true none of
    them is possible in the app.

A question is described by a small dict ("view"):
  kind      "trade" | "fa" | "rule5"
  verdict   0..3 (Do it .. Walk away)
  key       accepted key inputs
  reasons   [{"f", "text", "dir"}] in screen order; dir +1 toward yes, -1 toward no, 0 neither
  card      what the question screen shows before the call (card_facts)
  minors_in, minors_out, years   (kept for the older players)

Points are on the game's scale for one question: 7 / 4 / 1 / 0 for the call, +3 for a key reason (10 max),
so a player's average x 10 is his score out of 100.
"""
from __future__ import annotations

import math
import re

CALL_POINTS = (7, 4, 1, 0)
KEY_POINTS = 3
DO_IT, LEAN_YES, LEAN_NO, WALK = 0, 1, 2, 3
LIMIT = 55.0          # no pairing may average above this (out of 100) over the scored sets
HELDOUT_MIN_TEST = 100  # questions in a held-out split's test half before the limit applies to it
READ_GAP_LIMIT = 5.0  # kept for the information table only (the call is locked, so it is no longer a limit)
_NUM = re.compile(r"-?\d+(?:\.\d+)?")
_NEWMAN = re.compile(r"^(Your new|The two .* you get|Two of the .* you get|You get)|\bnew\b|\byou get\b|\bcoming in\b", re.I)
_LEAVING = re.compile(r"\bleaving\b|\byou give\b|\bgoing out\b", re.I)
_CTRL = re.compile(r"Yours for (\d+) seasons|Yours: this season \+ (\d+) more|Free agent after (?:next|this) season")
_PAYW = re.compile(r"like an? (\d+(?:\.\d+)?)-win player")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")


def points(view: dict, call: int, f: str | None) -> float:
    return CALL_POINTS[abs(int(call) - int(view["verdict"]))] + (KEY_POINTS if f in view["key"] else 0)


def call_points(view: dict, call: int) -> float:
    return CALL_POINTS[abs(int(call) - int(view["verdict"]))]


# ------------------------------------------------------------------ what the question screen shows
def _ctrl(c: dict) -> int:
    m = _CTRL.search(c.get("control") or "")
    if not m:
        return 0
    if m.group(1):
        return int(m.group(1))
    if m.group(2):
        return int(m.group(2)) + 1
    return 1


def _last_war(c: dict) -> float:
    for ln in c.get("lines") or []:
        if ln.get("label") == "Last season":
            return float(ln["war"]) if ln.get("played") and ln.get("war") is not None else 0.0
    return 0.0


def _pay_wins(c: dict) -> float | None:
    m = _PAYW.search(c.get("pay") or "")
    if m:
        return float(m.group(1))
    p = (c.get("pay") or "").lower()
    if "minimum" in p:
        return 0.3
    if "below market" in p:
        return 0.6
    return None


def card_facts(q: dict) -> dict:
    """The numbers a player can read off the question screen before the call (no reason text)."""
    club = q.get("club") or {}
    w, l = club.get("w"), club.get("l")
    st = (club.get("strip") or {}).get("cells") or []
    out = {"month": club.get("month") or "", "in_season": bool(club.get("in_season")),
           "w": w, "l": l, "wpct": (w / (w + l)) if w is not None and l is not None and w + l else 0.5,
           "strong": sum(1 for c in st if c.get("band") == "strong"),
           "weak": sum(1 for c in st if c.get("band") == "weak")}
    if q.get("kind") == "trade":
        sides = {"in": q.get("get", []), "out": q.get("give", [])}
    else:
        sides = {"in": [q.get("player") or {}], "out": []}
    for s, cs in sides.items():
        mlb = [c for c in cs if c.get("type") == "mlb"]
        ages = [c["age"] for c in cs if c.get("age") is not None]
        out[f"n_{s}"] = len(cs)
        out[f"mlb_{s}"] = len(mlb)
        out[f"pros_{s}"] = sum(1 for c in cs if c.get("type") == "prospect")
        out[f"war_{s}"] = sum(_last_war(c) for c in mlb)
        out[f"age_{s}"] = sum(ages) / len(ages) if ages else None
        out[f"ctrl_{s}"] = sum(_ctrl(c) for c in mlb)
        pw = [_pay_wins(c) for c in mlb]
        out[f"pay_{s}"] = sum(x for x in pw if x is not None)
        out[f"career_{s}"] = sum(float(c.get("career_war") or 0.0) for c in mlb)
    if q.get("kind") == "fa":
        past = [ln for ln in ((q.get("player") or {}).get("lines") or []) if ln.get("label") in
                ("Last season", "2 seasons ago", "3 seasons ago")]
        out["war_min_in"] = min((float(ln["war"]) if ln.get("played") and ln.get("war") is not None else 0.0)
                                for ln in past) if past else 0.0
    ct = q.get("contract") or {}
    out["years"] = int(ct.get("years") or 0)
    out["paid_wins"] = float(ct.get("paid_wins") or 0.0)
    return out


# ------------------------------------------------------------------ call rules: one cue each, question screen only
def _cue_shape(v):
    c = v["card"]
    if v["kind"] != "trade":
        return 1
    return 1 if c["pros_in"] >= c["pros_out"] else -1


def _cue_war(v):
    c = v["card"]
    if v["kind"] != "trade":
        return 1
    return 1 if c["war_in"] >= c["war_out"] else -1


def _cue_younger(v):
    c = v["card"]
    if v["kind"] != "trade" or c["age_in"] is None or c["age_out"] is None:
        return 1
    return 1 if c["age_in"] <= c["age_out"] else -1


def _cue_control(v):
    c = v["card"]
    if v["kind"] != "trade":
        return 1
    return 1 if c["ctrl_in"] >= c["ctrl_out"] else -1


def _cue_control_pros(v):
    """The same cue counted another way (pass 4 check): a prospect as six seasons, and a tie says no."""
    c = v["card"]
    if v["kind"] != "trade":
        return 1
    return 1 if c["ctrl_in"] + 6 * c["pros_in"] > c["ctrl_out"] + 6 * c["pros_out"] else -1


def _cue_men(v):
    c = v["card"]
    if v["kind"] != "trade":
        return 1
    return 1 if c["n_in"] >= c["n_out"] else -1


def _cue_below_all(v):
    """Pass 4 check: pay below every one of the seasons on his card says yes."""
    c = v["card"]
    if v["kind"] != "fa":
        return 1
    return 1 if c["paid_wins"] < c.get("war_min_in", 0.0) else -1


def _cue_winning(v):
    c = v["card"]
    return 1 if (c["w"] or 0) >= (c["l"] or 0) else -1


def _cue_cheap(v):
    c = v["card"]
    if v["kind"] != "fa":
        return 1
    return 1 if c["paid_wins"] < c["war_in"] else -1


CUES = {
    "deal shape (more prospects in, yes)": _cue_shape,
    "kind (yes to trades, no to signings)": lambda v: 1 if v["kind"] == "trade" else -1,
    "kind (no to trades, yes to signings)": lambda v: -1 if v["kind"] == "trade" else 1,
    "more last-season WAR coming in, yes": _cue_war,
    "the younger side, yes": _cue_younger,
    "more seasons of control coming in, yes": _cue_control,
    "more seasons of control coming in (a prospect as six, a tie says no), yes": _cue_control_pros,
    "a winning club says yes": _cue_winning,
    "a cheap signing says yes": _cue_cheap,
    "more men coming in than leaving, yes": _cue_men,
    "pay below every season on his card says yes": _cue_below_all,
}


TRADE_CUES = ("deal shape (more prospects in, yes)", "more last-season WAR coming in, yes", "the younger side, yes",
              "more seasons of control coming in, yes",
              "more seasons of control coming in (a prospect as six, a tie says no), yes", "a winning club says yes",
              "more men coming in than leaving, yes")
SIGNING_CUES = ("a cheap signing says yes", "a winning club says yes", "pay below every season on his card says yes")
FIXED = {"Do it": DO_IT, "Lean yes": LEAN_YES, "Lean no": LEAN_NO, "Walk away": WALK}


def _part(name: str):
    """A rule for one kind: a fixed call, or '<cue>, lean' / '<cue>, strong'."""
    if name in FIXED:
        c = FIXED[name]
        return lambda v: c
    cue_name, form = name.rsplit(", ", 1)
    cue = CUES[cue_name]
    if form == "lean":
        return lambda v: LEAN_YES if cue(v) > 0 else LEAN_NO
    return lambda v: DO_IT if cue(v) > 0 else WALK


def call_rules() -> dict:
    """{name: fn(view) -> call}. Every pairing of a rule for trades with a rule for signings (Rule 5 picks follow
    the signing rule): a fixed call or one cue in its lean form (Lean yes / Lean no) or strong form (Do it / Walk
    away). Pass 4 check: a trade cue paired with "Lean no on every signing" scored 55 to 56 while the table held
    only the trade cue with a yes on signings, so every pairing is a rule. The older names are kept for the
    pairings they meant ("always Lean no", "the younger side, yes, lean", "kind (yes to trades, no to signings),
    strong", ...); the rest are named "trades: ...; signings: ..."."""
    yes = {"lean": "Lean yes", "strong": "Do it"}
    named = {}
    for f in FIXED:
        named[(f, f)] = f"always {f}"
    for form, (y, n) in (("lean", ("Lean yes", "Lean no")), ("strong", ("Do it", "Walk away"))):
        named[(y, n)] = f"kind (yes to trades, no to signings), {form}"
        named[(n, y)] = f"kind (no to trades, yes to signings), {form}"
        for c in TRADE_CUES:
            if c == "a winning club says yes":
                named[(f"{c}, {form}", f"{c}, {form}")] = f"{c}, {form}"
            else:
                named[(f"{c}, {form}", yes[form])] = f"{c}, {form}"
        named[(yes[form], f"a cheap signing says yes, {form}")] = f"a cheap signing says yes, {form}"
    trade_parts = list(FIXED) + [f"{c}, {form}" for c in TRADE_CUES for form in ("lean", "strong")]
    sign_parts = list(FIXED) + [f"{c}, {form}" for c in SIGNING_CUES for form in ("lean", "strong")]
    out = {}
    for tp in trade_parts:
        for sp in sign_parts:
            ft, fs = _part(tp), _part(sp)
            name = named.get((tp, sp)) or f"trades: {tp}; signings: {sp}"
            out[name] = (lambda ft, fs: lambda v: ft(v) if v["kind"] == "trade" else fs(v))(ft, fs)
    return out


CALL_RULES = call_rules()
RANDOM = "random call"


# ------------------------------------------------------------------ reason rules: see everything, the call too
class KeyOrder:
    """Offered inputs ranked by how often each is a key when offered, per kind (fitted on the views it scores:
    the hardest version of 'learn the commonest key')."""

    def fit(self, views: list) -> "KeyOrder":
        rate: dict = {}
        for v in views:
            for r in v["reasons"]:
                k = (v["kind"], r["f"])
                a = rate.setdefault(k, [0, 0])
                a[0] += r["f"] in v["key"]
                a[1] += 1
        self.rate = {k: (a[0] + 0.5) / (a[1] + 1) for k, a in rate.items()}
        return self

    def pick(self, v: dict) -> str:
        return max(v["reasons"], key=lambda r: self.rate.get((v["kind"], r["f"]), 0.0))["f"]


def _biggest(v, call):
    def big(r):
        n = [abs(float(x)) for x in _NUM.findall(r["text"])]
        return max(n) if n else -1.0
    return max(v["reasons"], key=big)["f"]


def _side_reason(v, call, order=None):
    """The reason about the side the call favours: a yes names a man you get, a no a man leaving (a signing has
    one man: the commonest key)."""
    if v["kind"] == "trade":
        want = _NEWMAN if call <= LEAN_YES else _LEAVING
        other = _LEAVING if call <= LEAN_YES else _NEWMAN
        for r in v["reasons"]:
            if want.search(r["text"]) and not other.search(r["text"]):
                return r["f"]
    return order.pick(v) if order else v["reasons"][0]["f"]


def reason_rules(order: KeyOrder) -> dict:
    return {"first reason": lambda v, c: v["reasons"][0]["f"],
            "commonest-key order": lambda v, c: order.pick(v),
            "the reason about the side the call favours": lambda v, c: _side_reason(v, c, order),
            "the reason with the biggest number": _biggest}


def _random_points(v, f) -> float:
    return sum(CALL_POINTS[abs(c - v["verdict"])] for c in range(4)) / 4 + (KEY_POINTS if f in v["key"] else 0)


def pair_name(call_rule: str, reason_rule: str) -> str:
    return f"{call_rule} + {reason_rule}"


def players(view: dict, order: KeyOrder | None = None) -> dict:
    """{pairing: points on this question} for every call rule with every reason rule (the model reason rule is
    scored by heldout_pairs)."""
    order = order or KeyOrder().fit([view])
    R = reason_rules(order)
    # a reason rule reads the call only as yes or no: pick once for each
    picks = {yes: {rn: rf(view, LEAN_YES if yes else LEAN_NO) for rn, rf in R.items()} for yes in (True, False)}
    out = {}
    for cn, cf in CALL_RULES.items():
        c = cf(view)
        pk = picks[c <= LEAN_YES]
        for rn in R:
            out[pair_name(cn, rn)] = points(view, c, pk[rn])
    for rn, rf in R.items():
        out[pair_name(RANDOM, rn)] = _random_points(view, rf(view, LEAN_YES))
    return out


# ------------------------------------------------------------------ the held-out reason model
def _rtokens(v, r, call) -> list:
    words = re.sub(r"-?\d+(?:\.\d+)?½?", "#", r["text"].lower()).split()
    a, b = bool(_NEWMAN.search(r["text"])), bool(_LEAVING.search(r["text"]))
    about = "both" if a and b else "in" if a else "out" if b else "none"
    yes = "yes" if call <= LEAN_YES else "no"
    base = [f"f={r['f']}", f"f={r['f']}|kind={v['kind']}", f"f={r['f']}|call={yes}",
            f"f={r['f']}|about={about}|call={yes}", f"{r['f']}:{' '.join(words[:3])}",
            f"{r['f']}:{' '.join(words[:3])}|call={yes}", f"n={len(v['reasons'])}|f={r['f']}"]
    return base


class ReasonModel:
    """Naive Bayes on each offered reason: is it a key, given its input, its opening words, which side it names,
    the kind and the player's own call (yes or no). Picks the offered reason most likely to be a key."""

    def fit(self, views: list, call_of) -> "ReasonModel":
        from collections import Counter, defaultdict
        self.tok = defaultdict(Counter)
        self.prior = Counter()
        for v in views:
            c = call_of(v)
            for r in v["reasons"]:
                y = int(r["f"] in v["key"])
                self.prior[y] += 1
                for t in _rtokens(v, r, c):
                    self.tok[t][y] += 1
        return self

    def pick(self, v, call) -> str:
        n = sum(self.prior.values()) or 1
        best = None
        for r in v["reasons"]:
            lp = [math.log((self.prior[y] + 1) / (n + 2)) for y in (0, 1)]
            for t in _rtokens(v, r, call):
                cnt = self.tok.get(t)
                if not cnt:
                    continue
                for y in (0, 1):
                    lp[y] += math.log((cnt[y] + 1) / (self.prior[y] + 2))
            s = lp[1] - lp[0]
            if best is None or s > best[0]:
                best = (s, r["f"])
        return best[1]


MODEL_REASON = "held-out reason model"


def fit_reason_model(views: list, call_of, cache: dict | None = None, tag="") -> "ReasonModel":
    """ReasonModel().fit(views, call_of), shared between call rules that say yes and no on the same views (the
    model reads the call only as yes or no), so 128 call rules need far fewer fits."""
    if cache is None:
        return ReasonModel().fit(views, call_of)
    sig = (tag, len(views), tuple(call_of(v) <= LEAN_YES for v in views))
    if sig not in cache:
        cache[sig] = ReasonModel().fit(views, call_of)
    return cache[sig]


def _splits(views_by_day: dict):
    odd = [v for d, vs in views_by_day.items() if d % 2 for v in vs]
    even = [v for d, vs in views_by_day.items() if not d % 2 for v in vs]
    mid = sorted(views_by_day)[len(views_by_day) // 2] if views_by_day else 0
    first = [v for d, vs in views_by_day.items() if d < mid for v in vs]
    second = [v for d, vs in views_by_day.items() if d >= mid for v in vs]
    return (("fit odd, test even", odd, even), ("fit even, test odd", even, odd),
            ("fit first half, test second", first, second), ("fit second half, test first", second, first))


def heldout_pairs(views_by_day: dict) -> dict:
    """{pairing (call rule + held-out reason model): {split: score, 'worst': ...}}."""
    out = {}
    cache: dict = {}
    for cn, cf in list(CALL_RULES.items()) + [(RANDOM, None)]:
        res = {}
        for name, tr, te in _splits(views_by_day):
            if not tr or not te:
                continue
            m = fit_reason_model(tr, cf or (lambda v: LEAN_YES), cache, name)
            if cf is None:
                s = sum(_random_points(v, m.pick(v, LEAN_YES)) for v in te)
            else:
                s = sum(points(v, cf(v), m.pick(v, cf(v))) for v in te)
            res[name] = round(10 * s / len(te), 1)
        if res:
            res["worst"] = max(res.values())
        out[pair_name(cn, MODEL_REASON)] = res
    return out


def table(views: list) -> dict:
    """{pairing: average out of 100} over a list of views (the reason rules' key order fitted on the same
    views)."""
    if not views:
        return {}
    order = KeyOrder().fit(views)
    acc: dict = {}
    for v in views:
        for k, p in players(v, order).items():
            acc[k] = acc.get(k, 0.0) + p
    return {k: round(10 * s / len(views), 1) for k, s in acc.items()}


def view_of(q: dict, ans: dict) -> dict:
    """A view from a day file's public question and its opened answer."""
    dirs = {r["f"]: r["dir"] for r in ans["reasons"]}
    R = [{"f": r["f"], "text": r["text"], "dir": dirs.get(r["f"], 0)} for r in q["reasons"]]
    v = {"kind": q["kind"], "verdict": ans["verdict"], "key": list(ans["key"]), "reasons": R, "card": card_facts(q)}
    if q["kind"] == "fa":
        v["years"] = int(q["contract"]["years"])
    if q["kind"] == "trade":
        v["minors_in"] = sum(1 for c in q["get"] if c.get("type") == "prospect")
        v["minors_out"] = sum(1 for c in q["give"] if c.get("type") == "prospect")
    return v


# ------------------------------------------------------------------ for information: a model that weighs the card
def card_vector(v: dict) -> list:
    c = v["card"]
    m = MONTHS.index(c["month"]) if c["month"] in MONTHS else 0
    f = [v["kind"] == "trade", v["kind"] == "fa", c["in_season"], m in (6, 7), m in (10, 11, 0, 1),
         c["wpct"], c["strong"], c["weak"]]
    for s in ("in", "out"):
        f += [c[f"n_{s}"], c[f"mlb_{s}"], c[f"pros_{s}"], c[f"war_{s}"], (c[f"age_{s}"] or 0.0) / 10,
              c[f"ctrl_{s}"], c[f"pay_{s}"], c[f"career_{s}"] / 10]
    f += [c["war_in"] - c["war_out"], c["ctrl_in"] - c["ctrl_out"], c["years"], c["paid_wins"],
          c["war_in"] - c["paid_wins"] if v["kind"] == "fa" else 0.0]
    return [float(x) for x in f]


class CardModel:
    """A four-call logistic regression on card_vector (numpy, L2); the call with the most expected points."""

    def fit(self, views: list, l2: float = 1.0, steps: int = 500, lr: float = 0.5) -> "CardModel":
        import numpy as np
        X = np.array([card_vector(v) for v in views])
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
            W -= lr * (Z.T @ (P - Y) / len(Z) + l2 * W / len(Z))
        self.W = W
        return self

    def call(self, v: dict) -> int:
        import numpy as np
        z = np.append((np.array(card_vector(v)) - self.mu) / self.sd, 1.0)
        L = z @ self.W
        P = np.exp(L - L.max())
        P /= P.sum()
        e = [sum(P[t] * CALL_POINTS[abs(c - t)] for t in range(4)) for c in range(4)]
        return int(np.argmax(e))


def card_model_heldout(views_by_day: dict) -> dict:
    """For information: the card model's call points (out of 70) per kind, and with the commonest-key reason
    (out of 100), fitted on half the days and scored on the other half, four ways."""
    out = {}
    for name, tr, te in _splits(views_by_day):
        if not tr or not te:
            continue
        m = CardModel().fit(tr)
        order = KeyOrder().fit(tr)
        for kind in ("trade", "fa", "all"):
            T = [v for v in te if kind == "all" or v["kind"] == kind]
            if not T:
                continue
            calls = [m.call(v) for v in T]
            out.setdefault(kind, {})[name] = {
                "call only (of 70)": round(10 * sum(call_points(v, c) for v, c in zip(T, calls)) / len(T), 1),
                "with commonest-key reason (of 100)": round(10 * sum(points(v, c, order.pick(v)) for v, c in zip(T, calls)) / len(T), 1)}
    return out


# ------------------------------------------------------------------ for information: only if the call could be changed
def _first_dir(R, want: int):
    for r in R:
        if r["dir"] == want:
            return r
    return R[0]


def side_count(view) -> tuple:
    """(reasons that name only a man you get, reasons that name only a man leaving)."""
    n = o = 0
    for r in view["reasons"]:
        a, b = bool(_NEWMAN.search(r["text"])), bool(_LEAVING.search(r["text"]))
        n += a and not b
        o += b and not a
    return n, o


def read_gap(view: dict) -> float:
    """Call points of "read the reasons" minus call points of always Lean yes (game scale)."""
    s = sum(r["dir"] for r in view["reasons"])
    return call_points(view, LEAN_YES if s >= 0 else LEAN_NO) - call_points(view, LEAN_YES)


def readers(view: dict) -> dict:
    """The players that read the reasons before choosing the call: possible only when the call can be changed
    after the reasons appear (lock_call false)."""
    R = view["reasons"]
    out = {}
    s = sum(r["dir"] for r in R)
    call = LEAN_YES if s >= 0 else LEAN_NO
    out["read the reasons"] = points(view, call, _first_dir(R, 1 if call == LEAN_YES else -1)["f"])
    first = R[0]
    out["first reason, its way"] = points(view, LEAN_YES if first["dir"] >= 0 else LEAN_NO, first["f"])
    if view["kind"] == "trade":
        n, o = side_count(view)
        for strong in (False, True):
            if n > o:
                c = DO_IT if strong and n - o >= 2 else LEAN_YES
            elif o > n:
                c = WALK if strong and o - n >= 2 else LEAN_NO
            else:
                c = LEAN_YES
            out[f"side the reasons talk about{', strong' if strong else ''}"] = points(view, c, R[0]["f"])
    else:
        out["side the reasons talk about"] = out["side the reasons talk about, strong"] = points(view, LEAN_YES, R[0]["f"])
    return out


def _wtokens(view) -> list:
    t = [f"kind={view['kind']}"]
    if view["kind"] == "fa":
        t.append(f"years={min(int(view.get('years') or 1), 4)}")
    if view["kind"] == "trade":
        n, o = side_count(view)
        t.append(f"side={max(-2, min(2, n - o))}")
    for i, r in enumerate(view["reasons"]):
        words = re.sub(r"-?\d+(?:\.\d+)?½?", "#", r["text"].lower()).split()[:3]
        t += [f"offer={r['f']}", f"pos{i}={r['f']}", f"{r['f']}:{' '.join(words)}"]
        a, b = bool(_NEWMAN.search(r["text"])), bool(_LEAVING.search(r["text"]))
        t.append(f"{r['f']}:about={'both' if a and b else 'in' if a else 'out' if b else 'none'}")
    return t


class WordModel:
    """Naive Bayes over the four calls from the reasons' wording (possible only if the call can be changed)."""

    def fit(self, views: list) -> "WordModel":
        from collections import Counter, defaultdict
        self.prior = Counter(int(v["verdict"]) for v in views)
        self.tok = defaultdict(Counter)
        for v in views:
            for t in set(_wtokens(v)):
                self.tok[t][int(v["verdict"])] += 1
        self.n = len(views)
        self.order = KeyOrder().fit(views)
        return self

    def predict(self, view: dict) -> tuple:
        probs = []
        for c in range(4):
            lp = math.log((self.prior[c] + 1) / (self.n + 4))
            for t in set(_wtokens(view)):
                cnt = self.tok.get(t)
                if cnt:
                    lp += math.log((cnt[c] + 1) / (self.prior[c] + 2))
            probs.append(lp)
        m = max(probs)
        ps = [math.exp(x - m) for x in probs]
        z = sum(ps)
        e = [sum(ps[t] / z * CALL_POINTS[abs(c - t)] for t in range(4)) for c in range(4)]
        return e.index(max(e)), self.order.pick(view)


def readers_table(views: list, views_by_day: dict | None = None) -> dict:
    """For information only, no limit: what the reason readers would score if the call could be changed."""
    if not views:
        return {}
    acc: dict = {}
    for v in views:
        for k, p in readers(v).items():
            acc[k] = acc.get(k, 0.0) + p
    out = {k: round(10 * s / len(views), 1) for k, s in acc.items()}
    out["read gap vs always Lean yes"] = round(10 * sum(read_gap(v) for v in views) / len(views), 1)
    if views_by_day:
        res = []
        for _name, tr, te in _splits(views_by_day):
            if tr and te:
                m = WordModel().fit(tr)
                res.append(round(10 * sum(points(v, *m.predict(v)) for v in te) / len(te), 1))
        if res:
            out["wording model's call, held out (worst of four)"] = max(res)
    return out
