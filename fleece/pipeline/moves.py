"""Turn the transaction database into decisions: trades, free-agent signings, Rule 5 picks.

Nothing here judges a move. It only assembles who went where, when, and flags the
things the grading model cannot handle (cash of unknown size, voided deals, etc.).
"""
from __future__ import annotations

import functools
from dataclasses import dataclass, field

import pandas as pd

from . import players, seasons, sources

FIRST, LAST = sources.FIRST_YEAR, sources.LAST_YEAR


@dataclass
class Asset:
    kind: str            # "mlb" (had big-league time on the date), "minor" (had none),
    #                      "ptbnl" (a player named later: unknown on the date)
    pid: str | None      # Lahman id, None for players who never reached the majors
    name: str            # real name (for the reveal only)
    from_team: str
    to_team: str
    named_on: str = ""   # for ptbnl: the date he was actually named (yyyymmdd)
    # minor leaguers only, attached by pool.attach_identities() when the pool is built (identity work may look
    # at later seasons; the grade reads only `identity`, to call prospects.record() with the real date)
    identity: object = None          # prospects.Identity
    returned_later: bool = False     # traded back to the club he left before that season was over
    reversed: bool = False           # prospects.looks_reversed(): the file probably has the direction wrong


@dataclass
class Trade:
    tid: int
    date: pd.Timestamp
    teams: tuple                     # the two clubs, alphabetical
    assets: list = field(default_factory=list)
    cash: list = field(default_factory=list)         # (from_team, to_team, text)
    flags: set = field(default_factory=set)

    def gets(self, team: str) -> list:
        return [a for a in self.assets if a.to_team == team]

    def gives(self, team: str) -> list:
        return [a for a in self.assets if a.from_team == team]

    def other(self, team: str) -> str:
        return self.teams[1] if self.teams[0] == team else self.teams[0]


def _pid(row):
    return row.pid if isinstance(row.pid, str) and row.pid else None


def _name_for(row, book) -> str:
    pid = _pid(row)
    return book.name(pid) if pid else row.player


@functools.lru_cache(maxsize=None)
def trades() -> list:
    """Every trade dated FIRST..LAST as a Trade, with flags instead of filtering.

    Flags:
      multi_team   more than two clubs        void         a row was voided/returned/refused
      cash         money changed hands        cash_amount  ... and the file gives the amount
      other_consid draft picks, bonus-pool slots or "future considerations"
      ptbnl_open   a player to be named who is never identified in the file
      ptbnl        a player to be named who was identified later (shown as unknown on the day)
      bad_date     day or month unknown       one_sided    a club gave up nothing the file records
      unmapped     a player id with no Lahman match
    """
    t = sources.transactions()
    book = players.book()
    rel = t[t.type.isin(["T", "Tp", "Tn", "Tr", "Tv"])]
    tids = set(rel[(rel.type == "T") & (rel.year >= FIRST - 1) & (rel.year <= LAST)].tid)
    rel = rel[rel.tid.isin(tids)]
    out = []
    for tid, grp in rel.groupby("tid", sort=True):
        base = grp[grp.type == "T"]
        if base.empty:
            continue
        first = base.date.min()
        date = sources.tran_date(first)
        flags = set()
        if date is None:
            flags.add("bad_date")
            date = pd.Timestamp(year=int(first[:4]), month=max(int(first[4:6]), 1), day=max(int(first[6:8]), 1))
        if not (FIRST <= date.year <= LAST):
            continue
        if (grp.type != "T").any():
            flags.add("void")
        clubs = sorted((set(base.from_team) | set(base.to_team)) - {""})
        if len(clubs) != 2:
            flags.add("multi_team")
        tr = Trade(tid=int(tid), date=date, teams=tuple(clubs[:2]), flags=flags)
        for r in base.itertuples(index=False):
            if r.player == "":
                txt = r.info.lower()
                if "$" in txt or "cash" in txt:
                    flags.add("cash")
                    if any(ch.isdigit() for ch in txt):
                        flags.add("cash_amount")
                if "player to be named" in txt and "or cash" not in txt:
                    flags.add("ptbnl_open")
                if "player to be named or cash" in txt:
                    flags.add("cash")
                if any(k in txt for k in ("slot", "pick", "considerations", "retention")):
                    flags.add("other_consid")
                if txt == "":
                    flags.add("other_consid")
                tr.cash.append((r.from_team, r.to_team, r.info))
                continue
            pid = _pid(r)
            if r.is_id and not pid:
                flags.add("unmapped")
            later = r.date > first
            if later:
                flags.add("ptbnl")
                kind = "ptbnl"
            else:
                person = book.person(pid) if pid else None
                debuted = bool(person is not None and not pd.isna(person.debut) and person.debut < date)
                kind = "mlb" if debuted else "minor"
            tr.assets.append(Asset(kind=kind, pid=pid, name=_name_for(r, book),
                                   from_team=r.from_team, to_team=r.to_team,
                                   named_on=r.date if later else ""))
        if len(clubs) == 2:
            for c in clubs:
                if not tr.gives(c) and not any(x[0] == c for x in tr.cash):
                    flags.add("one_sided")
                if not tr.gives(c):
                    flags.add("no_players_one_way")
        out.append(tr)
    return out


def trade_by_players(pids_any: list, year: int | None = None) -> list:
    """Find trades that include ALL the given player ids (handy for the famous-moves report)."""
    want = set(pids_any)
    hits = []
    for tr in trades():
        got = {a.pid for a in tr.assets if a.pid}
        if want <= got and (year is None or tr.date.year == year):
            hits.append(tr)
    return hits
