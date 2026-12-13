"""The process grade: what a sharp front office would decide with that day's information.

IMPORTANT: this module must never import outcomes.py or read any stat dated after
the decision. tests/test_no_leak.py checks the imports and re-grades moves with the
future deleted from the data to prove the grade does not change.

How a move is valued
--------------------
Every asset is worth its surplus to MY club, in wins:

    value = sum over the seasons I control him of
            discount^k x ( projected WAR x what a win is worth to me that season
                           - what he costs, in wins at the market rate )

  * projected WAR         projection.py (recent seasons weighted, regressed, aged)
  * what a win is worth   context.py (more for a contender now, fades toward average)
  * cost                  control.py + market.py (known salary where the data has it;
                          otherwise the typical share of market value for his service class)
  * minor leaguers        a single fitted value: the average traded minor leaguer
  * players to be named   a single fitted value

A trade is graded on  net = value(what I get) - value(what I give).
A free-agent deal on  net = value of the player at the contract's price.
A Rule 5 pick on      net = chance he sticks x his future value - the roster spot.

The four verdicts come from the size of net relative to the size of the decision.
The key factor is the input that moves net the most when it is neutralised:
  record   every club values a win the same
  age      nobody ages (everyone stays at peak)
  control  everyone has the same two further seasons of control (signings: a one-year deal)
  risk     every stat line is taken at face value, no regression to the mean
  roster   the roster spot is free (Rule 5)
  price    the deal in a vacuum, with all of the above neutralised at once: who is getting more?
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import context, control, market, players, projection, seasons
from .moves import Asset, Trade

DISCOUNT = 0.92           # a win next year is worth 8% less than a win this year (design choice)
NEUTRAL_CONTROL = 2       # "years of control don't matter" = everyone has two more seasons
MAX_SEASONS_AFTER = 6
VERDICTS = ["Do it", "Lean yes", "Lean no", "Walk away"]
FACTORS = ("record", "age", "control", "length", "price", "risk", "roster")


@dataclass
class AssetValue:
    asset: Asset
    kind: str                     # mlb / minor / ptbnl
    value: float                  # surplus wins to my club
    state: players.PlayerState | None = None
    ctrl: control.Control | None = None
    proj: list = field(default_factory=list)
    cost: list = field(default_factory=list)
    mult: list = field(default_factory=list)


@dataclass
class Grade:
    kind: str                     # trade / fa / rule5
    team: str
    date: pd.Timestamp
    net: float                    # surplus wins of saying yes
    scale: float                  # size of the decision, in wins
    verdict: int                  # 0 Do it .. 3 Walk away
    deltas: dict                  # factor -> how much it moves net (signed, in wins)
    key: list                     # accepted key factors (1 or 2)
    chips: list                   # the 3-4 factors offered to the player
    club: context.Club = None
    gets: list = field(default_factory=list)
    gives: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)


# ---------------------------------------------------------------- one asset
def _costs(st: players.PlayerState, ctrl: control.Control, proj: list, consts: dict) -> list:
    """Cost of each season in wins at the market rate (see control.py for the bases)."""
    n = len(proj)
    out = []
    for k in range(n):
        frac_left = (1.0 - st.frac_played) if (k == 0 and st.in_season) else 1.0
        if ctrl.basis == "reserve":
            out.append(0.0)
        elif ctrl.basis in ("pre_arb", "arb"):
            share = control.cost_share(ctrl.service + k, st.season + k, consts)
            out.append(share * max(proj[k], 0.0))
        else:   # contract / rental / unknown: a veteran on a market deal
            if ctrl.salary is not None and ctrl.salary > 0:
                wins = market.salary_to_wins(ctrl.salary, st.season, consts) / (1.0 + consts["market"]["growth"]) ** k
                out.append(wins * frac_left)
            else:
                out.append(max(proj[k], 0.0))   # paid what he is worth: no surplus to an average club
    return out


def value_mlb(asset: Asset, date: pd.Timestamp, club: context.Club, consts: dict, neutral: frozenset = frozenset(),
              ctrl_override: control.Control | None = None) -> AssetValue:
    book = players.book()
    st = book.state(asset.pid, date, asset.from_team, asset.to_team)
    ctrl = ctrl_override or control.of(st, date, asset.from_team, asset.to_team, consts)
    seasons_after = min(ctrl.seasons_after, MAX_SEASONS_AFTER)
    if "control" in neutral:
        seasons_after = NEUTRAL_CONTROL
    n = seasons_after + 1
    proj = projection.project(st, n, consts, neutral_age="age" in neutral, face_value="risk" in neutral)
    cost = _costs(st, ctrl, proj, consts)
    mult = [club.multiplier(k, neutral="record" in neutral) for k in range(n)]
    value = sum((DISCOUNT ** k) * (proj[k] * mult[k] - cost[k]) for k in range(n))
    return AssetValue(asset=asset, kind="mlb", value=float(value), state=st, ctrl=ctrl, proj=proj, cost=cost, mult=mult)


def value_token(asset: Asset, date: pd.Timestamp, club: context.Club, consts: dict,
                neutral: frozenset = frozenset()) -> AssetValue:
    """A minor leaguer or a player to be named: the average such player, arriving a few seasons out.
    Every one is valued the same, whoever he turned out to be."""
    tok = consts["tokens"]["minor" if asset.kind == "minor" else "ptbnl"]
    k = int(tok["arrives_in"])
    m = club.multiplier(k, neutral="record" in neutral)
    surplus = tok["war"] * (1.0 - control.prospect_cost_share(date, club.season, consts)) * DISCOUNT ** k
    return AssetValue(asset=asset, kind=asset.kind, value=float(surplus * m))


def value_asset(asset: Asset, date, club, consts, neutral=frozenset()) -> AssetValue:
    if asset.kind == "mlb":
        return value_mlb(asset, date, club, consts, neutral)
    return value_token(asset, date, club, consts, neutral)


# ---------------------------------------------------------------- verdict and key factor
def verdict_from(net: float, scale: float, consts: dict, kind: str) -> int:
    v = consts["verdict"][kind]
    strong = max(v["abs"], v["rel"] * scale)
    if net >= strong:
        return 0
    if net >= 0:
        return 1
    if net > -strong:
        return 2
    return 3


def key_factors(deltas: dict, accept_ratio: float = 0.75) -> list:
    ranked = sorted(deltas.items(), key=lambda kv: -abs(kv[1]))
    if not ranked or abs(ranked[0][1]) < 1e-9:
        return [ranked[0][0]] if ranked else []
    keys = [ranked[0][0]]
    if len(ranked) > 1 and abs(ranked[1][1]) >= accept_ratio * abs(ranked[0][1]):
        keys.append(ranked[1][0])
    return keys


def pick_chips(deltas: dict, keys: list, pool: tuple, seed: int, n: int = 4) -> list:
    """The key factor(s) plus the next most relevant, up to n, in a stable shuffled order."""
    ranked = [f for f, _ in sorted(deltas.items(), key=lambda kv: -abs(kv[1]))]
    chosen = list(keys)
    for f in ranked + list(pool):
        if f not in chosen and len(chosen) < n:
            chosen.append(f)
    rng = np.random.default_rng(seed)
    order = list(rng.permutation(len(chosen)))
    return [chosen[i] for i in order]


# ---------------------------------------------------------------- trades
TRADE_FACTORS = ("price", "record", "age", "control", "risk")


def _trade_net(tr: Trade, side: str, club: context.Club, consts: dict, neutral: frozenset):
    gets = [value_asset(a, tr.date, club, consts, neutral) for a in tr.gets(side)]
    gives = [value_asset(a, tr.date, club, consts, neutral) for a in tr.gives(side)]
    return sum(v.value for v in gets) - sum(v.value for v in gives), gets, gives


def grade_trade(tr: Trade, side: str, consts: dict) -> Grade:
    club = context.club(side, tr.date, consts)
    net, gets, gives = _trade_net(tr, side, club, consts, frozenset())
    deltas = {}
    for f in ("record", "age", "control", "risk"):
        alt, _, _ = _trade_net(tr, side, club, consts, frozenset({f}))
        deltas[f] = net - alt
    # "the price": the exchange in a vacuum. Same aging for everyone, same control, an average
    # club, every stat line at face value. Who is getting more?
    base, _, _ = _trade_net(tr, side, club, consts, frozenset({"record", "age", "control", "risk"}))
    deltas["price"] = base
    scale = sum(abs(v.value) for v in gets) + sum(abs(v.value) for v in gives)
    # how uncertain the net is grows with the pieces, but not one-for-one (errors on separate
    # players partly cancel): root-sum-square of the piece values
    spread = float(np.sqrt(sum(v.value ** 2 for v in gets + gives)))
    keys = key_factors(deltas)
    return Grade(kind="trade", team=side, date=tr.date, net=float(net), scale=float(scale),
                 verdict=verdict_from(net, spread, consts, "trade"), deltas=deltas, key=keys,
                 chips=pick_chips(deltas, keys, TRADE_FACTORS, seed=tr.tid), club=club, gets=gets, gives=gives,
                 extra={"tid": tr.tid, "other": tr.other(side), "spread": spread})


# ---------------------------------------------------------------- free agents
FA_FACTORS = ("price", "record", "age", "length", "risk")


def _fa_value(st, years: int, aav: float, club: context.Club, consts: dict, neutral: frozenset):
    n = 1 if "length" in neutral else years
    proj = projection.project(st, n, consts, neutral_age="age" in neutral, face_value="risk" in neutral)
    paid = [market.salary_to_wins(aav, st.season, consts) / (1.0 + consts["market"]["growth"]) ** k for k in range(n)]
    mult = [club.multiplier(k, neutral="record" in neutral) for k in range(n)]
    value = sum((DISCOUNT ** k) * (proj[k] * mult[k] - paid[k]) for k in range(n))
    commit = sum((DISCOUNT ** k) * paid[k] for k in range(n))
    return float(value), float(commit), proj, paid, mult


def grade_fa(deal: dict, consts: dict) -> Grade:
    """deal: pid, date, team, years, aav (see market.fa_deals())."""
    book = players.book()
    date = deal["date"]
    club = context.club(deal["team"], date, consts)
    st = book.state(deal["pid"], date, None, deal["team"])
    net, commit, proj, paid, mult = _fa_value(st, deal["years"], deal["aav"], club, consts, frozenset())
    deltas = {}
    for f in ("record", "age", "length", "risk"):
        alt, _, _, _, _ = _fa_value(st, deal["years"], deal["aav"], club, consts, frozenset({f}))
        deltas[f] = net - alt
    # "the price": a one-year deal at this salary, for an average club, with no aging and his
    # record at face value. Is the salary more or less than the player?
    base, _, _, _, _ = _fa_value(st, deal["years"], deal["aav"], club, consts,
                                 frozenset({"record", "age", "length", "risk"}))
    deltas["price"] = base
    keys = key_factors(deltas)
    asset = Asset(kind="mlb", pid=deal["pid"], name=book.name(deal["pid"]), from_team=deal.get("from_team", ""),
                  to_team=deal["team"])
    av = AssetValue(asset=asset, kind="mlb", value=net, state=st, proj=proj, cost=paid, mult=mult)
    return Grade(kind="fa", team=deal["team"], date=date, net=net, scale=commit,
                 verdict=verdict_from(net, commit, consts, "fa"), deltas=deltas, key=keys,
                 chips=pick_chips(deltas, keys, FA_FACTORS, seed=int(deal.get("tid", 0))), club=club, gets=[av],
                 extra={"years": deal["years"], "aav": deal["aav"], "paid_wins": paid[0], "commit": commit,
                        "tid": deal.get("tid")})


# ---------------------------------------------------------------- Rule 5
R5_FACTORS = ("record", "roster", "age", "risk")


def _r5_value(pick: dict, st, club: context.Club, consts: dict, neutral: frozenset):
    r5 = consts["rule5"]
    y1, later_war, stick = market.rule5_values(pick, st, consts, neutral_age="age" in neutral)
    later = later_war * (1.0 - control.prospect_cost_share(pick["date"], st.season, consts, (1, 2, 3, 4, 5))) \
        * DISCOUNT ** int(r5["arrives_in"])
    if "risk" in neutral:
        stick = 1.0                      # "no risk" = he is certain to stick
    roster = 0.0 if "roster" in neutral else r5["roster_spot_wins"]
    m_now = club.multiplier(0, neutral="record" in neutral)
    m_later = club.multiplier(int(r5["arrives_in"]), neutral="record" in neutral)
    upside = stick * (y1 * m_now + later * m_later)
    roster_cost = stick * roster * m_now
    value = upside - roster_cost - r5["fee_wins"]
    return float(value), float(upside), float(stick), float(roster_cost)


def grade_rule5(pick: dict, consts: dict) -> Grade:
    """pick: pid, date, team (drafting club), from_team (see market.rule5_picks())."""
    book = players.book()
    date = pick["date"]
    club = context.club(pick["team"], date, consts)
    st = book.state(pick["pid"], date, pick["from_team"], pick["team"])
    net, future, stick, roster_cost = _r5_value(pick, st, club, consts, frozenset())
    deltas = {}
    for f in ("record", "roster", "age", "risk"):
        alt, _, _, _ = _r5_value(pick, st, club, consts, frozenset({f}))
        deltas[f] = net - alt
    keys = key_factors(deltas)
    scale = abs(future) + roster_cost
    asset = Asset(kind="mlb" if st.debuted else "minor", pid=pick["pid"], name=book.name(pick["pid"]),
                  from_team=pick["from_team"], to_team=pick["team"])
    av = AssetValue(asset=asset, kind=asset.kind, value=net, state=st)
    return Grade(kind="rule5", team=pick["team"], date=date, net=net, scale=scale,
                 verdict=verdict_from(net, scale, consts, "rule5"), deltas=deltas, key=keys,
                 chips=pick_chips(deltas, keys, R5_FACTORS, seed=int(pick.get("tid", 0))), club=club, gets=[av],
                 extra={"future": future, "stick": stick, "roster_cost": roster_cost, "tid": pick.get("tid"),
                        "pedigree": pick.get("pedigree")})
