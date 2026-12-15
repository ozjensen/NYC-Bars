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
    if view["kind"] == "trade":
        mi, mo = view.get("minors_in", 0), view.get("minors_out", 0)
        shape_call = LEAN_YES if mi > mo else LEAN_NO if mo > mi else LEAN_YES
        out["(b) deal shape"] = points(view, shape_call, R[0]["f"])
        out["(c) Lean yes + age / Lean no + price"] = points(view, LEAN_YES, "age")
    else:
        out["(b) deal shape"] = points(view, LEAN_YES, R[0]["f"])
        out["(c) Lean yes + age / Lean no + price"] = points(view, LEAN_NO, "price")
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
    if q["kind"] == "trade":
        v["minors_in"] = sum(1 for c in q["get"] if c.get("type") == "prospect")
        v["minors_out"] = sum(1 for c in q["give"] if c.get("type") == "prospect")
    return v
