"""The process grade (v2): what a sharp front office would decide with that day's information.

IMPORTANT: this module must never import outcomes.py, realized.py or reveal.py, or read anything
dated on or after the decision. tests/test_no_leak.py checks the imports and re-grades moves with
the future destroyed (game logs, stats, transactions, depth-chart lineups, minor-league tables) to
prove the grade does not change. roster.py, prospects.py and prospect_value.py, which it calls, are
decision-side modules under the same rule.

How a move is valued
--------------------
ONE value formula. An asset is worth its surplus to MY club, in wins:

    value = sum over the seasons I control him of
            DISCOUNT^k x ( wins he adds that season x what a win is worth to my club that season
                           - what he costs that season, in wins at the market rate )

  * big leaguer        projection.py (recent seasons weighted, regressed, aged); cost from control.py
                       (his known salary, or the fitted share of market value for his service class)
  * minor leaguer      his own dated record (prospects.record, with the Identity settled when the pool
                       was built) rated by prospect_value.rate(): expected WAR by season from the decision
                       season on (by_year, already weighted by the chance he arrives); each season costs
                       control.prospect_cost_share() of those wins (the average pre-arbitration/arbitration
                       share under that season's rules). A minor leaguer nobody could identify falls back
                       to the flat token (the average traded minor leaguer)
  * player to be named one flat fitted value: that is what he was on the day
  * win multiplier     context.py (more for a club in a race, fading toward average in later seasons)

THE CLUB'S NEEDS (trades and signings). roster.marginal() rebuilds my club's depth chart that morning
with the whole package in and out, and returns by season (this one, the next, the one after) the
change through the chart blended with the old way by the fitted shares (squeeze x fade, halved in
season). Its .fit = blend - old is what my roster adds to or takes from the old number:

    FIT = sum over h of DISCOUNT^h x multiplier_h x marginal.fit[h]
    net = (generic value in - generic value out) + FIT

Need adjusts value and never replaces it. Pitchers' fit is zero (the record shows no cost of crowding
a staff), minor leaguers enter the chart as pieces with their rating's expected wins from the season the
rating expects them to arrive (before it they are off the big-league card; a hitter without a dated
position is a bench piece), players to be named are skipped. A man in the move is off the card after his
control ends. In season a newcomer takes the job at a position only if he projects at least as well as
the man who has been starting there (roster newcomer_margin, fitted on who then started). Rule 5 picks
get no FIT.

THE TYPICAL CLUB. The old way values a man against a club with nobody at his position, so FIT can only
take away from a man coming in. The yardstick for "do my needs matter" is the typical club instead:
FIT_typical = the fit a move of this shape gets on average across clubs (constants roster.typical_fit,
fitted by roster_fit.typical_fit(): per win of a hitter's own projection, added or removed, winter or in
season, by season ahead), with the same share applied. A club with a hole comes out above the typical
club; a club already strong there below it. A departing hitter who held no regular place on his club's
card (idle in season: hurt or benched; no real time last season out of it) is a bench man on ANY club's
chart, so the typical club gets the same discount for him (hitter_removed_sidelined) and his idleness
does not show as need (review: a hurt regular was booked as "need"). The discount itself stays in net,
through FIT, on the seller's side.

Same-day moves: the club's moves of the same day that the file orders earlier are applied to the chart
first. When the club moved a big-league hitter the same day in a move the file cannot order, need is the
typical club's (see need.withheld).

The inputs a decision turns on. Each is switched off (neutralised) on its own, and its delta is
net - net with that input neutralised (positive = it pushed toward yes):

  trades
    talent   the players are equally good. When both sides hold a big leaguer, every big leaguer in the
             deal becomes the same player: the deal's average full-season projection (talent_level()),
             each then following the age path of an average regular of his kind, so that only the number
             of men, their years, pay and ages still differ. When only one side holds a big leaguer there
             is no one to equalise him with, and he becomes an average everyday regular (REGULAR_WAR).
             Each minor leaguer becomes the usual player of his kind and level
             (rating.comps["typical_traded"], the usual traded minor leaguer at his level group, spread over
             the seasons as his own rating is). Quantity, years, money and fit are left.
             (Before 15 December 2026 the switch kept each man's own playing time and set only his rate
             to an average regular's of his kind. That left most of a talent gap in place, a part-timer
             for a regular or a reliever for an outfielder, so talent was seldom the input that moved the
             verdict and weaker inputs were named instead: see reports/grade_v2.md section 10.)
    need     my club is the typical club: FIT becomes FIT_typical
    race     every club values a win the same (all multipliers 1.0)
    control  every big leaguer has the same two further seasons of control (minor leaguers unchanged)
    money    nobody costs anything (production only)
    age      nobody ages (big leaguers stay at peak; a minor leaguer is the usual age for his level)
    risk     every stat line at face value (no pull toward the mean), and every minor leaguer is certain
             to arrive (his rating given that he reaches the majors)
  free-agent signings
    price    a one-year deal at this salary for a typical club, a win worth the same to everybody, no
             aging, his record at face value: is the salary more or less than the player? (the delta IS
             that base value)
    need, race, age, risk  as for trades;  length  a one-year deal at the same salary
  Rule 5 picks
    roster   the roster spot is free;  race, age, risk  as above (risk: he is certain to stick)

What FIT does under the other switches: it is computed once from the real projections and is kept as
it is under talent, control, money, age and risk (only race changes its multipliers, and length, for a
signing, keeps only its first season). Recomputing the depth chart for every switch would cost a
chart per switch for a term the study measures at a tenth of a win on average.

The four verdicts come from the size of net relative to the size of the decision (constants
"verdict", fitted by fit.fit_verdict_bars() so the four answers are about equally common among
qualifying trades, and likewise for signings). The key factor is the input that moves net the most when
neutralised; a second within 75% of it is also accepted.

Grade fields (what the next stage reads; every number in wins unless said)
---------------------------------------------------------------------------
  kind            "trade" | "fa" | "rule5"
  team            the club the player is put in charge of (Retrosheet code)
  date            the decision date (pd.Timestamp)
  net             surplus wins of saying yes: generic + fit
  scale           size of the decision: trades the sum of |piece values|, signings the discounted wins paid
                  for, Rule 5 |future| + roster cost
  verdict         0 Do it, 1 Lean yes, 2 Lean no, 3 Walk away (VERDICTS)
  deltas          {input: net - net with that input neutralised}; trades TRADE_FACTORS, signings
                  FA_FACTORS (price = the base value itself), Rule 5 R5_FACTORS
  key             the accepted key input(s): 1 or 2 names
  chips           the 3 or 4 inputs offered to the player, stable shuffled order; when inputs push both
                  ways the set holds at least one pushing toward yes and one toward no
  what_if         {input: the verdict (0-3) with that input neutralised}
  parts           trades only. {input: {"gets": [..], "gives": [..], "fit": x}}: how much of that input's
                  delta comes from each man (same order as gets / gives; signed like the delta, positive =
                  toward yes) and from the roster fit. The entries of one input add up to its delta. The
                  words stage uses it to name the man an input is really about.
  hinges          the inputs whose switching-off CHANGES the verdict, biggest mover first (empty when none does).
                  The key input is chosen by how far it moves the VERDICT (key_factors()), so it is a hinge
                  whenever any input is one. Write "take away X and this is a Walk away" only for an input in
                  hinges; when hinges is empty the key is the biggest reason on the verdict's side, not a hinge
  club            context.Club (standings line, odds, multipliers)
  gets, gives     [AssetValue] (see below); a signing / pick has one entry in gets
  generic         the net without FIT (the old formula with the new minor-league values)
  fit             FIT as defined above (0.0 for Rule 5 and when the chart could not be drawn)
  fit_typical     FIT_typical for the same package
  need            the FIT story, decision-day facts with NO names (ids only), or None:
                    ok            False when the chart could not be drawn (error in `error`)
                    fit, typical  by season h (wins of projection, before multipliers and discount):
                                  marginal.fit and the typical club's
                    share, fade, in_season_share   what marginal() applied
                    units         marginal.units: per unit (lineup/rotation/bullpen) old, chart, blend, fit by
                                  season. QUOTE THESE, never the three totals side by side
                    added         marginal.added without names: pid, pos, age, proj (5 seasons), slot, string,
                                  regular, displaces {pid, pos, age, proj, recent, idle, rookie, printable,
                                  printable_why}, displaced_to, printable
                    removed       marginal.removed without names: ... next_up {...}, next_up_from, idle
                    skipped       how many players the chart could not place (players to be named)
                    before, after my club's chart without / with the move: {"slots": {slot: {value, rank, of,
                                  flag, held, soft}}, "units": {unit: {...}}, "in_season", "league", "dh"}.
                                  flag is "strength" | "weakness" | ""; held is why a flag was withheld (a
                                  held flag is no flag); soft is True in season and for DH, RP, bullpen, bench
                    also          the club's same-day moves that the file orders earlier and that were applied
                                  first: [{pid, way, tid}]; same_day_unordered: how many others are not ordered
                                  before it; same_day_hitters: how many of the moves the file cannot order at all
                                  move a big-league hitter
                    withheld      "" or SAME_DAY_WITHHELD: the club moved a big-league hitter the same day in a
                                  move the file cannot order, so its chart may miss the move that matters. Then
                                  fit = typical (the need input is zero), the chart's own fit is in fit_chart, and
                                  the next stage must not show the fit story (the BEFORE chart is still true)
                    added/removed extra fields: on_card (False: a minor leaguer not yet expected in the majors this
                                  season; slot then reads roster.OFF_CARD); removed.sidelined (he held no regular
                                  place on the old card: idle in season, or no real time last season). A minor
                                  leaguer (pid None) never displaces, nor is displaced by, anyone in a story
  extra           trades: tid, other, spread (the 'share of size' measure: root-sum-square of piece values),
                  fit_by_season, typical_by_season (after multiplier and discount); signings: years, aav,
                  paid_wins, commit, tid; Rule 5: future, stick, roster_cost, tid, pedigree, rating_ratio

AssetValue fields
  asset           moves.Asset (real name: for the reveal only)
  kind            "mlb" | "minor" | "ptbnl"
  basis           "projection" | "rating" | "token" (unidentified minor leaguer) | "ptbnl"
  value           surplus wins to my club (generic, no fit)
  state           players.PlayerState (big leaguers)
  ctrl            control.Control (big leaguers)
  proj            wins he adds, by season from the decision season (big leaguer: projection; minor
                  leaguer: rating.by_year, 12 seasons)
  cost            cost in wins by season (same length)
  mult            win multiplier by season (same length)
  prospect        prospects.ProspectState (minor leaguers with a record; .name/.identity are reveal-only)
  rating          prospect_value.ProspectValue (minor leaguers with a record)
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import context, control, market, players, projection, prospect_value, prospects, roster, seasons
from .moves import Asset, Trade

DISCOUNT = 0.92           # a win next year is worth 8% less than a win this year (design choice)
NEUTRAL_CONTROL = 2       # "years of control don't matter" = everyone has two more seasons
MAX_SEASONS_AFTER = 6
VERDICTS = ["Do it", "Lean yes", "Lean no", "Walk away"]
TRADE_FACTORS = ("talent", "need", "race", "control", "money", "age", "risk")
FA_FACTORS = ("price", "need", "race", "length", "age", "risk")
R5_FACTORS = ("roster", "race", "age", "risk")
FACTORS = tuple(dict.fromkeys(TRADE_FACTORS + FA_FACTORS + R5_FACTORS))
RATE_NEUTRALS = frozenset({"age", "risk"})      # the switches prospect_value.rate() understands
KEY_RATIO = 0.75
REGULAR_WAR = 2.0         # an average everyday regular on the WAR scale (talent switch, one-sided deals)


@dataclass
class AssetValue:
    asset: Asset
    kind: str                     # mlb / minor / ptbnl
    value: float                  # surplus wins to my club (no fit)
    state: players.PlayerState | None = None
    ctrl: control.Control | None = None
    proj: list = field(default_factory=list)
    cost: list = field(default_factory=list)
    mult: list = field(default_factory=list)
    basis: str = "projection"
    prospect: object = None       # prospects.ProspectState
    rating: object = None         # prospect_value.ProspectValue


@dataclass
class Grade:
    kind: str                     # trade / fa / rule5
    team: str
    date: pd.Timestamp
    net: float                    # surplus wins of saying yes
    scale: float                  # size of the decision, in wins
    verdict: int                  # 0 Do it .. 3 Walk away
    deltas: dict                  # input -> how much it moves net (signed, in wins)
    key: list                     # accepted key inputs (1 or 2)
    chips: list                   # the 3-4 inputs offered to the player
    club: context.Club = None
    gets: list = field(default_factory=list)
    gives: list = field(default_factory=list)
    extra: dict = field(default_factory=dict)
    what_if: dict = field(default_factory=dict)
    generic: float = 0.0
    fit: float = 0.0
    fit_typical: float = 0.0
    need: dict | None = None
    hinges: list = field(default_factory=list)   # inputs whose switching-off changes the verdict, biggest first
    parts: dict = field(default_factory=dict)    # trades: each input's delta split by man and roster fit


# ================================================================ big leaguers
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


def ordinary_projection(st: players.PlayerState, n_seasons: int, consts: dict, *, neutral_age: bool = False,
                        face_value: bool = False, level: float | None = None) -> list:
    """projection.project() with one change: the projected RATE (WAR per full season, before aging) is that
    of an average regular of his kind (constants "talent", fitted in fit_market.fit_talent()). His playing
    time (which projection.py takes partly from his own rate), his age path and the in-season share are his
    own. With his own rate equal to the average this is exactly projection.project().

    level: the whole path is rescaled so that a FULL first season is worth `level` WAR (the rest of the
    season for an in-season move). This is the talent switch: every man set to the same level, each
    keeping only the shape of an average regular's age path."""
    inp = projection.inputs_from_state(st)
    c = consts["projection"][inp.kind]
    w2, w3, R, mu, c0, c1, c2, c3, a0, s1, s2, q0, q1, qa = (c[k] for k in projection.PARAM_NAMES)
    if face_value:
        R = 0.05
    num = inp.w[0] + w2 * inp.w[1] + w3 * inp.w[2] + R * mu
    den = inp.p[0] + w2 * inp.p[1] + w3 * inp.p[2] + R
    own = num / den
    if face_value:
        own = float(np.clip(own, -3.0, 12.0))
    q = float(np.clip(c0 + c1 * inp.p[0] + c2 * inp.p[1] + c3 * own, 0.0, 1.0))
    r = float(consts["talent"][inp.kind])
    out = []
    for h in range(n_seasons):
        a = a0 if neutral_age else inp.age + h
        keep = float(np.clip((q0 if h > 0 else 1.0) - q1 * max(a - qa, 0.0), 0.0, 1.0))
        q *= keep
        r += s1 * (a0 - a) if a < a0 else s2 * (a0 - a)
        v = r * q
        if h == 0:
            full0 = v
        if h == 0 and inp.frac > 0:
            v *= (1.0 - inp.frac)
        out.append(float(max(v, 0.0)))
    if level is not None:
        k = float(level) / full0 if n_seasons and full0 > 1e-9 else 0.0
        out = [float(x * k) for x in out]
    return out


def talent_level(gets: list, gives: list) -> tuple:
    """(level, basis) for the talent switch in a trade. basis "deal": both sides hold a big leaguer, level =
    the average full-season projection of every big leaguer in the deal. basis "regular": only one side
    does, level = REGULAR_WAR."""
    def full_first(av) -> float:
        left = 1.0 - projection.inputs_from_state(av.state).frac
        if left >= 0.1:
            return av.proj[0] / left
        return av.proj[1] if len(av.proj) > 1 else av.proj[0] / max(left, 0.02)
    a = [full_first(v) for v in gets if v.kind == "mlb"]
    b = [full_first(v) for v in gives if v.kind == "mlb"]
    if a and b:
        return float(np.mean(a + b)), "deal"
    return float(REGULAR_WAR), "regular"


class _Memo:
    """Per-grade cache: each player's state, control, record and ratings are read once per decision."""

    def __init__(self):
        self.d = {}

    def get(self, key, make):
        if key not in self.d:
            self.d[key] = make()
        return self.d[key]


def value_mlb(asset: Asset, date: pd.Timestamp, club: context.Club, consts: dict, neutral: frozenset = frozenset(),
              ctrl_override: control.Control | None = None, memo: _Memo | None = None,
              level: float | None = None) -> AssetValue:
    memo = memo or _Memo()
    book = players.book()
    st = memo.get(("st", asset.pid, asset.from_team, asset.to_team),
                  lambda: book.state(asset.pid, date, asset.from_team, asset.to_team))
    ctrl = ctrl_override or memo.get(("ctrl", asset.pid, asset.from_team, asset.to_team),
                                     lambda: control.of(st, date, asset.from_team, asset.to_team, consts))
    seasons_after = min(ctrl.seasons_after, MAX_SEASONS_AFTER)
    if "control" in neutral:
        seasons_after = NEUTRAL_CONTROL
    n = seasons_after + 1
    age, face = "age" in neutral, "risk" in neutral
    if "talent" in neutral:
        proj = ordinary_projection(st, n, consts, neutral_age=age, face_value=face, level=level)
    else:
        proj = projection.project(st, n, consts, neutral_age=age, face_value=face)
    cost = [0.0] * n if "money" in neutral else _costs(st, ctrl, proj, consts)
    mult = [club.multiplier(k, neutral="race" in neutral) for k in range(n)]
    value = sum((DISCOUNT ** k) * (proj[k] * mult[k] - cost[k]) for k in range(n))
    return AssetValue(asset=asset, kind="mlb", value=float(value), state=st, ctrl=ctrl, proj=proj, cost=cost, mult=mult)


# ================================================================ minor leaguers and players to be named
def value_token(asset: Asset, date: pd.Timestamp, club: context.Club, consts: dict,
                neutral: frozenset = frozenset()) -> AssetValue:
    """A player to be named (always), or a minor leaguer nobody could identify (the fallback): the average
    such player, arriving a few seasons out. Every one is valued the same, whoever he turned out to be."""
    tok = consts["tokens"]["minor" if asset.kind == "minor" else "ptbnl"]
    k = int(tok["arrives_in"])
    m = club.multiplier(k, neutral="race" in neutral)
    share = 0.0 if "money" in neutral else control.prospect_cost_share(date, club.season, consts)
    surplus = tok["war"] * (1.0 - share) * DISCOUNT ** k
    proj = [0.0] * k + [float(tok["war"])]
    return AssetValue(asset=asset, kind=asset.kind, value=float(surplus * m), proj=proj,
                      cost=[0.0] * k + [float(tok["war"] * share)], mult=[club.multiplier(j, neutral="race" in neutral)
                                                                          for j in range(k + 1)],
                      basis="ptbnl" if asset.kind == "ptbnl" else "token")


def prospect_record(asset: Asset, date: pd.Timestamp):
    """The minor leaguer's record that morning, or None when he was never identified. The Identity was
    settled when the pool was built (pool.attach_identities) and is carried on the asset."""
    ident = getattr(asset, "identity", None)
    if ident is None or not ident.resolved:
        return None
    return prospects.record(ident, asset.name, asset.pid, date, asset.from_team)


def prospect_wins(rating, neutral: frozenset, consts: dict) -> list:
    """Expected wins by season from his rating (by_year: the decision season and the eleven after it).
    talent switched off: the usual TRADED minor leaguer at his level group (rating.comps["typical_traded"],
    the rating stage's yardstick for this switch; the league-wide typical_war6 is about a third of a traded
    one and would make talent the hinge of nearly every prospect deal in one direction), spread over the
    seasons as his own rating. typical_war6 only if the constants carry no traded table."""
    by = [float(x) for x in rating.by_year]
    if "talent" in neutral:
        tt = (getattr(rating, "comps", None) or {}).get("typical_traded")
        usual = float(tt["war6"]) if tt else float(rating.typical_war6)
        if rating.war6 > 1e-9:
            f = usual / rating.war6
            by = [x * f for x in by]
        else:
            by = list(prospect_value.spread(usual, rating.years_to, consts["prospects"]["spread"]["morning"]))
    return by


def value_minor(asset: Asset, date: pd.Timestamp, club: context.Club, consts: dict, neutral: frozenset = frozenset(),
                memo: _Memo | None = None) -> AssetValue:
    """A minor leaguer, from his own record: wins by season = his rating's by_year; each season costs the
    average controlled-season share of those wins (control.prospect_cost_share, that season's rules);
    times my club's win multiplier for the season; discounted."""
    memo = memo or _Memo()
    st = memo.get(("rec", id(asset)), lambda: prospect_record(asset, date))
    if st is None:
        return value_token(asset, date, club, consts, neutral)
    rn = frozenset(neutral) & RATE_NEUTRALS
    rating = memo.get(("rate", id(asset), rn), lambda: prospect_value.rate(st, consts, neutral=rn))
    wins = prospect_wins(rating, frozenset(neutral), consts)
    n = len(wins)
    if "money" in neutral:
        cost = [0.0] * n
    else:
        cost = [control.prospect_cost_share(date, club.season + k, consts) * max(w, 0.0) for k, w in enumerate(wins)]
    mult = [club.multiplier(k, neutral="race" in neutral) for k in range(n)]
    value = sum((DISCOUNT ** k) * (wins[k] * mult[k] - cost[k]) for k in range(n))
    return AssetValue(asset=asset, kind="minor", value=float(value), proj=wins, cost=cost, mult=mult, basis="rating",
                      prospect=st, rating=rating)


def value_asset(asset: Asset, date, club, consts, neutral=frozenset(), memo: _Memo | None = None,
                level: float | None = None) -> AssetValue:
    if asset.kind == "mlb":
        return value_mlb(asset, date, club, consts, neutral, memo=memo, level=level)
    if asset.kind == "minor":
        return value_minor(asset, date, club, consts, neutral, memo=memo)
    return value_token(asset, date, club, consts, neutral)


# ================================================================ the club's needs
SOFT = roster.SOFT_FLAGS


def _standing(s) -> dict:
    return {"value": float(s.value), "rank": s.rank, "of": s.of, "flag": s.flag, "held": s.held, "soft": bool(s.soft)}


def chart_summary(c) -> dict | None:
    """Every slot and unit of a depth chart: value, league rank, clubs ranked, flag, why a flag was held, soft."""
    if c is None:
        return None
    return {"slots": {k: _standing(s) for k, s in c.slots.items()},
            "units": {k: _standing(s) for k, s in c.units.items()},
            "in_season": bool(c.in_season), "league": c.league, "dh": bool(c.dh)}


def _nameless(x):
    """Drop every 'name' key (cards are anonymous; names are looked up by id at the reveal)."""
    if isinstance(x, dict):
        return {k: _nameless(v) for k, v in x.items() if k != "name"}
    if isinstance(x, list):
        return [_nameless(v) for v in x]
    return x


def _prospect_piece(av: AssetValue, way: str) -> roster.Piece:
    """A minor leaguer enters the chart as a piece with his rating's expected wins (no id, no name): a pitcher
    as a starter or reliever by his latest line, a hitter at the position his dated games give, and with no
    dated position a bench piece. He is OFF the big-league card before the season his rating expects him to
    arrive (round(rating.years_to)): no place, no value, no fit in those seasons (grade v2 review: prospects
    were seated in big-league rotations). On the card he takes no stay-at-home margin and is never said to
    take or lose a named man's job (roster.py)."""
    st = av.prospect
    if st.role == "pitcher":
        line = st.lines[0].total if st.lines else None
        kind = "SP" if (line is not None and (line.pg or 0) > 0 and (line.gs or 0) / line.pg >= 0.5) else "RP"
        pos = None
    else:
        kind = "H"
        pos = st.position if (st.position_source == "fielding" and st.position in roster.FIELD) else None
    arrives = int(min(max(round(float(av.rating.years_to)), 0), roster.PROJ_SEASONS))
    return roster.Piece(pid=None, proj=list(av.proj[:roster.PROJ_SEASONS]), kind=kind, pos=pos, moving=True,
                        arrives=arrives, home=False)


def _pieces(avs: list, way: str) -> list:
    out = []
    for av in avs:
        if av.kind == "mlb":
            n = min(av.ctrl.seasons_after, MAX_SEASONS_AFTER) + 1
            out.append(roster.Piece(pid=av.asset.pid, from_team=av.asset.from_team or None,
                                    to_team=av.asset.to_team or None, control=n))
        elif av.kind == "minor" and av.basis == "rating":
            out.append(_prospect_piece(av, way))
        # players to be named and unidentified minor leaguers: not on the chart
    return out


def _earlier_same_day(team: str, date: pd.Timestamp, tid) -> tuple:
    """The club's other moves of the day that the file's time field orders before this one (as also=), how
    many other moves of the day are not ordered before it, and those the file cannot order at all (no time on
    one side): a move the file orders AFTER this one is known to come later and is left out."""
    try:
        rows = roster.same_day(team, date)
    except Exception:
        return [], 0, []
    mine = [r for r in rows if tid is not None and r["tid"] == tid]
    others = [r for r in rows if tid is None or r["tid"] != tid]
    t0 = next((r["time"] for r in mine if r["time"]), "")
    earlier = [r for r in others if t0 and r["time"] and r["time"] < t0]
    later = [r for r in others if t0 and r["time"] and r["time"] > t0]
    rest = [r for r in others if r not in earlier and r not in later]
    return earlier, len(others) - len(earlier), rest


SAME_DAY_WITHHELD = "another move by the club the same day that the file cannot order"


def _unordered_hitters(rows: list, date: pd.Timestamp, skip=()) -> int:
    """How many of the club's other same-day moves (that the file cannot order) move a big-league HITTER in or
    out. Only hitters matter: pitchers carry no fit. Read from completed seasons only."""
    book = players.book()
    # hitter or pitcher, from COMPLETED seasons only: in season a non-mover's line of the season in progress is a
    # season total that runs past the day (the no-leak test caught this), so read him as of 1 January
    as_of = pd.Timestamp(year=date.year, month=1, day=1) if seasons.locate(date).in_season else date
    n = 0
    for r in rows:
        pid = r.get("pid")
        if not pid or pid in skip:
            continue
        try:
            st = book.state(pid, as_of, None, None)
        except Exception:
            continue
        n += bool(st.debuted and st.kind == "H")
    return n


def _withhold_same_day(story: dict, rows: list, date: pd.Timestamp, skip=()) -> dict:
    """When the club moved a big-league hitter the same day in a move the file cannot order, its chart that
    morning may be missing the move that matters (Seattle, 8 January 2004: a shortstop traded and a shortstop
    signed on one day). Then need is the typical club's (FIT = FIT_typical, so the need input is zero) and the
    story is marked withheld; the chart's own figure stays in fit_chart for the record."""
    k = _unordered_hitters(rows, date, skip)
    story["same_day_hitters"] = int(k)
    if k and story.get("ok"):
        story["withheld"] = SAME_DAY_WITHHELD
        story["fit_chart"] = list(story["fit"])
        story["fit"] = list(story["typical"])
    else:
        story["withheld"] = ""
    return story


def typical_vec(m, rc: dict) -> list:
    """FIT_typical by season h, in wins of projection: the typical club's fit for a package of this shape
    (hitters added and removed, by their projections), with the same share marginal() applied."""
    tf = rc.get("typical_fit")
    if not tf:
        return [0.0] * len(m.fit)
    when = "in_season" if m.in_season_share < 1.0 else "winter"
    out = []
    side = tf.get("hitter_removed_sidelined", tf["hitter_removed"])
    for h in range(len(m.fit)):
        hit = lambda a: a["pos"] not in ("SP", "RP")
        add = sum(a["proj"][h] for a in m.added if hit(a))
        rem = sum(a["proj"][h] for a in m.removed if hit(a) and not a.get("sidelined"))
        sid = sum(a["proj"][h] for a in m.removed if hit(a) and a.get("sidelined"))
        share = m.share[h]["lineup"]
        out.append(float(share * (tf["hitter_added"][when][h] * add + tf["hitter_removed"][when][h] * rem
                                  + side[when][h] * sid)))
    return out


def club_need(team: str, date: pd.Timestamp, gets: list, gives: list, consts: dict, tid=None) -> dict:
    """roster.marginal() for the whole package at once, and the story the next stage shows. Never raises:
    when the chart cannot be drawn the story says why and the fit is zero."""
    add, remove = _pieces(gets, "in"), _pieces(gives, "out")
    if not add and not remove:
        return {"ok": False, "error": "nobody in the move can be placed on a chart", "fit": [0.0] * 3,
                "typical": [0.0] * 3}
    also, unordered, rest = _earlier_same_day(team, date, tid)
    try:
        m = roster.marginal(team, date, add=add, remove=remove, consts=consts,
                            also=[dict(r) for r in also])
    except Exception as exc:          # an unknown club code, a bare id in season, ...
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "fit": [0.0] * 3, "typical": [0.0] * 3}
    rc = consts.get("roster") or {}
    story = {"ok": True, "fit": [float(x) for x in m.fit], "typical": typical_vec(m, rc),
             "share": [dict(s) for s in m.share], "fade": [dict(f) for f in m.fade],
             "in_season_share": float(m.in_season_share), "units": m.units,
             "added": _nameless(m.added), "removed": _nameless(m.removed), "skipped": len(m.skipped),
             "before": chart_summary(m.before), "after": chart_summary(m.after),
             "also": [{"pid": r["pid"], "way": r["way"], "tid": r["tid"]} for r in also],
             "same_day_unordered": int(unordered), "seasons": list(m.seasons)}
    return _withhold_same_day(story, rest, date)


def fit_term(need: dict | None, club: context.Club, neutral: frozenset, seasons: int | None = None) -> float:
    """FIT (or, with need switched off, FIT_typical) in wins: discounted, at my club's win multipliers."""
    if not need:
        return 0.0
    vec = need["typical"] if "need" in neutral else need["fit"]
    n = len(vec) if seasons is None else min(seasons, len(vec))
    return float(sum((DISCOUNT ** h) * club.multiplier(h, neutral="race" in neutral) * vec[h] for h in range(n)))


# ================================================================ verdict and key factor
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


def yes_side(verdict: int) -> bool:
    """Do it and Lean yes are the yes side; Lean no and Walk away the no side."""
    return verdict <= 1


def key_rank(f: str, deltas: dict, verdict: int, what_if: dict) -> tuple:
    """How far switching input f off moves the VERDICT. Bigger is more: (crosses from yes to no or back,
    verdict steps moved, pushes toward the verdict's own side, wins moved)."""
    d = float(deltas[f])
    w = what_if[f]
    supports = d > 0 if yes_side(verdict) else d < 0
    return (int(yes_side(w) != yes_side(verdict)), abs(w - verdict), int(supports), abs(d))


def key_factors(deltas: dict, verdict: int | None = None, what_if: dict | None = None,
                accept_ratio: float = KEY_RATIO) -> list:
    """The key input: the one that moves the VERDICT most when it is switched off (the owner's rule).

    Inputs are ordered by, in turn:
      1. switching it off takes the verdict across the line between yes and no;
      2. how many verdict steps it moves;
      3. it pushes toward the verdict's own side (this only ever separates inputs that move the verdict no
         steps at all: then the key is the biggest reason FOR a verdict nothing overturns, not the biggest
         thing pulling against it);
      4. how many wins it moves.
    A second input is accepted when it is close: the same answer on 1 and 3, it moves the verdict at all if the
    first does, and it moves at least accept_ratio as many wins.

    Before the independent review the key was simply the input that moved the most WINS. That named an input
    pulling against the verdict in 46% of trades, and one whose removal left the verdict unchanged in 34%.

    Without verdict and what_if (a bare table of deltas) the order is wins moved alone."""
    if not deltas:
        return []
    if verdict is None or what_if is None:
        ranked = sorted(deltas.items(), key=lambda kv: -abs(kv[1]))
        if abs(ranked[0][1]) < 1e-9:
            return [ranked[0][0]]
        keys = [ranked[0][0]]
        if len(ranked) > 1 and abs(ranked[1][1]) >= accept_ratio * abs(ranked[0][1]):
            keys.append(ranked[1][0])
        return keys
    order = list(deltas)                                   # stable for exact ties
    rank = {f: key_rank(f, deltas, verdict, what_if) for f in order}
    ranked = sorted(order, key=lambda f: tuple(-x for x in rank[f]))
    first = rank[ranked[0]]
    keys = [ranked[0]]
    if first[3] < 1e-9 or len(ranked) < 2:
        return keys
    second = rank[ranked[1]]
    close = (second[0] == first[0] and (second[1] > 0) == (first[1] > 0)
             and (first[1] > 0 or second[2] == first[2]) and second[3] >= accept_ratio * first[3])
    if close:
        keys.append(ranked[1])
    return keys


def pick_chips(deltas: dict, keys: list, pool: tuple, seed: int, n: int = 4) -> list:
    """The key input(s) plus the next most relevant, up to n, in a stable shuffled order. When some input
    pushed toward yes and some toward no, the set holds at least one of each, so the mix of reasons cannot
    give the answer away."""
    ranked = [f for f, _ in sorted(deltas.items(), key=lambda kv: -abs(kv[1]))]
    chosen = list(keys)
    for f in ranked + list(pool):
        if f not in chosen and len(chosen) < n:
            chosen.append(f)
    eps = 1e-9
    for sign in (1.0, -1.0):
        has_any = any(sign * deltas.get(f, 0.0) > eps for f in deltas)
        has_chosen = any(sign * deltas.get(f, 0.0) > eps for f in chosen)
        if has_any and not has_chosen:
            best = max((f for f in deltas if sign * deltas[f] > eps and f not in chosen), key=lambda f: abs(deltas[f]))
            # replace the least relevant chip that is not a key input and whose loss keeps the other direction
            for i in range(len(chosen) - 1, -1, -1):
                f = chosen[i]
                if f in keys:
                    continue
                rest = chosen[:i] + chosen[i + 1:]
                if any(-sign * deltas.get(g, 0.0) > eps for g in rest) or not any(-sign * deltas.get(g, 0.0) > eps
                                                                                  for g in deltas):
                    chosen[i] = best
                    break
    rng = np.random.default_rng(seed)
    order = list(rng.permutation(len(chosen)))
    return [chosen[i] for i in order]


def _finish(kind, team, date, net, scale, spread, deltas, factors, seed, club, consts, **kw) -> Grade:
    what_if = {f: verdict_from(net - d, spread, consts, kind) for f, d in deltas.items()}
    verdict = verdict_from(net, spread, consts, kind)
    keys = key_factors(deltas, verdict, what_if)
    hinges = [f for f, _ in sorted(deltas.items(), key=lambda kv: -abs(kv[1])) if what_if[f] != verdict]
    return Grade(kind=kind, team=team, date=date, net=float(net), scale=float(scale),
                 verdict=verdict, deltas=deltas, key=keys,
                 chips=pick_chips(deltas, keys, factors, seed=seed), club=club, what_if=what_if, hinges=hinges, **kw)


# ================================================================ trades
def _trade_generic(tr: Trade, side: str, club: context.Club, consts: dict, neutral: frozenset, memo: _Memo,
                   level: float | None = None):
    """level: what every big leaguer is set to when talent is switched off (talent_level()); None keeps the
    older reading of the switch (an average regular of his kind on his own playing time)."""
    gets = [value_asset(a, tr.date, club, consts, neutral, memo, level) for a in tr.gets(side)]
    gives = [value_asset(a, tr.date, club, consts, neutral, memo, level) for a in tr.gives(side)]
    return sum(v.value for v in gets) - sum(v.value for v in gives), gets, gives


def grade_trade(tr: Trade, side: str, consts: dict, need: bool = True) -> Grade:
    """need=False skips the depth chart (FIT = FIT_typical = 0): used by the pool to sort out the trades that
    cannot be questions before paying for a chart. A question's grade always has need=True."""
    club = context.club(side, tr.date, consts)
    memo = _Memo()
    generic, gets, gives = _trade_generic(tr, side, club, consts, frozenset(), memo)
    story = club_need(side, tr.date, gets, gives, consts, tid=tr.tid) if need else None

    level, level_basis = talent_level(gets, gives)
    fit0 = fit_term(story, club, frozenset())
    net = generic + fit0
    deltas, parts = {}, {}
    for f in TRADE_FACTORS:
        nf = frozenset({f})
        g_n, gets_n, gives_n = _trade_generic(tr, side, club, consts, nf, memo, level)
        fit_n = fit_term(story, club, nf)
        deltas[f] = float(net - (g_n + fit_n))
        parts[f] = {"gets": [float(a.value - b.value) for a, b in zip(gets, gets_n)],
                    "gives": [float(b.value - a.value) for a, b in zip(gives, gives_n)],
                    "fit": float(fit0 - fit_n)}
    scale = sum(abs(v.value) for v in gets) + sum(abs(v.value) for v in gives)
    # how uncertain the net is grows with the pieces, but not one-for-one (errors on separate players partly
    # cancel): root-sum-square of the piece values
    spread = float(np.sqrt(sum(v.value ** 2 for v in gets + gives)))
    fit, typ = fit_term(story, club, frozenset()), fit_term(story, club, frozenset({"need"}))
    extra = {"tid": tr.tid, "other": tr.other(side), "spread": spread,
             "talent_level": level, "talent_basis": level_basis}
    if story and story.get("ok"):
        extra["fit_by_season"] = [float((DISCOUNT ** h) * club.multiplier(h) * x) for h, x in enumerate(story["fit"])]
        extra["typical_by_season"] = [float((DISCOUNT ** h) * club.multiplier(h) * x)
                                      for h, x in enumerate(story["typical"])]
    return _finish("trade", side, tr.date, net, scale, spread, deltas, TRADE_FACTORS, tr.tid, club, consts,
                   gets=gets, gives=gives, extra=extra, generic=float(generic), fit=fit, fit_typical=typ, need=story,
                   parts=parts)


# ================================================================ free agents
def _fa_value(st, years: int, aav: float, club: context.Club, consts: dict, neutral: frozenset):
    n = 1 if ("length" in neutral or "price" in neutral) else years
    age = "age" in neutral or "price" in neutral
    face = "risk" in neutral or "price" in neutral
    race = "race" in neutral or "price" in neutral
    proj = projection.project(st, n, consts, neutral_age=age, face_value=face)
    paid = [market.salary_to_wins(aav, st.season, consts) / (1.0 + consts["market"]["growth"]) ** k for k in range(n)]
    mult = [club.multiplier(k, neutral=race) for k in range(n)]
    value = sum((DISCOUNT ** k) * (proj[k] * mult[k] - paid[k]) for k in range(n))
    commit = sum((DISCOUNT ** k) * paid[k] for k in range(n))
    return float(value), float(commit), proj, paid, mult


def _fa_fit(story, club, neutral: frozenset, years: int) -> float:
    """FIT for a signing under a switch: price means a one-year deal for a typical club with a win worth the
    same to everybody; length keeps only the first season."""
    if "price" in neutral:
        return fit_term(story, club, frozenset({"need", "race"}), seasons=1)
    return fit_term(story, club, neutral, seasons=1 if "length" in neutral else years)


def grade_fa(deal: dict, consts: dict, need: bool = True) -> Grade:
    """deal: pid, date, team, years, aav (see market.fa_deals())."""
    book = players.book()
    date = deal["date"]
    years = int(deal["years"])
    club = context.club(deal["team"], date, consts)
    st = book.state(deal["pid"], date, None, deal["team"])
    asset = Asset(kind="mlb", pid=deal["pid"], name=book.name(deal["pid"]), from_team=deal.get("from_team", "") or "",
                  to_team=deal["team"])
    story = None
    if need:
        story = club_need_signing(deal["team"], date, deal["pid"], years, consts, deal.get("tid"))
    generic, commit, proj, paid, mult = _fa_value(st, years, deal["aav"], club, consts, frozenset())
    net = generic + _fa_fit(story, club, frozenset(), years)
    deltas = {}
    for f in FA_FACTORS:
        if f == "price":
            continue
        alt, _, _, _, _ = _fa_value(st, years, deal["aav"], club, consts, frozenset({f}))
        deltas[f] = float(net - (alt + _fa_fit(story, club, frozenset({f}), years)))
    base, _, _, _, _ = _fa_value(st, years, deal["aav"], club, consts, frozenset({"price"}))
    deltas = {"price": float(base + _fa_fit(story, club, frozenset({"price"}), years)), **deltas}
    av = AssetValue(asset=asset, kind="mlb", value=generic, state=st, proj=proj, cost=paid, mult=mult)
    fit, typ = _fa_fit(story, club, frozenset(), years), _fa_fit(story, club, frozenset({"need"}), years)
    return _finish("fa", deal["team"], date, net, commit, commit, deltas, FA_FACTORS, int(deal.get("tid", 0) or 0),
                   club, consts, gets=[av], generic=float(generic), fit=fit, fit_typical=typ, need=story,
                   extra={"years": years, "aav": deal["aav"], "paid_wins": paid[0], "commit": commit,
                          "tid": deal.get("tid")})


def club_need_signing(team: str, date: pd.Timestamp, pid: str, years: int, consts: dict, tid=None) -> dict:
    """club_need() for a free agent: one man added, read from completed seasons (he has no club to leave)."""
    also, unordered, rest = _earlier_same_day(team, date, tid)
    try:
        m = roster.marginal(team, date, add=[roster.Piece(pid=pid, to_team=team, moving=False, control=years)],
                            consts=consts, also=[dict(r) for r in also if r["pid"] != pid])
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}", "fit": [0.0] * 3, "typical": [0.0] * 3}
    rc = consts.get("roster") or {}
    story = {"ok": True, "fit": [float(x) for x in m.fit], "typical": typical_vec(m, rc),
             "share": [dict(s) for s in m.share], "fade": [dict(f) for f in m.fade],
             "in_season_share": float(m.in_season_share), "units": m.units,
             "added": _nameless(m.added), "removed": [], "skipped": len(m.skipped),
             "before": chart_summary(m.before), "after": chart_summary(m.after),
             "also": [{"pid": r["pid"], "way": r["way"], "tid": r["tid"]} for r in also if r["pid"] != pid],
             "same_day_unordered": int(unordered), "seasons": list(m.seasons)}
    return _withhold_same_day(story, rest, date, skip=(pid,))


# ================================================================ Rule 5
def rule5_rating_ratio(pick: dict, consts: dict, memo: _Memo | None = None):
    """(ratio, record, rating) for a pick with no big-league time: his league-wide rating over the usual player
    of his kind (rate(traded=False).war6 / typical_war6), kept inside the fitted bounds. (1.0, None, None)
    when he has no identified record."""
    ident = pick.get("identity")
    if ident is None or not ident.resolved:
        return 1.0, None, None
    st = prospects.record(ident, pick.get("name") or "", pick["pid"], pick["date"], pick["from_team"])
    pv = prospect_value.rate(st, consts, traded=False)
    r5 = consts["rule5"].get("rating") or {}
    lo, hi = r5.get("bounds", (1.0, 1.0))
    ratio = pv.war6 / pv.typical_war6 if pv.typical_war6 > 1e-9 else 1.0
    return float(min(max(ratio, lo), hi)), st, pv


def _r5_value(pick: dict, st, club: context.Club, consts: dict, neutral: frozenset, ratio: float = 1.0):
    r5 = consts["rule5"]
    y1, later_war, stick = market.rule5_values(pick, st, consts, neutral_age="age" in neutral)
    rr = r5.get("rating") or {}
    if rr.get("used"):
        later_war = max(later_war + rr["coef"] * (ratio - 1.0), r5["later_floor"])
    later = later_war * (1.0 - control.prospect_cost_share(pick["date"], st.season, consts, (1, 2, 3, 4, 5))) \
        * DISCOUNT ** int(r5["arrives_in"])
    if "risk" in neutral:
        stick = 1.0                      # "no risk" = he is certain to stick
    roster_cost_w = 0.0 if "roster" in neutral else r5["roster_spot_wins"]
    m_now = club.multiplier(0, neutral="race" in neutral)
    m_later = club.multiplier(int(r5["arrives_in"]), neutral="race" in neutral)
    upside = stick * (y1 * m_now + later * m_later)
    roster_cost = stick * roster_cost_w * m_now
    value = upside - roster_cost - r5["fee_wins"]
    return float(value), float(upside), float(stick), float(roster_cost)


def grade_rule5(pick: dict, consts: dict) -> Grade:
    """pick: pid, date, team (drafting club), from_team (see market.rule5_picks()); identity (prospects.Identity,
    attached when the pool is built) for a pick with no big-league time."""
    book = players.book()
    date = pick["date"]
    club = context.club(pick["team"], date, consts)
    st = book.state(pick["pid"], date, pick["from_team"], pick["team"])
    ratio, rec, pv = (1.0, None, None)
    if not st.debuted:
        ratio, rec, pv = rule5_rating_ratio(pick, consts)
    net, future, stick, roster_cost = _r5_value(pick, st, club, consts, frozenset(), ratio)
    deltas = {}
    for f in R5_FACTORS:
        alt, _, _, _ = _r5_value(pick, st, club, consts, frozenset({f}), ratio)
        deltas[f] = float(net - alt)
    scale = abs(future) + roster_cost
    asset = Asset(kind="mlb" if st.debuted else "minor", pid=pick["pid"], name=book.name(pick["pid"]),
                  from_team=pick["from_team"], to_team=pick["team"])
    av = AssetValue(asset=asset, kind=asset.kind, value=net, state=st, basis="projection" if st.debuted else "rating",
                    prospect=rec, rating=pv)
    return _finish("rule5", pick["team"], date, net, scale, scale, deltas, R5_FACTORS, int(pick.get("tid", 0) or 0),
                   club, consts, gets=[av], generic=float(net),
                   extra={"future": future, "stick": stick, "roster_cost": roster_cost, "tid": pick.get("tid"),
                          "pedigree": pick.get("pedigree"), "rating_ratio": ratio})
