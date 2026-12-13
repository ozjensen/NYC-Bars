"""Grade every move in the data and decide which ones are fit to be game questions.

Run:  python -m pipeline.pool      -> data/derived/pool.pkl  (+ prints the counts)

A record per decision: the process grade (grade.py), the actual result
(realized.py), and `ok` / `why_not` saying whether it qualifies for the daily game.
"""
from __future__ import annotations

import hashlib
import pickle
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import fit, grade, market, moves, players, realized, seasons, sources

OUT = sources.DERIVED / "pool.pkl"

TRADE_BLOCKERS = {"multi_team", "void", "cash", "other_consid", "ptbnl_open", "bad_date", "one_sided",
                  "no_players_one_way", "unmapped"}
MIN_TRADE_SCALE = 1.5          # wins of total value changing hands: below this nobody would care
MIN_MLB_SHARE = 0.60           # "most of the value sits with players who have a big-league track record"
MAX_TOKENS = 3
MAX_ASSETS = 7
# note: "did not play in year one" is deliberately NOT a blocker: that would be choosing questions by how
# they turned out
FA_BLOCKERS = {"no_salary", "never_played", "bad_date", "in_season", "lower_bound", "long_unverified",
               "split_at_pay_reset", "near_minimum", "midseason_grant", "late_grant", "club_control_risk"}
MIN_FA_PAID_WINS = 0.75        # paid like at least a three-quarter-win player
MIN_TRACK = 0.30               # at least this much big-league playing time (full seasons) in the last three


@dataclass
class Decision:
    id: str
    kind: str                 # trade / fa / rule5
    date: pd.Timestamp
    team: str
    grade: grade.Grade
    result: dict
    ok: bool
    why_not: list = field(default_factory=list)
    source: object = None     # the Trade, or the deal / pick dict
    interest: float = 0.0     # used to order the pool: bigger, clearer decisions first


def side_for(tid: int) -> int:
    """Which club the player is put in charge of: fixed per trade, effectively random."""
    return int(hashlib.sha256(f"side-{tid}".encode()).hexdigest(), 16) % 2


# A question should be about somebody. A trade qualifies as "established" when at least one man in it either
# had a 2-WAR season in the last three (a solid regular) or projects for 1.5 WAR in a full season.
MIN_RECENT_WAR = 2.0
MIN_HEADLINE_PROJ = 1.5
FRINGE = "no established player in the deal"


def substance(g) -> dict:
    """How much of a 'name' the best player in the decision is, from what was known on the day:
    his best season of the last three, his career, and his best projected full season."""
    from . import projection
    recent, career, proj = 0.0, 0.0, 0.0
    for v in g.gets + g.gives:
        st = v.state
        if st is None or not st.debuted:
            continue
        recent = max([recent] + [projection.war162(l) for l in st.past if l.played])
        career = max(career, st.career_war)
        if v.proj:
            left = max(1.0 - st.frac_played, 0.15) if st.in_season else 1.0
            proj = max([proj, v.proj[0] / left] + list(v.proj[1:]))
    return {"recent": float(recent), "career": float(career), "proj": float(proj)}


def interest_of(g) -> float:
    """Used to spread the big decisions evenly through the calendar: recent form plus a little for the career."""
    s = substance(g)
    return s["recent"] + s["career"] / 10.0 + s["proj"]


def _track(st) -> float:
    from . import projection
    return sum(projection.playing_time(l, st.kind) for l in st.past) + (
        projection.playing_time(st.current, st.kind) if st.current is not None else 0.0)


def trade_issues(tr, g) -> list:
    """Every reason this trade, from this chair, is NOT fit to be a game question (empty = fit)."""
    why = sorted(tr.flags & TRADE_BLOCKERS)
    vals = g.gets + g.gives
    tokens = [v for v in vals if v.kind != "mlb"]
    mlb = [v for v in vals if v.kind == "mlb"]
    mlb_share = sum(abs(v.value) for v in mlb) / g.scale if g.scale > 0 else 0.0
    pids = [v.asset.pid for v in vals if v.asset.pid]
    if len(pids) != len(set(pids)):
        why.append("same player on both sides")       # sent over, then sent back as the player to be named
    if not g.gets or not g.gives:
        why.append("one club gave nothing")
    if g.scale < MIN_TRADE_SCALE:
        why.append("too small")
    if mlb_share < MIN_MLB_SHARE:
        why.append("mostly minor leaguers")
    if len(tokens) > MAX_TOKENS:
        why.append("too many minor leaguers")
    if len(vals) > MAX_ASSETS:
        why.append("too many players")
    if any(v.state.age < 17 or v.state.age > 48 for v in mlb):
        why.append("age unknown")
    if g.club.odd_season:
        why.append("odd season (standings not comparable)")
    if any(v.state.in_season and not v.state.todate_ok for v in mlb):
        why.append("this-season stats cannot be split at the trade date")
    if any(v.ctrl.basis == "contract" and v.ctrl.seasons_after >= 2 for v in mlb):
        # the end of a veteran's contract is read from his next free agency; when that says two
        # or more seasons away it is wrong (a later extension) 20-40% of the time
        why.append("veteran contract length uncertain")
    if any(v.ctrl.basis in ("contract", "rental") and v.ctrl.end_evidence in ("next release", "last season played", "none")
           for v in mlb):
        # a contract's end is only known when the record shows a normal grant of free agency. A release or
        # the end of his career is how things TURNED OUT, not what the contract said on the day
        why.append("veteran contract end not on record")
    if sum(1 for v in tokens if v.kind == "ptbnl") > 1:
        why.append("several players to be named")
    sub = substance(g)
    if sub["recent"] < MIN_RECENT_WAR and sub["proj"] < MIN_HEADLINE_PROJ:
        why.append(FRINGE)
    return why


def build_trades(consts: dict, both_sides: bool = False) -> list:
    out = []
    for tr in moves.trades():
        if len(tr.teams) != 2:
            continue
        sides = tr.teams if both_sides else (tr.teams[side_for(tr.tid)],)
        for side in sides:
            try:
                g = grade.grade_trade(tr, side, consts)
            except Exception as exc:            # missing ages etc.
                out.append(Decision(f"T{tr.tid}-{side}", "trade", tr.date, side, None, None, False,
                                    [f"ungradable: {type(exc).__name__}"], tr))
                continue
            why = trade_issues(tr, g)
            res = realized.trade_result(g, consts)
            out.append(Decision(f"T{tr.tid}-{side}", "trade", tr.date, side, g, res, not why, why, tr,
                                interest=interest_of(g)))
    return out


def build_fa(consts: dict) -> list:
    book = players.book()
    deals = market.fa_deals()
    deals = deals[(deals.date.dt.year >= sources.FIRST_YEAR) & (deals.date.dt.year <= sources.LAST_YEAR)]
    out = []
    for r in deals.itertuples(index=False):
        deal = r._asdict()
        why = sorted(deal["tags"] & FA_BLOCKERS)
        if not np.isfinite(deal["aav"]) or str(deal["season"]) not in consts["market"]["price"]:
            if "no_salary" not in why:
                why.append("no price for that winter")
            out.append(Decision(f"F{deal['tid']}", "fa", deal["date"], deal["team"], None, None, False, why, deal))
            continue
        st = book.state(deal["pid"], deal["date"], None, deal["team"])
        if not st.debuted:
            out.append(Decision(f"F{deal['tid']}", "fa", deal["date"], deal["team"], None, None, False,
                                why + ["no big-league record"], deal))
            continue
        g = grade.grade_fa(deal, consts)
        if deal["end_how"] != "free agency":
            # the length is only solid when the deal ran out in a normal grant of free agency; "he never
            # played again" is an outcome, and reading the length from it would both leak and mislead
            why.append("contract end not on record")
        if g.extra["paid_wins"] < MIN_FA_PAID_WINS:
            why.append("too small")
        if _track(st) < MIN_TRACK:
            why.append("thin track record")
        if not np.isfinite(deal["salary_share"]):
            why.append("no club payroll")
        if st.age < 17 or st.age > 48:
            why.append("age unknown")
        res = realized.fa_result(g, consts)
        out.append(Decision(f"F{deal['tid']}", "fa", deal["date"], deal["team"], g, res, not why, why, deal,
                            interest=interest_of(g)))
    return out


def build_rule5(consts: dict) -> list:
    picks = market.rule5_picks()
    picks = picks[(picks.date.dt.year >= sources.FIRST_YEAR) & (picks.date.dt.year <= sources.LAST_YEAR)]
    out = []
    for r in picks.itertuples(index=False):
        pick = r._asdict()
        why = sorted(pick["tags"])
        try:
            g = grade.grade_rule5(pick, consts)
        except Exception as exc:
            out.append(Decision(f"D{pick['tid']}", "rule5", pick["date"], pick["team"], None, None, False,
                                [f"ungradable: {type(exc).__name__}"], pick))
            continue
        st = g.gets[0].state
        if st.age < 17 or st.age > 40:
            why.append("age unknown")
        res = realized.rule5_result(g, pick, consts)
        out.append(Decision(f"D{pick['tid']}", "rule5", pick["date"], pick["team"], g, res, not why, why, pick,
                            interest=interest_of(g)))
    return out


def build(consts: dict | None = None) -> list:
    consts = consts or fit.load()
    return build_trades(consts) + build_fa(consts) + build_rule5(consts)


def load() -> list:
    with open(OUT, "rb") as fh:
        return pickle.load(fh)


def summary(pool: list) -> pd.DataFrame:
    rows = []
    for d in pool:
        rows.append(dict(kind=d.kind, ok=d.ok, graded=d.grade is not None,
                         verdict=d.grade.verdict if d.grade is not None else None,
                         why="; ".join(d.why_not)))
    return pd.DataFrame(rows)


def main() -> None:
    pool = build()
    sources.DERIVED.mkdir(parents=True, exist_ok=True)
    with open(OUT, "wb") as fh:
        pickle.dump(pool, fh)
    s = summary(pool)
    print(s.groupby("kind").agg(all=("ok", "size"), graded=("graded", "sum"), qualify=("ok", "sum")))
    for kind in ("trade", "fa", "rule5"):
        x = s[(s.kind == kind) & s.ok]
        print(kind, "verdicts among qualifiers:", x.verdict.value_counts().sort_index().to_dict())


if __name__ == "__main__":
    # run through the package so pickled records are pipeline.pool.Decision, not __main__.Decision
    from pipeline import pool as _pool
    _pool.main()
