"""A club's situation on any date, from Retrosheet game logs.

`situation(team, date)` reports only what the standings page showed that morning:
record through the previous day, place in the division, games up or back of a
postseason spot under that season's format, and games left.

Postseason formats are read from the data (Lahman's division-winner and wild-card
flags), not assumed:
    two divisions per league, winners only          (no wild-card flags)
    three divisions plus N wild cards per league    (N = wild-card flags / 2)
Seasons where the standings on a given day did not mean what they usually mean
(1981 split season, 1994 no postseason, 2020 sixty games and sixteen clubs) are
marked odd=True; in-season decisions from those seasons are kept out of the game.
"""
from __future__ import annotations

import bisect
import functools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import seasons, sources

ODD_SEASONS = {1981, 1994, 2020}


@dataclass(frozen=True)
class Situation:
    team: str
    year: int
    w: int
    l: int
    games_left: int
    div_place: int          # 1 = first
    div_size: int
    div_margin: float       # games ahead of the next club if first, else minus games behind first
    wc_margin: float | None  # same idea for the last wild-card spot; None when there is no wild card
    margin: float           # the better of the two: distance from a postseason spot (+ inside, - outside)
    n_wc: int
    odd: bool

    @property
    def pct(self) -> float:
        return self.w / (self.w + self.l) if (self.w + self.l) else 0.5


class Standings:
    def __init__(self):
        g = sources.games()
        t = sources.teams()
        self.div = {(r.year, r.team): (r.lg, r.div) for r in t.itertuples(index=False)}
        self.final = {(r.year, r.team): (int(r.w), int(r.l), int(r.g)) for r in t.itertuples(index=False)}
        self.made = {(r.year, r.team): bool(r.div_win or r.wc_win) for r in t.itertuples(index=False)}
        self.n_wc = {}
        for year, grp in t.groupby("year"):
            self.n_wc[int(year)] = int(round(grp.wc_win.sum() / 2)) if year not in ODD_SEASONS else (1 if year == 1994 else 0)
        self.n_wc[1994] = 1   # three divisions and one wild card were in place; the postseason was never played
        # per club-season: sorted list of game dates and cumulative wins/losses after each game
        self._dates: dict = {}
        self._cum: dict = {}
        vis = pd.DataFrame({"year": g.year, "team": g.vis, "date": g.date, "win": (g.vis_r > g.home_r).astype(int),
                            "loss": (g.vis_r < g.home_r).astype(int)})
        home = pd.DataFrame({"year": g.year, "team": g.home, "date": g.date, "win": (g.home_r > g.vis_r).astype(int),
                             "loss": (g.home_r < g.vis_r).astype(int)})
        both = pd.concat([vis, home], ignore_index=True).sort_values(["year", "team", "date"], kind="stable")
        for (year, team), grp in both.groupby(["year", "team"], sort=False):
            self._dates[(int(year), team)] = grp.date.values
            self._cum[(int(year), team)] = (np.cumsum(grp.win.values), np.cumsum(grp.loss.values), len(grp))
        self.clubs = {}
        for (year, team) in self._dates:
            self.clubs.setdefault(year, []).append(team)

    def record(self, team: str, date: pd.Timestamp):
        """(wins, losses, games left) through the day before `date`, in date's calendar year."""
        key = (date.year, team)
        if key not in self._dates:
            return None
        i = bisect.bisect_left(self._dates[key], np.datetime64(date))
        w, l, n = self._cum[key]
        if i == 0:
            return 0, 0, n
        return int(w[i - 1]), int(l[i - 1]), int(n - i)

    def situation(self, team: str, date: pd.Timestamp) -> Situation | None:
        year = date.year
        rec = self.record(team, date)
        if rec is None or (year, team) not in self.div:
            return None
        lg, dv = self.div[(year, team)]
        table = {}
        for other in self.clubs.get(year, []):
            if (year, other) not in self.div or self.div[(year, other)][0] != lg:
                continue
            r = self.record(other, date)
            table[other] = (r[0], r[1], self.div[(year, other)][1])

        def ahead(a, b):   # games club a is ahead of club b
            return ((table[a][0] - table[b][0]) + (table[b][1] - table[a][1])) / 2.0

        mine = [c for c in table if table[c][2] == dv]
        order = sorted(mine, key=lambda c: (-(table[c][0] - table[c][1]), c))
        place = 1 + sum(1 for c in mine if ahead(c, team) > 0)
        leader = order[0]
        if place == 1:
            rest = [c for c in mine if c != team]
            div_margin = min(ahead(team, c) for c in rest) if rest else 0.0
        else:
            div_margin = -ahead(leader, team)
        n_wc = self.n_wc.get(year, 0)
        wc_margin = None
        if n_wc > 0:
            leaders = set()
            for d in {v[2] for v in table.values()}:
                clubs = [c for c in table if table[c][2] == d]
                leaders.add(sorted(clubs, key=lambda c: (-(table[c][0] - table[c][1]), c))[0])
            pool = [c for c in table if c not in leaders or c == team]
            others = sorted((c for c in pool if c != team), key=lambda c: (-(table[c][0] - table[c][1]), c))
            # the club that would hold the last wild card if `team` were not there
            if len(others) >= n_wc:
                cut = others[n_wc - 1]
                wc_margin = ahead(team, cut)
            else:
                wc_margin = 99.0
        margin = div_margin if wc_margin is None else max(div_margin, wc_margin)
        return Situation(team=team, year=year, w=rec[0], l=rec[1], games_left=rec[2], div_place=place,
                         div_size=len(mine), div_margin=float(div_margin),
                         wc_margin=None if wc_margin is None else float(wc_margin), margin=float(margin),
                         n_wc=n_wc, odd=year in ODD_SEASONS)

    def last_season(self, team: str, year: int) -> dict | None:
        """Final record and finish for `team` in completed season `year` (franchise moves are
        followed by Retrosheet code, so a relocated club may have no prior line)."""
        t = sources.teams()
        row = t[(t.year == year) & (t.team == team)]
        if row.empty:
            return None
        r = row.iloc[0]
        size = int(((t.year == year) & (t.lg == r.lg) & (t["div"] == r["div"])).sum())
        return {"year": int(year), "w": int(r.w), "l": int(r.l), "g": int(r.g), "rank": int(r["rank"]), "div_size": size,
                "playoffs": bool(r.div_win or r.wc_win), "pennant": bool(r.lg_win), "title": bool(r.ws_win)}


@functools.lru_cache(maxsize=None)
def table() -> Standings:
    return Standings()


@functools.lru_cache(maxsize=None)
def franchise_prev() -> dict:
    """(year, team) -> the same franchise's Retrosheet code the season before (handles moves and renames)."""
    t = sources.teams()
    by = {(r.year, r.franch): r.team for r in t.itertuples(index=False)}
    return {(r.year, r.team): by.get((r.year - 1, r.franch)) for r in t.itertuples(index=False)}


@functools.lru_cache(maxsize=None)
def payroll_ranks() -> dict:
    """(year, team) -> (rank, clubs, payroll) from Lahman salaries, 1985-2016 only."""
    s = sources.salaries()
    tot = s.groupby(["year", "team"]).salary.sum().reset_index()
    out = {}
    for year, grp in tot.groupby("year"):
        grp = grp.sort_values("salary", ascending=False).reset_index(drop=True)
        for i, r in enumerate(grp.itertuples(index=False)):
            out[(int(year), r.team)] = (i + 1, len(grp), float(r.salary))
    return out
