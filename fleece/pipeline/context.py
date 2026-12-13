"""My club's situation on the decision date, and what a win is worth to it.

Why a win is worth different amounts to different clubs: a win only changes a
season if it changes what happens in October. So the value of a win is taken as
half "baseline" (every win sells tickets) and half "how much does one more win move
my October", with that second half measured against the average club.

    multiplier = 0.5 + 0.5 x (my October gain per win / the average club's)
                 kept between 0.5 and 2.5

"October gain per win" has two parts:

  1. How much one more win raises my odds of REACHING the postseason. This comes from
     the playoff-odds formula in odds.py: one formula for every date and every format,
     fed by the standings that morning (standings.py) and the club's last two seasons.
     In the offseason it is the same formula on Opening-Day morning. For later seasons
     the club's edge fades toward average (it keeps about two-thirds of it each year).

  2. A deep-run term: among clubs that reach the postseason, each extra win of quality
     measurably raises the odds of a pennant, so a club that is 95% to make it still has
     a reason to add talent. Without this term such a club would get the same multiplier
     as a club that is out of the race (the numbers are beside DEEP_RUN below).

A club five games out with ten to play gets almost nothing from one more win; a club
level with the last spot at the trade deadline gets about three times the average.

Everything here is computed from standings on or before the date and from seasons that
were already over. The postseason format is a rule that was public beforehand.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import odds, seasons, standings

PLAYOFF_SHARE_OF_WIN_VALUE = 0.5     # design choice, see module docstring
MULT_FLOOR, MULT_CEIL = 0.5, 2.5
HORIZON = 9
# Keep the deep-run term (part 2 above)? Yes. Checked with the new odds formula on every club and
# every morning of the normal seasons 1969-2020 (247,200 club-dates):
#   clubs at 95% or better to make it, WITHOUT the term: median multiplier 0.56 (middle 90% of them
#   0.50 to 0.90; one in nine exactly on the 0.5 floor). Clubs at 5% or worse: median 0.53. At the
#   trade deadline (55-63 games left) the two groups are at 0.61 and 0.53. So on playoff odds alone
#   a club that has all but clinched is valued like a club that is out of the race, and the grade
#   would lean toward telling it to sell at the deadline.
#   WITH the term the 95% clubs are at 1.79 at the deadline (middle 90%: 1.56 to 2.39) and 2.22 over
#   the whole season; clubs at 5% or worse do not move (0.53); clubs at 40-60% with 40-70 games
#   left go from 1.95 to 2.30.
# The slope behind the term is 0.090 per win on the pennant-odds logit (standard error 0.025, from
# 322 playoff clubs), so it is a real effect but not a sharply measured one, and the weight of one
# half on it is a design choice. Set DEEP_RUN = False to see the grades without it.
DEEP_RUN = True
MAX_RATE_PER_ROS_WIN = 4.0           # cap on the deep-run term late in a season, so September deals do not explode


@dataclass
class Club:
    team: str
    date: pd.Timestamp
    season: int
    in_season: bool
    sit: standings.Situation | None       # today's standings line (in season)
    last: dict | None                     # last completed season
    prev: dict | None                     # the season before that
    odds_now: float                       # chance of making the postseason in `season`
    exp_wd: list = field(default_factory=list)     # expected wins above/below 81, by season offset
    odds: list = field(default_factory=list)       # playoff odds by season offset
    mult: list = field(default_factory=list)       # win-value multiplier by season offset
    payroll: tuple | None = None          # (rank, clubs, dollars) for the most recent season with salary data
    odd_season: bool = False
    # how much one more win moves the odds of REACHING the postseason, as a multiple of the average
    # club-season (1.0), by season offset. This is the playoff-odds formula's own number, before the
    # deep-run term and before the 0.5-2.5 limits; the multiplier is built from it.
    lev: list = field(default_factory=list)
    pre_season: float = 0.0               # E: expected wins above .500 going into the season, from the last two seasons

    def multiplier(self, k: int, neutral: bool = False) -> float:
        if neutral:
            return 1.0
        return self.mult[min(k, len(self.mult) - 1)]


def _record(line: dict | None) -> tuple:
    """(wins above .500 per 162 games, decisions) of a completed season; nan when there is none."""
    if not line or (line["w"] + line["l"]) == 0:
        return float("nan"), float("nan")
    return float(odds.win_diff(line["w"], line["l"])), float(line["w"] + line["l"])


def _mult(october_ratio: float) -> float:
    s = PLAYOFF_SHARE_OF_WIN_VALUE
    return float(np.clip((1 - s) + s * october_ratio, MULT_FLOOR, MULT_CEIL))


def _october_ratio(gain: float, p: float, share: float, sched: int, c: dict, rate: float = 1.0) -> tuple:
    """(playoff leverage, October gain per win relative to the average club).

    gain   how much one more win adds to my odds of reaching the postseason
    p      my odds of reaching it
    rate   in season only: a win added over the rest of the season takes a player of
           1 / (share of the season left) wins of full-season quality, and quality is what
           the deep-run term is measured in
    The average club is the league-average club-season on Opening Day under the same format."""
    avg_gain, avg_p = _average_club(share, sched, tuple(sorted(c.items())))
    lev = gain / avg_gain
    if not DEEP_RUN:
        return lev, lev
    kappa = c["kappa"]
    return lev, (gain + kappa * p * rate) / (avg_gain + kappa * avg_p)


@functools.lru_cache(maxsize=None)
def _average_club(share: float, sched: int, c_items: tuple) -> tuple:
    """(gain per win, playoff odds) of the league-average club-season on Opening Day under a
    format. Worked out once per format and kept, because every club of that season shares it."""
    c = dict(c_items)
    return odds.lev_average(share, c, sched), odds.p_average(share, c, sched)


def club(team: str, date: pd.Timestamp, consts: dict) -> Club:
    c = consts["odds"]
    S = standings.table()
    sp = seasons.locate(date)
    prev_map = standings.franchise_prev()

    # the two most recent completed seasons, following the franchise through moves
    code1 = team if (sp.last_season, team) in S.final else prev_map.get((sp.last_season + 1, team))
    last = S.last_season(code1, sp.last_season) if code1 else None
    code2 = prev_map.get((sp.last_season, code1)) if code1 else None
    prev = S.last_season(code2, sp.last_season - 1) if code2 else None
    if last is not None:
        # The data has no postseason dates. Who won the pennant and the World Series is not known
        # until the Series is over, and it has ended as late as 4 November: a decision dated
        # before 10 November of that same year may say "made the postseason" but nothing more.
        last["october_known"] = not (date.year == last["year"] and date < pd.Timestamp(year=date.year, month=11, day=10))

    # E: what the club was expected to be going into the season, from those two records.
    # A club with no last season is a brand-new club (it gets the expansion-club expectation) only
    # if it really is about to play: it has a season this year or next. A name that never appears
    # among the major-league clubs (the transaction file has a few minor-league and foreign clubs)
    # is treated as an average club instead: nothing is known about it.
    if last is None and (sp.season, team) not in S.final and (sp.season + 1, team) not in S.final:
        E = 0.0
    else:
        E = float(odds.expected_edge(*_record(last), *_record(prev), c))
    # the format a club planned on for this season and the ones after it
    plan = standings.planning_format(sp.season)
    full = standings.FULL_SCHEDULE

    sit = S.situation(team, date) if sp.in_season else None
    exp_wd, p_by, lev_by, mult = [], [], [], []
    if sit is not None:
        # this season: the standings this morning
        T = float(odds.talent_edge(sit.w, sit.l, E, c))
        if sit.clinched:                    # 1981 only: a first-half winner is already in
            p0, gain0 = 1.0, 0.0
        else:
            sched = max(sit.sched, 1)
            p0 = float(odds.p_inseason(sit.margin, sit.games_left, T, sit.share, sched, c))
            gain0 = float(odds.lev_inseason(sit.margin, sit.games_left, T, sit.share, sched, c))
        # the yardstick is the average club-season under this season's format and schedule
        yard_sched = full if sit.year in standings.SCHEDULE_ASSUMED else sit.sched
        rate = min(1.0 / max(1.0 - sp.frac_played, 1e-6), MAX_RATE_PER_ROS_WIN)
        lev0, oct0 = _october_ratio(gain0, p0, sit.share, yard_sched, c, rate)
        exp_wd.append(162.0 * T)
        p_by.append(p0)
        lev_by.append(lev0)
        mult.append(_mult(oct0))
        edge, first_future = 162.0 * T, 1   # later seasons start from this season's edge
    else:
        edge, first_future = E, 0

    # seasons not yet started: the Opening-Day formula, with the edge fading by phi a year
    for k in range(first_future, HORIZON):
        p = odds.p_future(edge, k, plan.share, c, full)
        gain = odds.lev_future(edge, k, plan.share, c, full)
        lev, oct_ = _october_ratio(gain, p, plan.share, full, c)
        exp_wd.append(float(odds.future_edge(edge, k, c)))
        p_by.append(p)
        lev_by.append(lev)
        mult.append(_mult(oct_))

    pay = None
    for y, code in ((sp.season, team), (sp.last_season, code1)):
        # a season still being played: only what its Opening Day knew about the salary list
        ranks = standings.payroll_ranks_opening_day() if (sp.in_season and y == sp.season) else standings.payroll_ranks()
        if code and (y, code) in ranks and (not sp.in_season or y <= sp.season):
            # in the offseason the coming season's payroll is not set yet: use last season's
            if y == sp.season and not sp.in_season:
                continue
            pay = ranks[(y, code)] + (y,)
            break
    return Club(team=team, date=date, season=sp.season, in_season=bool(sp.in_season and sit is not None), sit=sit,
                last=last, prev=prev, odds_now=p_by[0], exp_wd=exp_wd, odds=p_by, mult=mult, payroll=pay,
                odd_season=bool(sit.odd) if sit is not None else False, lev=lev_by, pre_season=E)


def average_club(season: int, consts: dict) -> Club:
    """A perfectly average club (every multiplier 1.0): the 'my record does not matter' baseline."""
    return Club(team="AVG", date=pd.Timestamp(year=season, month=1, day=1), season=season, in_season=False,
                sit=None, last=None, prev=None, odds_now=float("nan"), exp_wd=[0.0] * HORIZON,
                odds=[float("nan")] * HORIZON, mult=[1.0] * HORIZON, lev=[1.0] * HORIZON)
