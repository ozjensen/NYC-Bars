"""What actually happened after a move. Used ONLY for the reveal and the backtest.

Nothing in grade.py may import this module: the process grade never sees the future.
(tests/test_no_leak.py enforces that.)
"""
from __future__ import annotations

import pandas as pd

from . import players, seasons


def after(pid: str | None, date: pd.Timestamp, n_seasons: int, from_team: str | None = None,
          to_team: str | None = None) -> list:
    """Actual WAR season by season after `date`.

    Returns a list of n_seasons dicts. Entry 0 is the season the decision was about:
    the rest of it for an in-season move, all of it for an offseason move.
    Each dict: year, war (all clubs), war_new (with the club he moved to), played.
    A player who never reached the majors returns zeros.
    """
    sp = seasons.locate(date)
    out = []
    if pid is None:
        return [{"year": sp.season + k, "war": 0.0, "war_new": 0.0, "played": False} for k in range(n_seasons)]
    book = players.book()
    for k in range(n_seasons):
        year = sp.season + k
        stints = book.stints(pid, year)
        if k == 0 and sp.in_season:
            before, _ = book.split_at_move(pid, date, from_team, to_team)
            stints = stints[len(before):]
        war = sum(s.war for s in stints)
        war_new = sum(s.war for s in stints if to_team is not None and s.team == to_team)
        out.append({"year": year, "war": float(war), "war_new": float(war_new),
                    "played": any((s.pa + s.ipouts) > 0 for s in stints)})
    return out


def career_after(pid: str | None, date: pd.Timestamp, from_team=None, to_team=None) -> float:
    """All WAR from the move to the end of his career (or the end of the data)."""
    if pid is None:
        return 0.0
    book = players.book()
    sp = seasons.locate(date)
    total = 0.0
    for year in book.years_played(pid):
        if year < sp.season:
            continue
        stints = book.stints(pid, year)
        if year == sp.season and sp.in_season:
            before, _ = book.split_at_move(pid, date, from_team, to_team)
            stints = stints[len(before):]
        total += sum(s.war for s in stints)
    return float(total)


def tenure_with(pid: str | None, date: pd.Timestamp, team: str, from_team=None) -> dict:
    """WAR and seasons with `team` in the unbroken run of seasons starting at the move."""
    if pid is None:
        return {"war": 0.0, "seasons": 0, "last_year": None}
    book = players.book()
    sp = seasons.locate(date)
    war, n, last = 0.0, 0, None
    year = sp.season
    gap = 0
    while year <= 2026 and gap < 2:
        stints = book.stints(pid, year)
        if year == sp.season and sp.in_season:
            before, _ = book.split_at_move(pid, date, from_team, team)
            stints = stints[len(before):]
        mine = [s for s in stints if s.team == team]
        if mine:
            war += sum(s.war for s in mine)
            n += 1
            last = year
            gap = 0
        else:
            gap += 1
        year += 1
    return {"war": float(war), "seasons": n, "last_year": last}
