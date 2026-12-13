"""How long a club controls a player, and on what terms. Not in any source: estimated.

Four situations ("bases"):

  reserve   Before the 1976-77 offseason there was no free agency: a club held a
            player for as long as it wanted him. Valued over six seasons; no
            market salary to subtract.
  pre_arb / arb
            From 1976-77 on, a player needs six years of major-league service to
            be a free agent. Service is estimated from his debut date and how
            much he played each season (service.py). Seasons left = seasons
            until that estimate reaches six. These seasons are cheap: cost is a
            fitted share of market value by service class.
  contract  A player past six years of service is on a negotiated contract. Its
            end is taken from the next time the transaction file shows him
            granted free agency. That date is later than the decision, but the
            contract's end was public knowledge on the day; the risk is an
            extension signed AFTER the move, so the inferred length is capped.
  rental    Same, when the contract ends with the current season.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

import pandas as pd

from . import metric, players, seasons, service, sources

FREE_AGENCY_START = pd.Timestamp("1976-11-01")
# The arbitration ruling of 23 December 1975 ended the perpetual reserve clause. From then
# until the first free-agent class (November 1976) a player without a signed contract was
# "playing out his option" and everyone knew he could leave after the season.
OPTION_YEAR_START = pd.Timestamp("1975-12-23")
RESERVE_SEASONS_AFTER = 6      # 85% of a traded player's next twelve seasons of value fell inside six (research/control.md)
SERVICE_FOR_FREE_AGENCY = service.FA_YEARS - service.TOL


@dataclass
class Control:
    seasons_after: int        # seasons of control AFTER the season the decision is about
    basis: str                # reserve / pre_arb / arb / contract / rental
    service: float            # estimated years of service at the start of that season
    salary: float | None      # his salary for that season, where a source has it
    end_evidence: str = ""    # how the end of control was determined


@functools.lru_cache(maxsize=None)
def _fa_grants() -> dict:
    """pid -> sorted list of (timestamp, type) for every grant of free agency or release."""
    t = sources.transactions()
    g = t[t.pid.notna() & t.type.isin(["Fg", "R"]) & (t.month > 0)]
    out: dict = {}
    for r in g.itertuples(index=False):
        d = pd.Timestamp(year=r.year, month=r.month, day=max(r.day, 1))
        out.setdefault(r.pid, []).append((d, r.type))
    for v in out.values():
        v.sort()
    return out


@functools.lru_cache(maxsize=None)
def _salary_index() -> dict:
    out = {}
    s = sources.salaries()
    for (pid, year), v in s.groupby(["pid", "year"]).salary.max().items():
        out[(pid, int(year))] = float(v)
    ps = metric.player_seasons()
    for r in ps[ps.salary.notna()].itertuples(index=False):
        out.setdefault((r.pid, int(r.year)), float(r.salary))
    return out


def salary_for(pid: str, season: int) -> float | None:
    v = _salary_index().get((pid, season))
    return v if v and v > 0 else None


def _contract_last_season(pid: str, date: pd.Timestamp, book) -> tuple:
    """The last season of his current deal, read from the next grant of free agency."""
    for d, typ in _fa_grants().get(pid, []):
        if d > date:
            opening = seasons.season_bounds().get(d.year, (pd.Timestamp(year=d.year, month=4, day=1),))[0]
            last = d.year if d >= opening else d.year - 1
            return last, ("next free agency" if typ == "Fg" else "next release")
    years = book.years_played(pid)
    if years:
        return max(years), "last season played"
    return date.year, "none"


def of(st: players.PlayerState, date: pd.Timestamp, from_team, to_team, consts: dict) -> Control:
    book = players.book()
    svc = service.before_season(st.pid, st.season)
    cap = int(consts["control"]["contract_cap"])
    salary = salary_for(st.pid, st.season)
    if date < OPTION_YEAR_START:
        return Control(RESERVE_SEASONS_AFTER, "reserve", svc, None, "reserve clause")
    if date < FREE_AGENCY_START:
        # the changeover year: a man the record shows in the first free-agent class was
        # known to be playing out his option
        for d, typ in _fa_grants().get(st.pid, []):
            if typ == "Fg" and date < d <= pd.Timestamp("1977-03-01"):
                return Control(0, "rental", svc, salary, "played out his option in 1976")
    if svc < SERVICE_FOR_FREE_AGENCY:
        # seasons after this one until estimated service reaches six years
        import math
        svc_end = service.end_of_season(st, svc)
        seasons_after = max(0, math.ceil(SERVICE_FOR_FREE_AGENCY - svc_end - 1e-9))
        basis = "pre_arb" if svc < service.arb_years(st.season) - service.TOL else "arb"
        return Control(seasons_after, basis, svc, salary, "service time")
    last, how = _contract_last_season(st.pid, date, book)
    seasons_after = int(min(max(last - st.season, 0), cap))
    return Control(seasons_after, "contract" if seasons_after > 0 else "rental", svc, salary, how)


def share_era(season: int) -> str:
    return "through_1986" if season <= 1986 else "1987_1999" if season <= 1999 else "2000_on"


def cost_share(svc: float, season: int, consts: dict) -> float:
    """What a controlled season costs, as a share of the market price of his projected wins,
    by whole years of service entering that season (0-2 before arbitration, 3-5 arbitration)."""
    table = consts["control"]["cost_share"][share_era(season)]
    cls = int(min(max(svc + service.TOL, 0.0), 5.0))
    return float(table[cls])


def prospect_cost_share(date: pd.Timestamp, season: int, consts: dict, classes=(0, 1, 2, 3, 4, 5)) -> float:
    """Average cost share over a young player's controlled seasons, under the rules in force on
    `date`. Under the reserve clause there was no market wage to set against him: zero."""
    if date < OPTION_YEAR_START:
        return 0.0
    table = consts["control"]["cost_share"][share_era(season)]
    return float(sum(table[c] for c in classes) / len(classes))


def label(c: Control, in_season: bool) -> str:
    """The line shown on the card."""
    this = "this season" if in_season else "the coming season"
    if c.basis == "reserve":
        return "Reserve clause: club control with no end date"
    if c.basis in ("pre_arb", "arb"):
        n = c.seasons_after + (0 if in_season else 1)
        tag = "pre-arbitration" if c.basis == "pre_arb" else "arbitration years"
        if in_season:
            return (f"Club control: {c.seasons_after} more season{'s' if c.seasons_after != 1 else ''} after this one ({tag})"
                    if c.seasons_after else "Club control ends after this season")
        return f"Club control: {n} season{'s' if n != 1 else ''} ({tag})"
    if c.seasons_after == 0:
        return f"Contract: free agent after {this}"
    n = c.seasons_after + (0 if in_season else 1)
    if in_season:
        return f"Contract: {c.seasons_after} more season{'s' if c.seasons_after != 1 else ''} after this one"
    return f"Contract: {n} season{'s' if n != 1 else ''} left"
