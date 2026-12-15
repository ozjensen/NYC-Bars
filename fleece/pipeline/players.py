"""What was known about a player on a given date.

`PlayerBook.state(pid, date, from_team, to_team)` returns only information that
existed on that date: completed seasons, this season up to the move (for a player
changing clubs in-season: his stints before the move), age, position and honours.
Nothing here may look past `date`. The outcome side lives in outcomes.py.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import metric, seasons, sources

POS_COLS = {"G_c": "C", "G_1b": "1B", "G_2b": "2B", "G_3b": "3B", "G_ss": "SS",
            "G_lf": "LF", "G_cf": "CF", "G_rf": "RF", "G_dh": "DH"}


@dataclass
class SeasonLine:
    year: int
    war: float
    pa: float
    ipouts: float
    gs_p: float
    g: float
    ops_plus: float
    era_plus: float
    war_bat: float = 0.0
    war_pitch: float = 0.0
    partial: bool = False     # True for "this season to date"
    played: bool = True

    @property
    def ip(self) -> float:
        return self.ipouts / 3.0


@dataclass
class PlayerState:
    pid: str
    name: str
    date: pd.Timestamp
    season: int               # the season the decision is about
    in_season: bool
    frac_played: float
    age: int                  # baseball age in `season`
    kind: str                 # "H" hitter, "SP" starter, "RP" reliever
    pos: str                  # C, 1B ... DH, SP, RP
    debuted: bool             # had appeared in the majors before `date`
    past: list                # SeasonLine for season-1, season-2, season-3 (most recent first)
    current: SeasonLine | None    # this season to date (in-season only)
    todate_ok: bool           # False if stints could not be cleanly split at the move date
    career_war: float
    mlb_seasons: int          # seasons with any big-league time before `season`
    debut: pd.Timestamp | None
    allstar: int = 0
    honours: list = field(default_factory=list)


def _blank(year: int, partial=False) -> SeasonLine:
    return SeasonLine(year, 0.0, 0.0, 0.0, 0.0, 0.0, np.nan, np.nan, 0.0, 0.0, partial, played=False)


class PlayerBook:
    def __init__(self):
        ps = metric.player_seasons()
        st = metric.player_stints()
        self._season = {(r.pid, r.year): r for r in ps.itertuples(index=False)}
        self._years = ps.groupby("pid").year.apply(list).to_dict()
        self._stints: dict = {}
        for r in st.itertuples(index=False):
            self._stints.setdefault((r.pid, r.year), []).append(r)
        p = sources.people()
        self._people = {r.pid: r for r in p.itertuples(index=False)}
        ap = sources.appearances()
        self._app: dict = {}
        self._app_by_pid: dict = {}
        for r in ap.itertuples(index=False):
            self._app.setdefault((r.pid, r.year), []).append(r)
            self._app_by_pid.setdefault(r.pid, {}).setdefault((r.pid, r.year), []).append(r)
        aw = sources.awards()
        keep = {"Most Valuable Player": "MVP", "Cy Young Award": "Cy Young", "Rookie of the Year": "Rookie of the Year",
                "Gold Glove": "Gold Glove", "Silver Slugger": "Silver Slugger"}
        aw = aw[aw.award.isin(keep)]
        self._awards: dict = {}
        for r in aw.itertuples(index=False):
            self._awards.setdefault(r.pid, []).append((int(r.year), keep[r.award]))
        asg = sources.allstars()
        self._asg: dict = {}
        for r in asg.itertuples(index=False):
            gid = str(r.gameID) if isinstance(r.gameID, str) else ""
            # gameID looks like ALS198307060: the game date is embedded
            try:
                d = pd.Timestamp(year=int(gid[3:7]), month=int(gid[7:9]), day=int(gid[9:11]))
            except Exception:
                d = pd.Timestamp(year=int(r.year), month=7, day=15)
            self._asg.setdefault(r.pid, set()).add(d)
        # every move between clubs, for ordering stints inside a season
        t = sources.transactions()
        mv = t[t.pid.notna() & (t.to_team != "") & t.type.isin(["T", "Tp", "P", "W", "D", "Dr", "F", "C", "Cr", "Pr", "Wr", "Tr", "X", "L", "Lr", "A"])]
        self._moves: dict = {}
        for r in mv.itertuples(index=False):
            self._moves.setdefault((r.pid, r.year), []).append((r.date, r.time, r.from_team, r.to_team, r.type))

    # ------------------------------------------------------------------ basics
    def person(self, pid):
        return self._people.get(pid)

    def name(self, pid) -> str:
        p = self._people.get(pid)
        return p.name if p is not None else str(pid)

    def season_line(self, pid, year) -> SeasonLine:
        r = self._season.get((pid, year))
        if r is None:
            return _blank(year)
        return SeasonLine(year, float(r.war), float(r.pa), float(r.ipouts), float(r.gs_p), float(r.g),
                          float(r.ops_plus), float(r.era_plus), float(r.war_bat), float(r.war_pitch))

    def stints(self, pid, year) -> list:
        return self._stints.get((pid, year), [])

    def years_played(self, pid) -> list:
        return self._years.get(pid, [])

    # ------------------------------------------------- stints before a mid-season move
    def split_at_move(self, pid, date: pd.Timestamp, from_team: str | None, to_team: str | None):
        """Return (stints played before the move, clean?) for an in-season change of clubs.

        The WAR file is by stint, not by date. A stint with the club he is leaving is
        "before" the move; a stint with the club he is joining is "after". The split is
        clean when exactly one cut point fits that pattern.
        """
        st = self.stints(pid, date.year)
        if not st:
            return [], True
        if from_team is None:
            return [], False
        teams = [s.team for s in st]
        n = len(st)
        cuts = []
        for k in range(0, n + 1):
            before_ok = (k == 0) or (teams[k - 1] == from_team) or (from_team not in teams and k < n)
            after_ok = (k == n) or (teams[k] == to_team)
            if k == n and teams[n - 1] != from_team:
                continue          # everything "before" must end with the club he is leaving
            if before_ok and after_ok:
                cuts.append(k)
        if len(cuts) == 1:
            return st[:cuts[0]], True
        if not cuts:
            return [], False
        # several candidates (he left a club and came back): order by his earlier moves that year
        dstr = date.strftime("%Y%m%d")
        earlier = sum(1 for m in self._moves.get((pid, date.year), []) if m[0] < dstr and m[2] != "")
        best = min(cuts, key=lambda k: abs(k - (earlier + 1)))
        return st[:best], False

    @staticmethod
    def _sum_stints(stints, year) -> SeasonLine:
        if not stints:
            return _blank(year, partial=True)
        pa = sum(s.pa for s in stints)
        ipo = sum(s.ipouts for s in stints)
        ops_w = sum(s.pa for s in stints if not np.isnan(s.ops_plus))
        era_w = sum(s.ipouts for s in stints if not np.isnan(s.era_plus))
        ops = sum(s.ops_plus * s.pa for s in stints if not np.isnan(s.ops_plus)) / ops_w if ops_w > 0 else np.nan
        era = sum(s.era_plus * s.ipouts for s in stints if not np.isnan(s.era_plus)) / era_w if era_w > 0 else np.nan
        return SeasonLine(year, float(sum(s.war for s in stints)), float(pa), float(ipo),
                          float(sum(s.gs_p for s in stints)), float(sum(s.g for s in stints)),
                          float(ops), float(era), float(sum(s.war_bat for s in stints)),
                          float(sum(s.war_pitch for s in stints)), partial=True, played=(pa + ipo) > 0)

    # ------------------------------------------------------------------ the state
    def state(self, pid, date: pd.Timestamp, from_team: str | None = None, to_team: str | None = None) -> PlayerState:
        sp = seasons.locate(date)
        person = self._people.get(pid)
        debut = person.debut if person is not None else None
        debuted = bool(debut is not None and not pd.isna(debut) and debut < date)
        past = [self.season_line(pid, sp.season - k) for k in (1, 2, 3)]
        current, ok = None, True
        if sp.in_season:
            before, ok = self.split_at_move(pid, date, from_team, to_team)
            current = self._sum_stints(before, sp.season)
        elif date.year == sp.season:
            # spring: nothing from this season yet
            current = None
        prior_years = [y for y in self.years_played(pid) if y < sp.season]
        career = sum(self._season[(pid, y)].war for y in prior_years)
        if current is not None:
            career += current.war
        birth_year = person.birth_year if person is not None else np.nan
        birth_month = person.birth_month if person is not None else 7
        age = int(sp.season - birth_year - (1 if birth_month > 6 else 0)) if not pd.isna(birth_year) else -1
        kind, pos = self._kind_and_pos(pid, sp.season, past, current, from_team, debuted)
        # honours known on the date: awards are voted after a season, so only earlier seasons count
        hon = [(y, a) for (y, a) in self._awards.get(pid, []) if y < sp.season and not (sp.in_season is False and y == sp.last_season and date.month in (10,) )]
        asg = sum(1 for d in self._asg.get(pid, set()) if d < date)
        return PlayerState(pid=pid, name=person.name if person is not None else str(pid), date=date,
                           season=sp.season, in_season=sp.in_season, frac_played=sp.frac_played, age=age,
                           kind=kind, pos=pos, debuted=debuted, past=past, current=current, todate_ok=ok,
                           career_war=float(career), mlb_seasons=len(prior_years), debut=debut,
                           allstar=asg, honours=sorted(hon))

    def _kind_and_pos(self, pid, season, past, current, from_team, debuted=None):
        lines = [l for l in ([current] if current is not None else []) + past[:2] if l is not None and l.played]
        if not lines:
            lines = [l for l in past if l.played]
        ipo = sum(l.ipouts for l in lines)
        pa = sum(l.pa for l in lines)
        if ipo > pa * 0.75 and ipo > 0:
            g = sum(l.g for l in lines)
            gs = sum(l.gs_p for l in lines)
            kind = "SP" if g > 0 and gs / g >= 0.5 else "RP"
            return kind, kind
        # position players: most games by position over the two most recent seasons with data
        tally: dict = {}
        seen = 0
        old_club_rows = []
        for y in (season, season - 1, season - 2, season - 3):
            rows = self._app.get((pid, y), [])
            if y == season:
                # this season's appearance totals include games after the move; only use the old club's row
                rows = [r for r in rows if from_team is not None and r.team == from_team] if current is not None else []
                old_club_rows = rows
            if not rows:
                continue
            for r in rows:
                for col, label in POS_COLS.items():
                    v = getattr(r, col, 0)
                    if v and not pd.isna(v):
                        tally[label] = tally.get(label, 0) + float(v)
            seen += 1
            if seen >= 2:
                break
        if not tally:
            return self._career_role(pid, season, debuted, old_club_rows)
        return "H", max(tally, key=tally.get)

    def _career_role(self, pid, season, debuted=None, old_club_rows=()):
        """Position for a man with no recent big-league record. What position a player
        plays is a fixed trait known to every scout on the day, not a result, so for a
        man who has not debuted BY THE DAY it is read from his whole career; for one who
        has, from the seasons before this one plus this season's games with the club he
        is leaving (`old_club_rows`, which the caller has already cut to that club).

        `debuted` is the caller's answer for the day itself. It used to be worked out here
        by YEAR (debut year before this season), so a man who debuted earlier in the very
        season of an in-season decision, with nothing in the field for the club he was
        leaving, was read from his whole later career. Found by the full no-future-data
        run of 15 December 2026: one card in 2,059 decisions (a rookie with no games in
        the field for the club he was leaving, shown as "CF")."""
        if debuted is None:
            p = self._people.get(pid)
            debut = p.debut if p is not None else None
            debut_year = debut.year if (debut is not None and not pd.isna(debut)) else None
            debuted = debut_year is not None and debut_year < season
        groups = [rows for (q, y), rows in self._app_by_pid.get(pid, {}).items() if not (debuted and y >= season)]
        if debuted:
            groups.append(list(old_club_rows))
        g_p, g_all, tally = 0.0, 0.0, {}
        for rows in groups:
            for r in rows:
                g_p += float(r.G_p or 0)
                g_all += float(r.G_all or 0)
                for col, label in POS_COLS.items():
                    v = getattr(r, col, 0)
                    if v and not pd.isna(v):
                        tally[label] = tally.get(label, 0) + float(v)
        if g_all > 0 and g_p / g_all > 0.5:
            return "SP", "P"
        if not tally:
            return "H", "UT"
        return "H", max(tally, key=tally.get)


@functools.lru_cache(maxsize=None)
def book() -> PlayerBook:
    return PlayerBook()
