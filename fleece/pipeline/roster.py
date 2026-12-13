"""The club depth chart: who a club had on a date, where each man fits, and what a
change is worth to THIS club.

Why this exists. grade.py values every player against a generic replacement player, so
a shortstop is worth the same to a club with a star at short as to a club with a hole
there. Real front offices trade from surplus to fill needs. This module is the layer
that knows the difference. It is not yet wired into the grade or the cards.

IMPORTANT: this module is on the decision side of the wall. It must never import
outcomes.py or realized.py, and nothing in a chart for date D may come from D or later.
tests/test_roster.py rebuilds charts and trade values with the future destroyed and
checks they do not change. What a chart for date D is built from:

  * completed seasons only (every season that was over before D) for results, playing
    time and games by position;
  * transactions dated before D. A date known only to the month counts from the first
    day of the NEXT month; one known only to the year counts from that Opening Day;
  * this season's debuts before D, and the club each man debuted with. Nothing else
    from a season in progress: the source tables are season totals, not daily, so a
    roster member's numbers this season cannot be dated. The one exception is a player
    who is part of the move being valued: his line comes from players.book().state()
    with the move's clubs, exactly as grade.py reads it.

Public API
----------
  members(team, date)                      -> list[Member]   the organisation's big leaguers that morning
  chart(team, date, consts=None)           -> DepthChart     slots, units, league ranks, strengths, weaknesses
  league(team_or_league, date, consts=None)-> dict           every club of that league on that date: code -> DepthChart
  marginal(team, date, add=[], remove=[], consts=None) -> Marginal
                                                             what a change is worth to this club, the new way
                                                             and the old way, with who displaces whom
  Piece(...)                               a player in a move when more than his id is needed (the clubs of the
                                           move, a projection supplied from elsewhere, seasons of control)

How a chart is built (the constants are fitted in pipeline/roster_fit.py; the study is
research/roster.md)
  1. members(): start from each man's last big-league club in a completed season, then
     walk his transactions up to the date. Men released or granted free agency are out
     until someone signs them. A man with no big-league game for two full seasons, and
     no move since, is dropped as stale.
  2. Every member gets the pipeline's own projection (projection.py) from completed
     seasons: this season, next season, the one after. In season, "this season" is the
     share of the calendar still to come.
  3. Hitters are dealt into the lineup to maximise projected wins: first the best nine
     (eight without a DH), then the best backups from who is left, then a third string.
     A man may play any position he has played enough in the last three completed
     seasons at full value, a position down the defensive spectrum from one of those at
     a discount, and DH at the same discount unless he is a DH already.
  4. A slot is worth  first string + w2 x second + w3 x third. Starters are sorted and
     weighted by place in the queue (five rotation places, then the spares), relievers
     the same. The weights say how much of each man's projection history shows turning
     up, relative to a regular: the bench and the sixth starter count because regulars
     get hurt.
  5. Every slot and unit is ranked against the other clubs of the league on the same
     date, built the same way. Top quarter of the league = a strength, bottom quarter
     = a weakness.
"""
from __future__ import annotations

import dataclasses
import functools
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from . import metric, players, projection, seasons, sources

HORIZONS = 3                         # this season, next season, the one after
PROJ_SEASONS = 5                     # seasons of projection kept on each man (the study looks further out than the chart)
FIELD = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF")
POS_COLS = (("G_c", "C"), ("G_1b", "1B"), ("G_2b", "2B"), ("G_3b", "3B"), ("G_ss", "SS"),
            ("G_lf", "LF"), ("G_cf", "CF"), ("G_rf", "RF"), ("G_dh", "DH"))
ROTATION_SLOTS = 5
STRINGS = 3                          # first string, a backup, a third man

# ---- membership rules (see members()) ----
MAX_GAP = 1          # seasons a man may miss entirely and still count: 1 = he played in one of the last two
#                      completed seasons, or the club acquired him since. Chosen in research/roster.md.

# ---- eligibility rules (see _eligibility()) ----
ELIG_SEASONS = 3     # completed seasons of games by position that are read
ELIG_MIN_GAMES = 15  # games at a position over those seasons to be trusted there at full value ...
ELIG_MIN_SHARE = 0.10   # ... and at least this share of his games in the field
# The defensive spectrum: a man trusted at the key may cover the listed positions without having played
# them, at a discount (constants: off_position). These are the moves the record shows clubs really make
# (research/roster.md lists how often each happens); a first baseman is not asked to play shortstop.
SPECTRUM = {
    "SS": ("2B", "3B"),
    "2B": ("3B",),
    "3B": ("1B",),
    "CF": ("LF", "RF"),
    "LF": ("RF", "1B"),
    "RF": ("LF", "1B"),
    "C": ("1B",),
    "1B": (),
    "DH": (),
}

# ---- the designated hitter ----
# American League from 1973. The National League used it in 2020 and from 2022, but 2020's rule came after
# that winter's decisions were made and no in-season 2020 decision is in the game, so a 2020 NL chart has
# no DH slot. research/roster.md prints DH games per club by league and season from the appearance file.
def has_dh(lg: str, season: int) -> bool:
    return (lg == "AL" and season >= 1973) or season >= 2022


# ---- what a strength or a weakness is ----
FLAG_SHARE = 0.25    # top / bottom quarter of the league (3 of 12 clubs, 4 of 14, 15 or 16)

# ---- the fitted constants, with stand-ins used only until roster_fit has run ----
DEFAULTS = {
    "lineup": {"w": [1.0, 0.35, 0.15]},
    "rotation": {"a": [1.0, 1.0, 1.0, 1.0, 1.0, 0.5, 0.3, 0.15]},
    "bullpen": {"b": [1.0, 1.0, 1.0, 0.8, 0.8, 0.6, 0.6, 0.3]},
    "off_position": 0.75,
    "fade": [1.0, 0.6, 0.4],
}
_CONSTS_FILE = Path(__file__).resolve().parent / "constants.json"

TO_TYPES = frozenset({"T", "Tp", "Tn", "Tr", "Tv", "P", "Pr", "Pv", "W", "Wf", "Wr", "Wv", "D", "Df", "Dm", "Dr",
                      "X", "Xe", "Xm", "Xp", "Xr", "C", "Cr", "A", "L", "Lr", "U", "F", "Fo", "Fb", "J", "Jr",
                      "M", "Mr", "V", "Zr"})
OUT_TYPES = frozenset({"R", "Fg", "Z", "Fv", "Vg"})
HOW = {"T": "trade", "Tp": "trade", "Tn": "sent back (refused to report)", "Tr": "sent back after a trade",
       "Tv": "trade voided", "P": "purchase", "Pr": "sent back after a purchase", "Pv": "purchase voided",
       "W": "waiver claim", "Wf": "waiver claim", "Wr": "sent back after a waiver claim", "Wv": "waiver claim voided",
       "D": "Rule 5 draft", "Df": "first-year draft", "Dm": "minor-league draft", "Dr": "returned after the Rule 5 draft",
       "X": "expansion draft", "Xe": "expansion draft", "Xm": "expansion draft", "Xp": "expansion draft",
       "Xr": "returned after the expansion draft", "C": "conditional deal", "Cr": "returned after a conditional deal",
       "A": "assigned", "L": "loan", "Lr": "returned from loan", "U": "unknown transaction", "F": "free-agent signing",
       "Fo": "free-agent signing", "Fb": "free-agent signing", "J": "jumped", "Jr": "returned", "M": "working agreement",
       "Mr": "working agreement ended", "V": "assigned by the league", "Zr": "came out of retirement"}


# =============================================================================== constants
@functools.lru_cache(maxsize=None)
def _file_consts() -> dict:
    return json.loads(_CONSTS_FILE.read_text()) if _CONSTS_FILE.exists() else {}


def _resolve(consts: dict | None) -> tuple:
    """(whole constants dict, roster constants, a hashable key for caches)."""
    consts = _file_consts() if consts is None else consts
    rc = consts.get("roster") or DEFAULTS
    key = json.dumps({"r": rc, "p": consts.get("projection")}, sort_keys=True)
    _CONSTS_BY_KEY[key] = consts
    return consts, rc, key


_CONSTS_BY_KEY: dict = {}


# =============================================================================== clubs
@functools.lru_cache(maxsize=None)
def _clubs() -> dict:
    """Club codes, franchises and leagues from Lahman's Teams table."""
    t = sources.teams()
    fr = dict(zip(t.team, t.franch))
    code = {(int(y), f): c for y, f, c in zip(t.year, t.franch, t.team)}
    lg = {(int(y), f): l for y, f, l in zip(t.year, t.franch, t.lg)}
    years = sorted(set(int(y) for y in t.year))
    by_year: dict = {}
    for (y, f), l in lg.items():
        by_year.setdefault((y, l), []).append(f)
    return {"fr": fr, "code": code, "lg": lg, "last": years[-1], "first": years[0], "by_year": by_year}


def franchise(team: str) -> str:
    """The franchise a club code belongs to (Montreal and Washington are one franchise). A name that
    is not a major-league club (a Japanese or Mexican club in the transaction file) is its own 'franchise'."""
    return _clubs()["fr"].get(team, team)


def _season_key(season: int) -> int:
    c = _clubs()
    return min(max(season, c["first"]), c["last"])


def code_in(fr: str, season: int) -> str | None:
    """The franchise's club code in a season (None if it did not exist)."""
    return _clubs()["code"].get((_season_key(season), fr))


def league_of(team: str, season: int) -> str | None:
    return _clubs()["lg"].get((_season_key(season), franchise(team)))


def league_clubs(lg: str, season: int) -> list:
    """Franchises in a league in a season."""
    return sorted(_clubs()["by_year"].get((_season_key(season), lg), []))


# =============================================================================== who a club had on a date
def _ymd(d: pd.Timestamp) -> int:
    return d.year * 10000 + d.month * 100 + d.day


@functools.lru_cache(maxsize=None)
def _bounds_int() -> dict:
    return {y: (_ymd(b[0]), _ymd(b[1])) for y, b in seasons.season_bounds().items()}


def _season_window(year: int) -> tuple:
    b = _bounds_int().get(year)
    return b if b else (year * 10000 + 401, year * 10000 + 1005)


@functools.lru_cache(maxsize=None)
def _timelines() -> dict:
    """Per player: big-league stints by season (club only: no results are kept here), every
    transaction with the day it can first be counted, and the debut date. Built once.
    A lookup for a date reads only the part of each list that lies before the date."""
    st = metric.player_stints()
    st = st[st.year >= 1955]
    stints: dict = {}
    for pid, year, stint, team in zip(st.pid, st.year, st.stint, st.team):
        stints.setdefault(pid, []).append((int(year), int(stint), team))
    for v in stints.values():
        v.sort()
    t = sources.transactions()
    t = t[t.pid.notna() & (t.year >= 1955) & (t.type.isin(TO_TYPES | OUT_TYPES))]
    order = np.lexsort((np.arange(len(t)), t.time.values, t.date.values))
    trans: dict = {}
    dates, types, frm, to, pids = t.date.values, t.type.values, t.from_team.values, t.to_team.values, t.pid.values
    for i in order:
        s = dates[i]
        y, m, d = int(s[:4]), int(s[4:6]), int(s[6:8])
        if m == 0:                       # some time before that season started: countable from Opening Day
            known = _season_window(y)[0] - 1
            sort = y * 10000
        elif d == 0:                     # day unknown: countable once the month is over
            known = y * 10000 + m * 100 + 32
            sort = y * 10000 + m * 100
        else:
            known = sort = y * 10000 + m * 100 + d
        ty = types[i]
        dest = to[i] if ty in TO_TYPES else ""
        if ty in TO_TYPES and dest == "":
            continue                     # a move with no destination on file tells us nothing
        trans.setdefault(pids[i], []).append((sort, known, ty, frm[i], dest))
    p = sources.people()
    debut = {pid: _ymd(d) for pid, d in zip(p.pid, p.debut) if not pd.isna(d)}
    name = dict(zip(p.pid, p.name))
    # which players ever touched which franchise, and over what years (to keep lookups short)
    touch: dict = {}

    def note(fr, pid, year):
        d = touch.setdefault(fr, {})
        lo, hi = d.get(pid, (year, year))
        d[pid] = (min(lo, year), max(hi, year))

    for pid, rows in stints.items():
        for year, _, team in rows:
            note(franchise(team), pid, year)
    for pid, rows in trans.items():
        for sort, _, _, _, dest in rows:
            if dest:
                note(franchise(dest), pid, sort // 10000)
    return {"stints": stints, "trans": trans, "debut": debut, "name": name, "touch": touch}


@functools.lru_cache(maxsize=None)
def _deaths() -> dict:
    """pid -> yyyymmdd of death, from Lahman's People table (sources.people() does not carry it).
    A man who died before the date is not on anybody's chart."""
    p = pd.read_csv(sources.RAW / "lahman" / "People.csv", encoding="utf-8-sig",
                    usecols=["playerID", "deathYear", "deathMonth", "deathDay"])
    p = p[p.playerID.notna() & p.deathYear.notna()]
    return {pid: int(y) * 10000 + int(m if m == m else 12) * 100 + int(d if d == d else 31)
            for pid, y, m, d in zip(p.playerID, p.deathYear, p.deathMonth, p.deathDay)}


@dataclass(frozen=True)
class Member:
    pid: str
    name: str
    how: str          # how we know he is here: "played here" / "debuted here this season" / the kind of move
    since: int        # yyyymmdd of the move that brought him, or the last completed season he played here
    last_played: int  # last completed season with a big-league game (0 if none: a debutant this season)


def _where(pid: str, D: int, sp, tl: dict):
    """(franchise or None, how, since, last completed season played) for a player on the morning of D.

    Reads only: stints of completed seasons (club and order), the club of a debut made
    before D this season, and transactions countable before D."""
    debut = tl["debut"].get(pid)
    if debut is None or debut >= D:
        return None
    died = _deaths().get(pid)
    if died is not None and died < D:
        return None
    rows = tl["stints"].get(pid, ())
    done = [r for r in rows if r[0] <= sp.last_season]
    trans = tl["trans"].get(pid, ())
    if done:
        year, _, team = done[-1]
        anchor = franchise(team)
        org, how, since = anchor, "played here", year
        start, end = _season_window(year)
        for sort, known, ty, frm, dest in trans:
            if known >= D:
                continue
            if sort < start:
                continue                        # before the season of his last stint: already reflected in it
            f_from = franchise(frm) if frm else ""
            f_to = franchise(dest) if dest else None
            if sort <= end:
                # during the season of his last stint: stints carry no dates, so a move is placed
                # relative to the stint by following the chain of clubs
                if f_to == anchor:
                    org, how, since = anchor, "played here", year
                elif f_from == org or (org is None and f_to is not None) or (f_from == "" and f_to is not None):
                    org, how, since = f_to, HOW.get(ty, ty), sort
                continue
            org, how, since = f_to, HOW.get(ty, ty), sort
        last_played = year
    else:
        # no completed season: he debuted this season, before D. The club is that of his first stint.
        first = [r for r in rows if r[0] == debut // 10000]
        if not first:
            return None
        org, how, since = franchise(first[0][2]), "debuted here this season", debut
        for sort, known, ty, frm, dest in trans:
            if known >= D or sort <= debut:
                continue
            org, how, since = (franchise(dest) if dest else None), HOW.get(ty, ty), sort
        last_played = 0
    return org, how, since, last_played


def _stale(since: int, last_played: int, sp) -> bool:
    """No big-league game for more than MAX_GAP full seasons and no move since."""
    if last_played == 0:
        return False
    seen = last_played
    if since > 9999:                              # a dated move: counts as being seen in the season before it
        y, m = since // 10000, (since // 100) % 100
        seen = max(seen, y if m >= 10 else y - 1)
    return sp.last_season - seen > MAX_GAP


@functools.lru_cache(maxsize=50000)
def _members(fr: str, D: int) -> tuple:
    tl = _timelines()
    date = pd.Timestamp(year=D // 10000, month=(D // 100) % 100, day=D % 100)
    sp = seasons.locate(date)
    out = []
    for pid, (lo, hi) in tl["touch"].get(fr, {}).items():
        if lo > sp.season or hi < sp.last_season - MAX_GAP - 1:
            continue
        w = _where(pid, D, sp, tl)
        if w is None or w[0] != fr or _stale(w[2], w[3], sp):
            continue
        out.append(Member(pid, tl["name"].get(pid, pid), w[1], w[2], w[3]))
    out.sort(key=lambda m: m.pid)
    return tuple(out)


def members(team: str, date: pd.Timestamp) -> list:
    """The organisation's big leaguers as known on the morning of `date`: every man who had played in
    the majors before that day and whose rights the club held. See the module docstring for the rules."""
    return list(_members(franchise(team), _ymd(pd.Timestamp(date))))


def where(pid: str, date: pd.Timestamp) -> str | None:
    """The franchise that held a player on the morning of `date` (None: nobody, or not yet a big leaguer)."""
    date = pd.Timestamp(date)
    sp = seasons.locate(date)
    w = _where(pid, _ymd(date), sp, _timelines())
    return None if w is None or _stale(w[2], w[3], sp) else w[0]


# =============================================================================== one man in a chart
@dataclass(frozen=True)
class Entry:
    pid: str | None
    name: str
    kind: str          # H hitter, SP starter, RP reliever
    pos: str           # main position: C, 1B ... DH, SP, RP
    age: int
    proj: tuple        # projected WAR: this season (the rest of it, in season), next season, the one after
    #                    (two further seasons are kept for the study; charts and trade values use the first three)
    elig: tuple        # positions he has played enough to be trusted at
    reach: tuple       # positions he could cover down the defensive spectrum, at a discount
    origin: str = "roster"     # roster / added / removed (a man in the move) / given (projection supplied)

    def label(self, h: int = 0) -> str:
        return f"{self.name} ({self.pos}, {self.age}, {self.proj[h]:.1f})"


@functools.lru_cache(maxsize=None)
def _games() -> dict:
    """(pid, season) -> games at each position, summed over clubs. Used for completed seasons only."""
    ap = sources.appearances()
    cols = [c for c, _ in POS_COLS]
    g = ap.groupby(["pid", "year"], sort=False)[cols].sum()
    vals = g.values.astype(float)
    return {k: vals[i] for i, k in enumerate(g.index)}


def _eligibility(pid: str, season: int, main: str) -> tuple:
    """(positions at full value, positions at a discount) for a hitter going into `season`."""
    games = _games()
    tot = np.zeros(len(POS_COLS))
    for y in range(season - ELIG_SEASONS, season):
        v = games.get((pid, y))
        if v is not None:
            tot = tot + v
    field_games = float(tot.sum())
    elig = []
    for (_, label), g in zip(POS_COLS, tot):
        if label == main or (g >= ELIG_MIN_GAMES and g >= ELIG_MIN_SHARE * field_games):
            elig.append(label)
    if main not in elig and main in [l for _, l in POS_COLS]:
        elig.append(main)
    reach = []
    for p in elig:
        for q in SPECTRUM.get(p, ()):
            if q not in elig and q not in reach:
                reach.append(q)
    return tuple(elig), tuple(reach)


def _spring(season: int) -> pd.Timestamp:
    """A date in the winter before `season`: every completed season is known, nothing of `season` is."""
    return pd.Timestamp(year=season, month=1, day=15)


def _entry_from_state(st: players.PlayerState, proj: list, origin: str) -> Entry:
    kind = st.kind
    pos = st.pos if kind == "H" else kind
    elig, reach = _eligibility(st.pid, st.season, pos) if kind == "H" else ((), ())
    return Entry(pid=st.pid, name=st.name, kind=kind, pos=pos, age=int(st.age), proj=tuple(float(x) for x in proj),
                 elig=elig, reach=reach, origin=origin)


@functools.lru_cache(maxsize=None)
def _base(pid: str, season: int, key: str) -> Entry:
    """A roster member going into `season`, from completed seasons only: role, positions and the pipeline's
    projection for `season` (a full one) and the two after. The same for every date that belongs to `season`."""
    consts = _CONSTS_BY_KEY[key]
    st = players.book().state(pid, _spring(season))
    if not st.debuted:
        # he debuted during `season`, before the chart's date: a big leaguer with no completed season yet
        st = dataclasses.replace(st, debuted=True)
    return _entry_from_state(st, projection.project(st, PROJ_SEASONS, consts), "roster")


def _rest_of_season(e: Entry, frac_left: float) -> Entry:
    if frac_left >= 1.0:
        return e
    return dataclasses.replace(e, proj=(e.proj[0] * frac_left,) + e.proj[1:])


# =============================================================================== deployment
@dataclass
class Deployment:
    """One horizon's lineup card: who is where, and what each slot and unit is worth."""
    h: int
    strings: dict            # position -> [(Entry, credited projection), ...] first string first
    rotation: list           # [(Entry, projection)] best first
    bullpen: list
    bench: list              # hitters with no place in the first three strings
    slot: dict               # slot name -> value (positions, SP1..SP5, "depth" starters, "RP")
    unit: dict               # lineup / rotation / bullpen / club -> value

    def place(self, pid) -> tuple | None:
        """(slot, string number from 1) of a man, or None if he is not on the card."""
        for s, men in self.strings.items():
            for k, (e, _) in enumerate(men):
                if e.pid == pid and pid is not None:
                    return s, k + 1
        for k, (e, _) in enumerate(self.rotation):
            if e.pid == pid and pid is not None:
                return ("SP", k + 1)
        for k, (e, _) in enumerate(self.bullpen):
            if e.pid == pid and pid is not None:
                return ("RP", k + 1)
        return None


_INFEASIBLE = -1e6


def _deal_hitters(hitters: list, slots: tuple, h: int, off: float) -> tuple:
    """Deal hitters into first, second and third strings. Each round is the assignment of the men still
    unplaced to the slots that maximises total projected wins (the Hungarian method)."""
    strings = {s: [] for s in slots}
    left = sorted(hitters, key=lambda e: (-e.proj[h], e.pid or e.name))
    for _ in range(STRINGS):
        if not left:
            break
        M = np.full((len(left), len(slots)), _INFEASIBLE)
        for i, e in enumerate(left):
            p = e.proj[h]
            for j, s in enumerate(slots):
                if s in e.elig:
                    M[i, j] = p + (2e-6 if s == e.pos else 1e-6)       # ties go to his own position
                elif s in e.reach or s == "DH":
                    M[i, j] = p * off
        rows, cols = linear_sum_assignment(M, maximize=True)
        used = set()
        for i, j in zip(rows, cols):
            if M[i, j] > _INFEASIBLE / 2:
                e = left[i]
                s = slots[j]
                credited = e.proj[h] if s in e.elig else e.proj[h] * off
                strings[s].append((e, credited))
                used.add(i)
        if not used:
            break
        left = [e for i, e in enumerate(left) if i not in used]
    return strings, left


def _deploy(entries: list, dh: bool, rc: dict, h: int) -> Deployment:
    slots = FIELD + (("DH",) if dh else ())
    w = rc["lineup"]["w"]
    a = rc["rotation"]["a"]
    b = rc["bullpen"]["b"]
    off = rc["off_position"]
    hitters = [e for e in entries if e.kind == "H"]
    strings, bench = _deal_hitters(hitters, slots, h, off)
    slot = {s: float(sum(w[k] * v for k, (_, v) in enumerate(men))) for s, men in strings.items()}
    sp = sorted((e for e in entries if e.kind == "SP"), key=lambda e: (-e.proj[h], e.pid or e.name))
    rp = sorted((e for e in entries if e.kind == "RP"), key=lambda e: (-e.proj[h], e.pid or e.name))
    rotation = [(e, e.proj[h]) for e in sp]
    bullpen = [(e, e.proj[h]) for e in rp]
    for k in range(ROTATION_SLOTS):
        slot[f"SP{k + 1}"] = float(a[k] * sp[k].proj[h]) if k < len(sp) else 0.0
    depth = float(sum(a[k] * e.proj[h] for k, e in enumerate(sp) if ROTATION_SLOTS <= k < len(a)))
    pen = float(sum(b[k] * e.proj[h] for k, e in enumerate(rp) if k < len(b)))
    slot["RP"] = pen
    unit = {"lineup": float(sum(slot[s] for s in slots)),
            "rotation": float(sum(slot[f"SP{k + 1}"] for k in range(ROTATION_SLOTS)) + depth),
            "bullpen": pen}
    unit["club"] = unit["lineup"] + unit["rotation"] + unit["bullpen"]
    return Deployment(h=h, strings=strings, rotation=rotation, bullpen=bullpen, bench=bench, slot=slot, unit=unit)


# =============================================================================== the chart
@dataclass
class Standing:
    value: float
    rank: int | None = None      # 1 = best in the league on that date
    of: int | None = None        # clubs in the league
    flag: str = ""               # "strength", "weakness" or ""


@dataclass
class DepthChart:
    team: str                    # club code in the chart's season
    franchise: str
    date: pd.Timestamp
    season: int
    in_season: bool
    frac_left: float             # share of this season still to come (1.0 in the offseason)
    league: str | None
    dh: bool
    entries: list                # every man, as Entry
    cards: list                  # Deployment for this season, next season, the one after
    slots: dict = field(default_factory=dict)     # slot -> Standing (this season)
    units: dict = field(default_factory=dict)     # lineup / rotation / bullpen / club -> Standing (this season)

    @property
    def card(self) -> Deployment:
        return self.cards[0]

    @property
    def strengths(self) -> list:
        return [k for k, s in {**self.units, **self.slots}.items() if s.flag == "strength"]

    @property
    def weaknesses(self) -> list:
        return [k for k, s in {**self.units, **self.slots}.items() if s.flag == "weakness"]

    def slot_names(self) -> list:
        return list(FIELD) + (["DH"] if self.dh else []) + [f"SP{k + 1}" for k in range(ROTATION_SLOTS)] + ["RP"]

    def men(self, slot: str, h: int = 0) -> list:
        """[(Entry, credited projection)] at a slot, first string first."""
        c = self.cards[h]
        if slot in c.strings:
            return c.strings[slot]
        if slot.startswith("SP") and slot[2:].isdigit():
            k = int(slot[2:]) - 1
            return c.rotation[k:k + 1]
        if slot == "RP":
            return c.bullpen
        return []


def _season_point(date: pd.Timestamp):
    sp = seasons.locate(date)
    return sp, (1.0 - sp.frac_played if sp.in_season else 1.0)


def _entries(fr: str, D: int, sp, frac_left: float, key: str) -> list:
    return [_rest_of_season(_base(m.pid, sp.season, key), frac_left) for m in _members(fr, D)]


def _build(fr: str, date: pd.Timestamp, entries: list, rc: dict) -> DepthChart:
    sp, frac_left = _season_point(date)
    lg = _clubs()["lg"].get((_season_key(sp.season), fr))
    dh = bool(lg) and has_dh(lg, sp.season)
    cards = [_deploy(entries, dh, rc, h) for h in range(HORIZONS)]
    c = DepthChart(team=code_in(fr, sp.season) or fr, franchise=fr, date=date, season=sp.season,
                   in_season=bool(sp.in_season), frac_left=float(frac_left), league=lg, dh=dh,
                   entries=list(entries), cards=cards)
    c.slots = {s: Standing(cards[0].slot[s]) for s in c.slot_names()}
    c.units = {u: Standing(v) for u, v in cards[0].unit.items()}
    return c


@functools.lru_cache(maxsize=20000)
def _chart(fr: str, D: int, key: str) -> DepthChart:
    date = pd.Timestamp(year=D // 10000, month=(D // 100) % 100, day=D % 100)
    sp, frac_left = _season_point(date)
    rc = _CONSTS_BY_KEY[key].get("roster") or DEFAULTS
    return _build(fr, date, _entries(fr, D, sp, frac_left, key), rc)


def _rank(charts: dict) -> None:
    """Fill in league ranks and flags, in place, for charts of one league on one date."""
    n = len(charts)
    if n < 2:
        return
    cut = math.ceil(n * FLAG_SHARE)
    names = set()
    for c in charts.values():
        names.update(c.slots)
    for group, keys in (("slots", sorted(names)), ("units", ["lineup", "rotation", "bullpen", "club"])):
        for k in keys:
            have = [(getattr(c, group)[k].value, f) for f, c in charts.items() if k in getattr(c, group)]
            have.sort(key=lambda x: (-x[0], x[1]))
            m = len(have)
            for i, (_, f) in enumerate(have):
                s = getattr(charts[f], group)[k]
                s.rank, s.of = i + 1, m
                s.flag = "strength" if i < cut and m == n else ("weakness" if i >= m - cut and m == n else "")


@functools.lru_cache(maxsize=4000)
def _league(lg: str, D: int, key: str) -> dict:
    date = pd.Timestamp(year=D // 10000, month=(D // 100) % 100, day=D % 100)
    sp = seasons.locate(date)
    charts = {f: _chart(f, D, key) for f in league_clubs(lg, sp.season)}
    _rank(charts)
    return charts


def league(team_or_league: str, date: pd.Timestamp, consts: dict | None = None) -> dict:
    """Every club of a league on a date, ranked against each other: {club code: DepthChart}.
    Give "AL" / "NL" or any club of the league."""
    date = pd.Timestamp(date)
    _, _, key = _resolve(consts)
    sp = seasons.locate(date)
    lg = team_or_league if team_or_league in ("AL", "NL") else league_of(team_or_league, sp.season)
    if lg is None:
        return {}
    return {c.team: c for c in _league(lg, _ymd(date), key).values()}


def chart(team: str, date: pd.Timestamp, consts: dict | None = None) -> DepthChart:
    """The club's depth chart on the morning of `date`, with every slot and unit ranked against the
    other clubs of its league on the same date."""
    date = pd.Timestamp(date)
    _, _, key = _resolve(consts)
    fr = franchise(team)
    sp = seasons.locate(date)
    lg = _clubs()["lg"].get((_season_key(sp.season), fr))
    if lg is not None:
        got = _league(lg, _ymd(date), key).get(fr)
        if got is not None:
            return got
    return _chart(fr, _ymd(date), key)


# =============================================================================== what a change is worth
@dataclass
class Piece:
    """A player in a move.

    pid        Lahman id (None for a man with no big-league record: then give proj, kind and pos)
    from_team  the club he is leaving, to_team the club he is joining (as grade.py passes them to
               players.book().state(); they decide which of this season's stints count as 'before the move')
    proj       optional projection supplied from elsewhere (a prospect rating, a free agent valued by the
               market module): wins this season (the REST of it, in season), next season, the one after.
               When given it replaces the pipeline projection.
    kind, pos  needed with proj when there is no big-league record: "H"/"SP"/"RP" and a position
    control    seasons the club would have him, counting this one (default: every season looked at)
    """
    pid: str | None = None
    from_team: str | None = None
    to_team: str | None = None
    proj: list | None = None
    kind: str | None = None
    pos: str | None = None
    name: str | None = None
    control: int = PROJ_SEASONS


@dataclass
class Marginal:
    team: str
    date: pd.Timestamp
    seasons: list                # the three seasons the numbers are for
    chart: list                  # change in the club's projected production THROUGH THE DEPTH CHART, by season,
    #                              in projection units (a regular stepping into an empty slot counts in full)
    old: list                    # the old way: sum of the added players' own projections minus the removed players'
    fade: list                   # share of the value that should run through the chart, by season (fitted)
    blend: list                  # fade x chart + (1 - fade) x old
    by_unit: list                # by season: {"lineup": .., "rotation": .., "bullpen": ..} change through the chart
    added: list                  # one dict per player added (see _story_added)
    removed: list                # one dict per player removed (see _story_removed)
    skipped: list                # players the chart cannot place (no big-league record and no projection given)
    before: DepthChart = None
    after: DepthChart = None

    @property
    def total_chart(self) -> float:
        return float(sum(self.chart))

    @property
    def total_old(self) -> float:
        return float(sum(self.old))

    @property
    def total_blend(self) -> float:
        return float(sum(self.blend))


def _as_piece(x) -> Piece:
    if isinstance(x, Piece):
        return x
    if isinstance(x, str):
        return Piece(pid=x)
    if isinstance(x, dict):
        return Piece(**x)
    # anything with the fields of moves.Asset
    return Piece(pid=getattr(x, "pid", None), from_team=getattr(x, "from_team", None) or None,
                 to_team=getattr(x, "to_team", None) or None, name=getattr(x, "name", None))


def _piece_entry(p: Piece, date: pd.Timestamp, consts: dict, origin: str, frm: str | None, to: str | None):
    """Entry for a man in the move, read as grade.py reads him. None if the chart cannot place him."""
    st = None
    if p.pid:
        st = players.book().state(p.pid, date, p.from_team or frm, p.to_team or to)
    if p.proj is not None:
        proj = [float(x) for x in p.proj][:PROJ_SEASONS]
        proj += [0.0] * (PROJ_SEASONS - len(proj))
        if st is not None and st.debuted:
            e = _entry_from_state(st, proj, "given")
            if p.kind:
                pos = p.pos or (p.kind if p.kind != "H" else e.pos)
                elig, reach = _eligibility(p.pid, st.season, pos) if p.kind == "H" else ((), ())
                e = dataclasses.replace(e, kind=p.kind, pos=pos, elig=elig, reach=reach)
        else:
            kind = p.kind or (st.kind if st is not None else None)
            if kind is None:
                return None
            pos = p.pos or (st.pos if st is not None and kind == "H" else (kind if kind != "H" else "UT"))
            if kind == "H" and pos in dict((l, 1) for _, l in POS_COLS):
                elig, reach = (pos,), tuple(SPECTRUM.get(pos, ()))
            else:
                elig, reach = (), ()
            age = int(st.age) if st is not None else 0
            e = Entry(pid=p.pid, name=p.name or (st.name if st is not None else "player"), kind=kind,
                      pos=pos if kind == "H" else kind, age=age, proj=tuple(proj), elig=elig, reach=reach,
                      origin="given")
    else:
        if st is None or not st.debuted:
            return None
        e = _entry_from_state(st, projection.project(st, PROJ_SEASONS, consts), origin)
    if p.name:
        e = dataclasses.replace(e, name=p.name)
    n = max(0, int(p.control))
    if n < PROJ_SEASONS:
        e = dataclasses.replace(e, proj=tuple(v if k < n else 0.0 for k, v in enumerate(e.proj)))
    return dataclasses.replace(e, origin="given" if p.proj is not None else origin), n


def _slot_label(place) -> str:
    if place is None:
        return "bench"
    s, k = place
    if s == "SP":
        return f"SP{k}" if k <= ROTATION_SLOTS else f"spare starter {k}"
    if s == "RP":
        return f"RP{k}"
    return s if k == 1 else f"{s} backup" if k == 2 else f"{s} third string"


def _man(e: Entry | None, h: int = 0) -> dict | None:
    return None if e is None else {"pid": e.pid, "name": e.name, "pos": e.pos, "age": e.age, "proj": float(e.proj[h])}


def _story_added(e: Entry, before: Deployment, after: Deployment, rc: dict) -> dict:
    """Where an added man lands and whom he pushes aside (this season's card)."""
    place = after.place(e.pid) if e.pid else None
    if place is None:   # a man with no id: find him by identity
        for s, men in after.strings.items():
            for k, (x, _) in enumerate(men):
                if x is e:
                    place = (s, k + 1)
        for k, (x, _) in enumerate(after.rotation):
            if x is e:
                place = ("SP", k + 1)
        for k, (x, _) in enumerate(after.bullpen):
            if x is e:
                place = ("RP", k + 1)
    out = {"pid": e.pid, "name": e.name, "pos": e.pos, "age": e.age, "proj": [float(v) for v in e.proj],
           "slot": _slot_label(place), "string": place[1] if place else None, "displaces": None,
           "displaced_to": None, "regular": False}
    if place is None:
        return out
    s, k = place
    if s == "SP":
        out["regular"] = k <= ROTATION_SLOTS
        if k <= ROTATION_SLOTS and len(before.rotation) >= ROTATION_SLOTS:
            x = before.rotation[ROTATION_SLOTS - 1][0]          # the man who loses the fifth place
            out["displaces"] = _man(x)
            out["displaced_to"] = _slot_label(after.place(x.pid))
    elif s == "RP":
        n = len(rc["bullpen"]["b"])
        out["regular"] = k <= n
        if k <= n and len(before.bullpen) >= n:
            x = before.bullpen[n - 1][0]
            out["displaces"] = _man(x)
            out["displaced_to"] = _slot_label(after.place(x.pid))
    else:
        out["regular"] = k == 1
        was = before.strings.get(s, [])
        if len(was) >= k:
            x = was[k - 1][0]
            out["displaces"] = _man(x)
            out["displaced_to"] = _slot_label(after.place(x.pid))
    return out


def _story_removed(e: Entry, before: Deployment, after: Deployment, rc: dict) -> dict:
    """Where a removed man stood and who steps up (this season's card)."""
    place = before.place(e.pid)
    out = {"pid": e.pid, "name": e.name, "pos": e.pos, "age": e.age, "proj": [float(v) for v in e.proj],
           "slot": _slot_label(place), "string": place[1] if place else None, "next_up": None,
           "next_up_from": None, "regular": False}
    if place is None:
        return out
    s, k = place
    if s == "SP":
        out["regular"] = k <= ROTATION_SLOTS
        if k <= ROTATION_SLOTS and len(after.rotation) >= ROTATION_SLOTS:
            x = after.rotation[ROTATION_SLOTS - 1][0]            # the man who takes the fifth place
            out["next_up"] = _man(x)
            out["next_up_from"] = _slot_label(before.place(x.pid))
    elif s == "RP":
        n = len(rc["bullpen"]["b"])
        out["regular"] = k <= n
        if k <= n and len(after.bullpen) >= n:
            x = after.bullpen[n - 1][0]
            out["next_up"] = _man(x)
            out["next_up_from"] = _slot_label(before.place(x.pid))
    else:
        out["regular"] = k == 1
        now = after.strings.get(s, [])
        if len(now) >= k:
            x = now[k - 1][0]
            out["next_up"] = _man(x)
            out["next_up_from"] = _slot_label(before.place(x.pid))
    return out


def marginal(team: str, date: pd.Timestamp, add=(), remove=(), consts: dict | None = None) -> Marginal:
    """What a change of personnel is worth to this club, with everything added and removed TOGETHER.

    add, remove   players, each one of: a Lahman id; a moves.Asset (or anything with pid, from_team,
                  to_team); a Piece (for a supplied projection or seasons of control); a dict of Piece fields.
    The chart is the club's on the morning of `date`. A removed player is always part of the 'before'
    chart (that he is being traded is itself the proof he was there). Players in the move are read as
    grade.py reads them: players.book().state(pid, date, from_team, to_team) and projection.project().

    Returns a Marginal: by season (this one, the next, the one after) the change through the depth chart
    and the change the old way (the players' own projections added up), the fitted share of each season
    that should run through the chart, and the blend of the two; plus, for each man added, whom he
    displaces, and for each man removed, who is next up.
    """
    date = pd.Timestamp(date)
    consts, rc, key = _resolve(consts)
    fr = franchise(team)
    sp, frac_left = _season_point(date)
    D = _ymd(date)
    adds, rems, skipped = [], [], []
    for x in add:
        p = _as_piece(x)
        got = _piece_entry(p, date, consts, "added", None, team)
        if got is None:
            skipped.append({"pid": p.pid, "name": p.name, "side": "add", "why": "no big-league record and no projection given"})
        else:
            adds.append(got[0])
    for x in remove:
        p = _as_piece(x)
        got = _piece_entry(p, date, consts, "removed", team, None)
        if got is None:
            skipped.append({"pid": p.pid, "name": p.name, "side": "remove", "why": "no big-league record and no projection given"})
        else:
            rems.append(got[0])
    base = _entries(fr, D, sp, frac_left, key)
    moving = {e.pid for e in adds + rems if e.pid}
    stay = [e for e in base if e.pid not in moving]
    before_entries = stay + rems
    after_entries = stay + adds
    before = _build(fr, date, before_entries, rc)
    after = _build(fr, date, after_entries, rc)
    w1 = 1.0   # values are in projection units already (weights are stored relative to a regular)
    chart_delta, old_delta, by_unit = [], [], []
    for h in range(HORIZONS):
        b, a = before.cards[h].unit, after.cards[h].unit
        chart_delta.append(float((a["club"] - b["club"]) / w1))
        by_unit.append({u: float(a[u] - b[u]) for u in ("lineup", "rotation", "bullpen")})
        old_delta.append(float(sum(e.proj[h] for e in adds) - sum(e.proj[h] for e in rems)))
    fade = [float(x) for x in rc["fade"]][:HORIZONS]
    fade += [0.0] * (HORIZONS - len(fade))
    blend = [fade[h] * chart_delta[h] + (1.0 - fade[h]) * old_delta[h] for h in range(HORIZONS)]
    return Marginal(team=code_in(fr, sp.season) or team, date=date,
                    seasons=[sp.season + h for h in range(HORIZONS)],
                    chart=chart_delta, old=old_delta, fade=fade, blend=blend, by_unit=by_unit,
                    added=[_story_added(e, before.cards[0], after.cards[0], rc) for e in adds],
                    removed=[_story_removed(e, before.cards[0], after.cards[0], rc) for e in rems],
                    skipped=skipped, before=before, after=after)


def cache_clear() -> None:
    """Forget everything computed (the data loaders' own caches are not touched)."""
    for f in (_file_consts, _clubs, _bounds_int, _timelines, _deaths, _members, _games, _base, _chart, _league):
        f.cache_clear()
    _CONSTS_BY_KEY.clear()
