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


@functools.lru_cache(maxsize=None)
def season_bounds() -> dict:
    """year -> (first game date, last regular-season game date, typical games per club)."""
    g = sources.games()
    out = {}
    for year, grp in g.groupby("year"):
        per_club = pd.concat([grp.vis, grp.home]).value_counts()
        out[int(year)] = (grp.date.min(), grp.date.max(), int(per_club.median()))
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
