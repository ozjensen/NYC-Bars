"""The baseball calendar: which season a date belongs to and how far along it is.

A decision made between Opening Day and the last regular-season game is "in season".
Anything else is "offseason" and belongs to the NEXT season to be played
(a December 1992 signing is a 1993-season decision).
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

import pandas as pd

from . import sources


END_SHARE = 0.25     # a season's last day is the last day on which at least this share of its clubs played


@functools.lru_cache(maxsize=None)
def season_bounds() -> dict:
    """year -> (first game date, last regular-season day, typical games per club).

    The last day is the last date on which at least a quarter of the clubs played. A one-game
    tie-break (or a lone make-up game) played after everybody else had finished does not move
    the calendar: it changes the end by a day or two in 1973, 1978, 1980, 1981, 1995, 1998, 1999,
    2007, 2008, 2009, 2013 and 2018, and in no other season (checked when this rule was adopted)."""
    g = sources.games()
    out = {}
    for year, grp in g.groupby("year"):
        clubs = pd.concat([grp.vis, grp.home])
        per_club = clubs.value_counts()
        dates = pd.concat([grp.date, grp.date], ignore_index=True)
        per_day = pd.DataFrame({"date": dates.values, "club": clubs.values}).groupby("date").club.nunique()
        end = per_day[per_day >= END_SHARE * clubs.nunique()].index.max()
        out[int(year)] = (grp.date.min(), pd.Timestamp(end), int(per_club.median()))
    return out


@dataclass(frozen=True)
class SeasonPoint:
    season: int          # the season the decision is about
    in_season: bool
    frac_played: float   # share of the season's calendar already gone (0 in the offseason)
    last_season: int     # most recent COMPLETED season on that date


def locate(date: pd.Timestamp) -> SeasonPoint:
    b = season_bounds()
    y = date.year
    if y in b:
        start, end, _ = b[y]
        if start <= date <= end:
            span = max((end - start).days, 1)
            return SeasonPoint(y, True, min(max((date - start).days / span, 0.0), 1.0), y - 1)
        if date < start:
            return SeasonPoint(y, False, 0.0, y - 1)
        return SeasonPoint(y + 1, False, 0.0, y)
    # outside the game-log range: treat as offseason by month
    if date.month >= 10:
        return SeasonPoint(y + 1, False, 0.0, y)
    return SeasonPoint(y, False, 0.0, y - 1)
