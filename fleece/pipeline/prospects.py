"""What was on record about a minor leaguer on the morning of a decision.

Owner's rule 3: "Minor leaguers cannot be unknowns." This module turns a name in the
transaction file into a dated scouting record: who he is, how old, what he plays, how he
was drafted, and his recent minor-league seasons measured against his own league.

It is the ONLY module that reads the prospect sources (the Chadwick register and MLB's
public stats service, downloaded by pipeline/fetch_prospects.py), so another source can
be swapped in here.

Three layers, in this order in the file:

  LOADERS    zero-argument cached functions, each returning one DataFrame:
               register()  persons()  draft_picks()  affiliates()
               player_lines()  player_fielding()        (traded / Rule 5 players, season totals by club)
               game_lines()  game_fielding()  game_files()   (the same players GAME BY GAME, with dates,
                                                        for the season in which each was moved; 2005 on)
               league_lines()  league_fielding()        (EVERY minor leaguer, by level and league)
               league_baselines()                       (computed from league_lines())
               level_lines()                            (a cross-check of league_lines(), nothing else)
             Parsed tables are cached under data/derived/prospects/ (safe to delete).

  IDENTITY   resolve(name, pid, date, from_team) -> Identity
             Answers only "who was this". It may look at later seasons to do so.

  RECORD     state(name, pid, date, from_team) -> ProspectState       a traded / Rule 5 player on a date
             league_state(mlbam, season)        -> ProspectState       any minor leaguer at season's end
             features(state)                    -> flat dict of numbers for the rating model
             Both routes end in the same pure function, build_state(), which is given only
             rows dated before the decision.

What "dated before the decision" means here (rule 1, never use a move's own future):
  * completed seasons before the date, with any club;
  * in the season of an in-season move, his GAMES DATED BEFORE THE DAY WITH THE CLUBS OF THE
    ORGANISATION HE IS LEAVING, added up from the game-by-game files. A game played on the day
    itself is not counted (the record is that morning's). Games for any other club are left
    out, because the transaction file's day is sometimes late: 13 of 823 such men already have
    a game for the club they are joining dated before it. When he has games before the day for
    another club the record says so (todate_partial). The source dates games from the 2005
    season on (FIRST_GAMELOG);
  * in a season before 2005 there are only season totals per club, and a total carries no
    dates. "His total with the club he left" was the first design, on the reasoning that such
    a line must have been compiled before he left; an independent check against the dated
    games of 2006-2019 showed that it is not always so (2 lines of 729 held games played after
    the day the transaction file gives, and 33 held a game played on the day). So for a move
    during a season before 2005 NO this-season line is given, to anyone: the rule depends on
    the date alone. UNDATED_TODATE switches the old lines back on (the owner's call; see
    the report for what it risks);
  * a hitter's position only from games by position played before the date (on record from
    2005). The person file's primary position is NOT used for it: it is a whole-career label,
    and it was measured to differ between men who reached the majors and men who did not;
  * a draft from 15 June of its year; a first professional season once it is over, or once
    games of his that season are on record;
  * never: later seasons, the register's last season or big-league seasons, and never the
    person file's debut date, last-played date, "active" flag, current age or uniform number
    (persons() does not even load them).
ONE thing is read that is not a dated fact, the documented exception: for a man with no
playing time on record before the date, whether the person file calls him a pitcher, calls
him anything else (he is then a hitter), or gives no position (he then has no role). Nothing
more of that label is used. It agrees with what a man did in his first season on record for
98% of players, the same for those who reached the majors and those who did not (the report
has the numbers). Building a record never reads a row of the transaction file dated after the
day, and with UNDATED_TODATE off it reads no row of it at all. Ages are whole years, and a
birth date of 1 January is treated as a birth YEAR (it is the source's placeholder). tests/test_prospects.py rebuilds records inside a copy of the data with everything later
destroyed and requires them identical.

Not park-adjusted: every index below compares a player with his league that season, not
with his home park. One more consequence of rule 1: a league's averages for a season are not
known until the season is over, so a THIS-SEASON-TO-DATE line is measured against the same
league's averages of the last completed season, never against this season's.

Run:  python -m pipeline.prospects      writes reports/prospects_data.md
"""
from __future__ import annotations

import dataclasses
import functools
import gzip
import hashlib
import json
import pickle
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import fetch_prospects as fp
from . import seasons as calendar
from . import sources

CACHE = sources.DERIVED / "prospects"
CACHE_VERSION = 3            # bump when a parser changes what it returns

# ------------------------------------------------------------------ constants (design choices, one place)
STATS_ERA_START = pd.Timestamp(1990, 11, 1)
"""Decisions on or after this day show minor-league season lines ("stats" era); earlier
decisions show age and pedigree only ("pedigree" era). It depends on the date and nothing
else. Why this day: see the coverage table in reports/prospects_data.md."""

FIRST_STATS, LAST_STATS = fp.FIRST_STATS, fp.LAST_STATS
FIRST_FIELDING = 2005        # the source has no fielding (position) rows before this season
FIRST_GAMELOG = fp.FIRST_GAMELOG
"""The first season whose games the source dates one by one (2005). From it on, an in-season
record's THIS SEASON TO DATE is his games dated before the decision day. Before it no to-date
line is given at all, unless UNDATED_TODATE is switched on."""
UNDATED_TODATE = False
"""THE OWNER'S CALL. False: a decision during a season before FIRST_GAMELOG shows completed
seasons only (the same for every player, so it cannot hint at anything). True: such a decision
shows his season TOTAL with the clubs of the organisation he is leaving, as the first design
did. That total is right only if he really left on the day the transaction file gives; where
it can be checked against dated games (2006-2019) 2 of 729 such totals held games played after
that day, and before 2005 the calendar alone proves 5 impossible (the report, section 4, has
the counts of the current build). A total that holds more games than the calendar allows is
withheld (CALENDAR), the rest cannot be told apart; and the few trades that send a man back to
the same club that season must then stay out of the question pool: returned_later() finds
them for the pool stage. A record itself never reads a later trade row, switch on or off."""
CALENDAR = {11: (4, 1), 12: (4, 1), 13: (4, 1), 14: (4, 1), 15: (6, 1), 16: (6, 1), 17: (5, 15), 19: (3, 1)}
"""Used only when UNDATED_TODATE is on: (month, day) before which no regular-season game at a
level is on record in any dated season (2005-2019); tests/test_prospects.py checks it against
the game-by-game files. A season total with more games than days since that day is impossible."""
CALENDAR_SLACK = 2           # doubleheaders: games may exceed days by this many before a total is called impossible
DAYS_PER_START = 4.0         # ... and a starter cannot have started more often than once in this many days
SEASONS_SHOWN = 3            # completed seasons on a record, most recent first
DRAFT_LOOKBACK = 8           # identity: "drafted by this organisation in the previous N drafts"
DRAFT_KNOWN_FROM = (6, 15)   # a June draft counts as on record from 15 June of its year
REAL_PA = 50                 # "real playing time" at a level: plate appearances for a hitter ...
REAL_OUTS = 45               # ... outs (15 innings) for a pitcher
PITCHER_SHARE = 0.75         # he is a pitcher when outs recorded > 0.75 x plate appearances (as metric.py)
INDEX_CAP = 999.0            # a run-prevention index for a pitcher who allowed no runs
BASELINE_LOOKBACK = 3        # a to-date line is measured against the league's most recent COMPLETED season,
#                              looking back at most this many seasons (see _prior_baselines)

# Levels. 11-16 are the source's codes. Three of ours, so that unlike things are not mixed:
TRIPLE_A, DOUBLE_A, HIGH_A, SINGLE_A, SHORT_A, ROOKIE = 11, 12, 13, 14, 15, 16
FOREIGN_ROOKIE = 17          # Dominican and Venezuelan Summer Leagues (the source files them under Rookie)
MEXICAN = 19                 # Mexican League: the source files it under Triple-A, but it is independent
LEVEL_NAME = {11: "Triple-A", 12: "Double-A", 13: "High-A", 14: "Single-A", 15: "Short-season A",
              16: "Rookie", 17: "Foreign rookie", 19: "Mexican League"}
LEVEL_RANK = {11: 6, 12: 5, 13: 4, 14: 3, 15: 2, 16: 1, 17: 0}      # the ladder; the Mexican League is not on it
LEAGUE_MEXICAN = 125
LEAGUES_FOREIGN = (130, 134)                                       # Dominican, Venezuelan Summer League
NO_ORG = 11                  # parentOrgId 11 = "Office of the Commissioner": not a club's affiliate

# Seasons the source does not hold. Checked against the service itself (see the report).
SOURCE_GAPS = (
    (lambda s: s < 1988, "no minor-league seasons on record before 1988"),
    (lambda s: s == 1989, "1989: no short-season, Rookie or South Atlantic League lines on record"),
    (lambda s: s == 1992, "1992: no Carolina League or Florida State League lines on record"),
    (lambda s: 1988 <= s <= 2005, "no Dominican Summer League lines before 2006 (Venezuelan: before 2005)"),
    (lambda s: 1988 <= s < 2005, "no games by position on record before 2005: a hitter's position is not known "
                                 "from those seasons"),
    (lambda s: s == 2020, "2020: no minor-league season was played"),
)

HIT = ["g", "pa", "ab", "h", "d2", "d3", "hr", "bb", "so", "hbp", "sf", "sb"]
PIT = ["g", "gs", "outs", "h", "r", "er", "bb", "so", "hr", "bf"]
_HIT_SRC = {"g": "gamesPlayed", "pa": "plateAppearances", "ab": "atBats", "h": "hits", "d2": "doubles",
            "d3": "triples", "hr": "homeRuns", "bb": "baseOnBalls", "so": "strikeOuts", "hbp": "hitByPitch",
            "sf": "sacFlies", "sb": "stolenBases"}
_PIT_SRC = {"g": "gamesPlayed", "gs": "gamesStarted", "outs": "outs", "h": "hits", "r": "runs",
            "er": "earnedRuns", "bb": "baseOnBalls", "so": "strikeOuts", "hr": "homeRuns", "bf": "battersFaced"}
STAT_COLS = ["g", "gs", "pa", "ab", "h", "d2", "d3", "hr", "bb", "so", "hbp", "sf", "sb", "outs", "r", "er", "bf"]

# The ONLY fields ever read from a one-player record. Everything else in it is either a later
# fact (mlbDebutDate, lastPlayedDate, active, currentAge, primaryNumber, deathDate, draftYear,
# height and weight as last listed) or not needed.
PERSON_FIELDS = ("id", "fullName", "firstName", "lastName", "useName", "birthDate", "batSide", "pitchHand",
                 "primaryPosition")
PERSON_FORBIDDEN = ("mlbDebutDate", "lastPlayedDate", "active", "currentAge", "primaryNumber", "deathDate",
                    "draftYear", "height", "weight", "isVerified", "nickName")

norm_name = fp.norm_name


# ================================================================== the cache
def _fingerprint(paths: list) -> str:
    h = hashlib.sha256(str(CACHE_VERSION).encode())
    for p in sorted(paths):
        st = p.stat()
        h.update(f"{p.name}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def _cached(name: str, paths: list, build) -> pd.DataFrame:
    """A parsed table, re-read from data/derived/prospects/<name>.pkl when the raw files it was
    parsed from have not changed (same names, sizes and modification times). Deleting the
    folder only costs the time to parse again."""
    want = _fingerprint(paths)
    out = CACHE / f"{name}.pkl"
    if out.exists():
        try:
            with open(out, "rb") as fh:
                got, table = pickle.load(fh)
            if got == want:
                return table
        except Exception:
            pass
    table = build()
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    with open(tmp, "wb") as fh:
        pickle.dump((want, table), fh, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(out)
    return table


def _json(path: Path):
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    return json.loads(raw)


def _need(paths: list, what: str) -> list:
    if not paths:
        raise SystemExit(f"{what} missing under data/raw: run python -m pipeline.fetch_prospects")
    return paths


# ================================================================== loaders
@functools.lru_cache(maxsize=None)
def register() -> pd.DataFrame:
    """Everyone the Chadwick register lists as a professional player or gives an MLB or
    Baseball-Reference id. FOR IDENTITY WORK and for birth date / first professional season.

    Columns: key (register id), mlbam, bbref, name_first, name_last, name_given, name_nick,
    birth_year, birth_month, birth_day, pro_first, pro_last, mlb_first, mlb_last (years; NaN
    when unknown). mlb_first / mlb_last / pro_last are LATER facts: resolve() may use them to
    tell two men apart; nothing that builds a record reads them."""
    paths = _need(sorted(fp.CHADWICK.glob("people-*.csv")), "The Chadwick register is")

    def build():
        cols = ["key_uuid", "key_mlbam", "key_bbref", "name_first", "name_last", "name_given", "name_nick",
                "birth_year", "birth_month", "birth_day", "pro_played_first", "pro_played_last",
                "mlb_played_first", "mlb_played_last"]
        r = pd.concat([pd.read_csv(p, dtype=str, keep_default_na=False, usecols=cols, encoding="utf-8")
                       for p in paths], ignore_index=True)
        r = r[(r.pro_played_first != "") | (r.key_mlbam != "") | (r.key_bbref != "")]
        out = pd.DataFrame({
            "key": r.key_uuid, "mlbam": pd.to_numeric(r.key_mlbam, errors="coerce"),
            "bbref": r.key_bbref.where(r.key_bbref != "", None),
            "name_first": r.name_first, "name_last": r.name_last, "name_given": r.name_given,
            "name_nick": r.name_nick,
        })
        for src, dst in (("birth_year", "birth_year"), ("birth_month", "birth_month"), ("birth_day", "birth_day"),
                         ("pro_played_first", "pro_first"), ("pro_played_last", "pro_last"),
                         ("mlb_played_first", "mlb_first"), ("mlb_played_last", "mlb_last")):
            out[dst] = pd.to_numeric(r[src], errors="coerce")
        return out.reset_index(drop=True)

    return _cached("register", paths, build)


def _person_row(p: dict) -> tuple:
    """The permitted fields of a one-player record, and nothing else."""
    got = {k: p.get(k) for k in PERSON_FIELDS}
    return (got["id"], got["fullName"] or "", got["firstName"] or "", got["lastName"] or "", got["useName"] or "",
            got["birthDate"], (got["batSide"] or {}).get("code"), (got["pitchHand"] or {}).get("code"),
            (got["primaryPosition"] or {}).get("abbreviation"))


_PERSON_COLS = ["mlbam", "name", "name_first", "name_last", "name_use", "birth_date", "bats", "throws", "pos"]


def _person_paths() -> list:
    return (sorted((fp.MLBAM / "people_bulk").glob("*.json.gz")) + sorted((fp.MLBAM / "people").glob("*_person.json"))
            + sorted((fp.MLBAM / "draft").glob("*.json")))


@functools.lru_cache(maxsize=None)
def persons() -> pd.DataFrame:
    """One row per player known to MLB's service: mlbam, name, name_first, name_last, name_use,
    birth_date, bats, throws, pos (the file's PRIMARY position: a whole-career label, the one
    documented exception "a not-yet-debuted player's position").

    Read from three places holding the same kind of record, first found wins: the
    everybody-at-once files (people_bulk/), the one-player files (people/<id>_person.json)
    and the person inside each draft pick. Only PERSON_FIELDS are read; the later facts in
    PERSON_FORBIDDEN never enter the table."""
    paths = _need(_person_paths(), "MLB person records are")

    def build():
        rows = []
        for p in paths:
            j = _json(p)
            if "people" in j:
                rows.extend(_person_row(x) for x in j["people"])
            else:
                for rnd in j["drafts"]["rounds"]:
                    rows.extend(_person_row(k["person"]) for k in rnd["picks"] if k.get("person", {}).get("id"))
        out = pd.DataFrame(rows, columns=_PERSON_COLS)
        out = out[out.mlbam.notna() & (out.mlbam > 0)].drop_duplicates("mlbam", keep="first")
        out["mlbam"] = out.mlbam.astype(int)
        out["birth_date"] = pd.to_datetime(out.birth_date, errors="coerce")
        return out.sort_values("mlbam").reset_index(drop=True)

    return _cached("persons", paths, build)


_HS = re.compile(r"\bHS\b|\bH\.S\.|high school|\bhigh\b|\bprep\b|\bacademy\b|\bschool\b|\bsecondary\b|\bcollegiate inst", re.I)
_NOT_HS = re.compile(r"naval academy|military academy|air force|coast guard|merchant marine|school of|law school", re.I)
_JC = re.compile(r"\bCC\b|\bJC\b|\bJ\.C\.|junior college|community college|\bjuco\b", re.I)


def _class_kind(school_class) -> str | None:
    """School kind from the file's own schoolClass code, where a pick has one (4% of picks)."""
    if not isinstance(school_class, str) or not school_class.strip():
        return None
    c = school_class.upper().strip()
    if c.startswith("HS"):
        return "high school"
    if c.startswith("J"):           # J1 J2 J3, JC J1 ...; a four-year junior is "JR" or "4YR JR"
        return "four-year college" if c == "JR" else "junior college"
    if c == "NS":
        return "unknown"
    return "four-year college"      # FR SO SR 5S, 4YR ..


def _name_kind(school: str) -> str:
    """School kind from the school's name alone."""
    s = school.strip() if isinstance(school, str) else ""
    if not s or s.lower() in ("no school", "none", "unknown"):
        return "unknown"
    if _JC.search(s):
        return "junior college"
    if _HS.search(s) and not _NOT_HS.search(s):
        return "high school"
    return "four-year college"


SCHOOL_AGE_HS, SCHOOL_AGE_JC = 18.9, 20.4
"""A school whose name says nothing ("T.C. Roberson", "Central Arizona College") would be taken
for a four-year college. When the pick's age at the draft is known it decides instead: under
18.9 a high school, under 20.4 a junior college (a four-year college player is not eligible
that young). Checked in the report on the picks whose kind the list states."""


def school_kind(school: str, age=None, marked_jc=frozenset()) -> tuple:
    """(kind, source) for a pick whose list entry states no school class: the school's name,
    whether the same name is marked a junior college on another pick, and the pick's age at
    the draft (see SCHOOL_AGE_HS)."""
    kind, source = _name_kind(school), "name"
    if school in marked_jc and kind != "junior college":
        kind, source = "junior college", "marked elsewhere"
    if kind == "four-year college" and age is not None and not pd.isna(age):
        if age < SCHOOL_AGE_HS:
            return "high school", "age"
        if age < SCHOOL_AGE_JC:
            return "junior college", "age"
    return kind, source


@functools.lru_cache(maxsize=None)
def draft_picks() -> pd.DataFrame:
    """One row per pick in MLB's draft lists, 1965-2020. The lists hold the regular June phase
    only (every pick carries the same phase code); the January drafts and the secondary
    phases held up to 1986 are not in them.

    Columns: year, phase, round (the list's label: "1", "C-A", ...), round_num (a number for
    sorting: supplemental rounds sit half a round after the round they follow), pick (overall),
    mlbam, name, nname (normalised), school, age (at the draft, on 15 June; NaN when no birth
    date is on file), school_kind, kind_source ("class" when the list itself gives the school
    class, which it does for 4% of picks; otherwise see school_kind()), team_mlbam and team (the
    drafting club: MLB id and the Retrosheet code it had that year).

    There is no separate "position at the draft" in the lists: the position on a pick is the
    player's primary position, the same whole-career label as persons().pos."""
    paths = _need(sorted((fp.MLBAM / "draft").glob("*.json")), "The draft lists are")

    def build():
        rows = []
        for p in paths:
            j = _json(p)
            year = int(j["drafts"]["draftYear"])
            for rnd in j["drafts"]["rounds"]:
                for k in rnd["picks"]:
                    per = k.get("person") or {}
                    if not per.get("id"):
                        continue                      # ten picks in the lists carry no player at all
                    sch = k.get("school") or {}
                    rows.append((year, (k.get("draftType") or {}).get("code"), str(k.get("pickRound")),
                                 k.get("pickNumber"), int(per["id"]), per.get("fullName") or "",
                                 sch.get("name") or "", sch.get("schoolClass") or "", (k.get("team") or {}).get("id"),
                                 per.get("birthDate")))
        d = pd.DataFrame(rows, columns=["year", "phase", "round", "pick", "mlbam", "name", "school", "school_class",
                                        "team_mlbam", "birth"])
        d = d.sort_values(["year", "pick"]).reset_index(drop=True)
        num = pd.to_numeric(d["round"], errors="coerce")
        d["round_num"] = num.groupby(d.year).ffill().fillna(1.0) + np.where(num.isna(), 0.5, 0.0)
        d["nname"] = d.name.map(norm_name)
        r = register().dropna(subset=["mlbam", "birth_year", "birth_month", "birth_day"]).drop_duplicates("mlbam")
        born = pd.to_datetime(dict(year=r.birth_year, month=r.birth_month, day=r.birth_day), errors="coerce")
        born.index = r.mlbam.astype(int)
        birth = d.mlbam.map(born).fillna(pd.to_datetime(d.birth, errors="coerce"))     # the register first
        day = pd.to_datetime(dict(year=d.year, month=DRAFT_KNOWN_FROM[0], day=DRAFT_KNOWN_FROM[1]))
        d["age"] = ((day - birth).dt.days / 365.25).round(1)
        by_class = d.school_class.map(_class_kind)
        marked_jc = frozenset(set(d.school[by_class == "junior college"]) - {""})
        other = [school_kind(sch, age, marked_jc) for sch, age in zip(d.school, d.age)]
        d["school_kind"] = [c if isinstance(c, str) else o[0] for c, o in zip(by_class, other)]
        d["kind_source"] = ["class" if isinstance(c, str) else o[1] for c, o in zip(by_class, other)]
        d["class_kind"] = by_class                    # what the list itself states, where it does (for checking)
        d["team"] = [org_code(t, y) for t, y in zip(d.team_mlbam, d.year)]
        return d.drop(columns=["school_class", "birth"])

    return _cached("draft_picks", paths + _lahman_paths() + _team_paths() + sorted(fp.CHADWICK.glob("people-*.csv")),
                   build)


def _lahman_paths() -> list:
    return [sources.RAW / "lahman" / "Teams.csv"]


def _team_paths() -> list:
    return sorted((fp.MLBAM / "teams").glob("*.json"))


def _level(sport, league) -> int:
    """Our level code from the source's level code and league id."""
    if league == LEAGUE_MEXICAN:
        return MEXICAN
    if league in LEAGUES_FOREIGN:
        return FOREIGN_ROOKIE
    if sport == fp.ROOKIE_ADVANCED:
        return ROOKIE
    return int(sport)


@functools.lru_cache(maxsize=None)
def _club_rows() -> pd.DataFrame:
    paths = _need(_team_paths(), "The minor-league club lists are")

    def build():
        rows = []
        for p in paths:
            for t in _json(p).get("teams", []):
                lg = (t.get("league") or {})
                rows.append((int(t["season"]), int(t["id"]), t.get("name") or "", int(t["sport"]["id"]), lg.get("id"),
                             lg.get("name") or "", t.get("parentOrgId"), t.get("parentOrgName") or ""))
        d = pd.DataFrame(rows, columns=["season", "club", "name", "sport", "league", "league_name", "parent",
                                        "parent_name"])
        return d.drop_duplicates(["season", "club"]).reset_index(drop=True)

    return _cached("clubs", paths, build)


@functools.lru_cache(maxsize=None)
def _franchises() -> dict:
    """MLB organisation id -> Lahman franchise id, worked out from the data: the club lists name
    each parent as it was called that season, and Lahman's Teams table has the same names."""
    c = _club_rows()
    c = c[c.parent.notna() & (c.parent != NO_ORG)][["season", "parent", "parent_name"]].drop_duplicates()
    t = sources.teams()
    m = c.merge(t[["year", "name", "franch"]], left_on=["season", "parent_name"], right_on=["year", "name"])
    out = {}
    for parent, grp in m.groupby("parent"):
        names = set(grp.franch)
        if len(names) != 1:
            raise RuntimeError(f"MLB organisation {parent} matches several franchises: {sorted(names)}")
        out[int(parent)] = names.pop()
    return out


@functools.lru_cache(maxsize=None)
def _franchise_codes() -> dict:
    """Lahman franchise id -> [(year, Retrosheet club code)] in year order."""
    t = sources.teams().sort_values("year")
    out: dict = {}
    for fr, yr, code in zip(t.franch, t.year, t.team):
        out.setdefault(fr, []).append((int(yr), code))
    return out


def org_code(org, season: int):
    """The Retrosheet code an MLB organisation had in a season (the nearest season it existed
    in, for an expansion club's affiliates of the years before its first game)."""
    if org is None or pd.isna(org):
        return None
    fr = _franchises().get(int(org))
    if fr is None:
        return None
    years = _franchise_codes()[fr]
    return min(years, key=lambda yc: (abs(yc[0] - season), yc[0]))[1]


@functools.lru_cache(maxsize=None)
def _code_orgs() -> dict:
    """Retrosheet club code -> MLB organisation id (a code belongs to one franchise for good)."""
    inv = {fr: org for org, fr in _franchises().items()}
    t = sources.teams()
    return {code: inv[fr] for code, fr in zip(t.team, t.franch) if fr in inv}


def org_id(team: str):
    """MLB organisation id for a Retrosheet club code ("MON" and "WAS" are the same organisation)."""
    return _code_orgs().get(team)


@functools.lru_cache(maxsize=None)
def affiliates() -> pd.DataFrame:
    """One row per minor-league club and season, 1969-2021: season, club (id), name, level,
    league, league_name, org (the parent MLB organisation's id; NaN when the list gives none
    or names the Commissioner's office: independent and co-op clubs) and org_code (the
    parent's Retrosheet code that season).

    Nine rows give a parent id but no parent name (one Pioneer League club in 1988-95 filed
    under a major-league club that did not exist yet, and one 1991 Dominican club): the club's
    later parent written back over earlier seasons. They are treated as having no known parent."""
    c = _club_rows()
    org = c.parent.where((c.parent != NO_ORG) & (c.parent_name != ""))
    out = pd.DataFrame({
        "season": c.season, "club": c.club, "name": c["name"],
        "level": [_level(s, l) for s, l in zip(c.sport, c.league)],
        "league": c.league, "league_name": c.league_name, "org": org,
        "org_code": [org_code(o, s) for o, s in zip(org, c.season)],
    })
    return out


@functools.lru_cache(maxsize=None)
def _club_org() -> dict:
    """(season, club id) -> MLB organisation id, or None when the club has no known parent.
    A club missing from that season's list is simply absent from the dict."""
    a = affiliates()
    return {(int(s), int(c)): (None if pd.isna(o) else int(o)) for s, c, o in zip(a.season, a.club, a.org)}


def _stat_row(stat: dict, group: str) -> list:
    src = _HIT_SRC if group == "hitting" else _PIT_SRC
    got = {k: (stat.get(v) or 0) for k, v in src.items()}
    return [got.get(c, 0) for c in STAT_COLS]


def _season_int(label) -> int:
    """"2018" -> 2018; the Mexican League's two 2018 half-seasons, "2018.1" and "2018.2" -> 2018."""
    return int(str(label).split(".")[0])


@functools.lru_cache(maxsize=None)
def player_lines() -> pd.DataFrame:
    """Season lines BY CLUB for the players the game can ask about, from the one-player files.

    One row per (mlbam, season, club, group); group is "hitting" or "pitching". Columns:
    mlbam, season, club, level, league, group, age (the source's season age), then the
    counting stats g gs pa ab h d2 d3 hr bb so hbp sf sb outs r er bf (for a pitching row h,
    hr, bb, so are what he allowed; columns that do not apply are 0).
    The source's own multi-club totals (rows without a club) are dropped: totals are added up
    here."""
    base = fp.MLBAM / "people"
    paths = _need(sorted(base.glob("*_hitting.json")) + sorted(base.glob("*_pitching.json")),
                  "The one-player season files are")

    def build():
        rows = []
        for p in paths:
            pid, group = p.stem.split("_")
            for block in _json(p).get("stats", []):
                for s in block.get("splits", []):
                    team, lg = s.get("team") or {}, s.get("league") or {}
                    if not team.get("id") or not lg.get("id"):
                        continue
                    rows.append([int(pid), _season_int(s["season"]), int(team["id"]),
                                 _level(s["sport"]["id"], lg["id"]), int(lg["id"]), group, s["stat"].get("age")]
                                + _stat_row(s["stat"], group))
        d = pd.DataFrame(rows, columns=["mlbam", "season", "club", "level", "league", "group", "age"] + STAT_COLS)
        key = ["mlbam", "season", "club", "level", "league", "group"]
        d = d.groupby(key, as_index=False).agg({"age": "first", **{c: "sum" for c in STAT_COLS}})
        return d.sort_values(["mlbam", "season", "group", "club"]).reset_index(drop=True)

    return _cached("player_lines", paths, build)


@functools.lru_cache(maxsize=None)
def player_fielding() -> pd.DataFrame:
    """Games by position and club for the players the game can ask about (the source has these
    from 2005 only): mlbam, season, club, level, league, pos, g."""
    paths = _need(sorted((fp.MLBAM / "people").glob("*_fielding.json")), "The one-player fielding files are")

    def build():
        rows = []
        for p in paths:
            pid = int(p.stem.split("_")[0])
            for block in _json(p).get("stats", []):
                for s in block.get("splits", []):
                    team, lg = s.get("team") or {}, s.get("league") or {}
                    pos = (s.get("position") or s["stat"].get("position") or {}).get("abbreviation")
                    if not team.get("id") or not lg.get("id") or not pos:
                        continue
                    rows.append((pid, _season_int(s["season"]), int(team["id"]), _level(s["sport"]["id"], lg["id"]),
                                 int(lg["id"]), pos, s["stat"].get("games") or s["stat"].get("gamesPlayed") or 0))
        d = pd.DataFrame(rows, columns=["mlbam", "season", "club", "level", "league", "pos", "g"])
        d = d.groupby(["mlbam", "season", "club", "level", "league", "pos"], as_index=False).g.sum()
        return d.sort_values(["mlbam", "season", "club"]).reset_index(drop=True)

    return _cached("player_fielding", paths, build)


_GAME_KEY = ["mlbam", "season", "date", "club", "level", "league", "group", "game_type"]


def _gamelog_paths() -> list:
    return sorted((fp.MLBAM / "gamelogs").glob("*.json"))


def _gamelog_tables(paths: list) -> dict:
    """Parse game-by-game files: {"files": one row per file, "lines": hitting and pitching
    games, "fielding": games by position}."""
    files, lines, field = [], [], []
    for p in paths:
        pid, season, group = p.stem.split("_")
        pid, season = int(pid), int(season)
        splits = [s for block in _json(p).get("stats", []) for s in block.get("splits", [])]
        files.append((pid, season, group, len(splits)))
        for s in splits:
            team, lg, day = s.get("team") or {}, s.get("league") or {}, s.get("date")
            if not team.get("id") or not lg.get("id") or not day:
                continue
            head = [pid, _season_int(s["season"]), day, int(team["id"]), _level(s["sport"]["id"], lg["id"]),
                    int(lg["id"])]
            if group == "fielding":
                pos = (s.get("position") or s["stat"].get("position") or {}).get("abbreviation")
                if pos:
                    field.append(head + [s.get("gameType") or "", pos, s["stat"].get("games") or 1])
            else:
                lines.append(head + [group, s.get("gameType") or ""] + _stat_row(s["stat"], group))
    f = pd.DataFrame(files, columns=["mlbam", "season", "group", "games"])
    d = pd.DataFrame(lines, columns=_GAME_KEY + STAT_COLS)
    d["date"] = pd.to_datetime(d.date)
    d = d.groupby(_GAME_KEY, as_index=False)[STAT_COLS].sum()          # a doubleheader is one row of two games
    g = pd.DataFrame(field, columns=["mlbam", "season", "date", "club", "level", "league", "game_type", "pos", "g"])
    g["date"] = pd.to_datetime(g.date)
    g = g.groupby(["mlbam", "season", "date", "club", "level", "league", "game_type", "pos"], as_index=False).g.sum()
    return {"files": f.sort_values(["mlbam", "season", "group"]).reset_index(drop=True),
            "lines": d.sort_values(["mlbam", "season", "date", "group", "club"]).reset_index(drop=True),
            "fielding": g.sort_values(["mlbam", "season", "date", "club"]).reset_index(drop=True)}


@functools.lru_cache(maxsize=None)
def _gamelogs() -> dict:
    paths = _need(_gamelog_paths(), "The game-by-game files are")
    return _cached("gamelogs", paths, lambda: _gamelog_tables(paths))


@functools.lru_cache(maxsize=None)
def game_files() -> pd.DataFrame:
    """One row per game-by-game file on disk: mlbam, season, group ("hitting" | "pitching" |
    "fielding"), games (rows in the file; 0 for every season before FIRST_GAMELOG). A file
    exists for each identified minor leaguer moved during a season of the stats era, for that
    season: that it exists says only that he was moved that season."""
    return _gamelogs()["files"]


@functools.lru_cache(maxsize=None)
def game_lines() -> pd.DataFrame:
    """Hitting and pitching lines GAME BY GAME, each with its date, for the season in which a
    minor leaguer was moved (FIRST_GAMELOG on; the source has none earlier).

    One row per (mlbam, season, date, club, level, league, group, game_type); the two games of
    a doubleheader are one row. game_type is the source's code ("R" = regular season; the rest
    are play-offs and all-star games, which season totals leave out and so does a record).
    Then the same counting stats as player_lines(). The table holds the whole season, games
    after the move included: _GameRows.before() is the only reader, and it takes a date."""
    return _gamelogs()["lines"]


@functools.lru_cache(maxsize=None)
def game_fielding() -> pd.DataFrame:
    """Games by position, game by game: mlbam, season, date, club, level, league, game_type,
    pos, g (same players and seasons as game_lines())."""
    return _gamelogs()["fielding"]


def _season_paths(groups: tuple) -> list:
    return [p for p in sorted((fp.MLBAM / "seasons").glob("*.json.gz")) if p.name.split("_")[0] in groups]


def _league_season_paths() -> list:
    """The one-league-at-a-time season files, all of them or an error saying what to run."""
    fix = "run python -m pipeline.fetch_prospects --only seasons"
    if not fp.LEAGUE_INDEX.exists():
        raise SystemExit(f"The league-by-league season files are missing or incomplete under data/raw: {fix}")
    paths = [fp.league_season_file(*key) for key in json.loads(fp.LEAGUE_INDEX.read_text(encoding="utf-8"))]
    gone = [p for p in paths if not p.exists()]
    if gone:
        raise SystemExit(f"{len(gone)} league-by-league season files are missing (the first: {gone[0].name}): {fix}")
    return sorted(paths)


_SEASON_COLS = ["mlbam", "name", "season", "sport", "level", "league", "group", "club", "n_clubs", "age"]


def _season_rows(paths: list) -> pd.DataFrame:
    """Parse season-totals files (whole-level or one-league): one row per split."""
    rows = []
    for p in paths:
        group = p.name.split("_")[0]
        for block in _json(p).get("stats", []):
            for s in block.get("splits", []):
                lg = s["league"]["id"]
                rows.append([int(s["player"]["id"]), s["player"].get("fullName") or "", _season_int(s["season"]),
                             int(s["sport"]["id"]), _level(s["sport"]["id"], lg), int(lg), group,
                             (s.get("team") or {}).get("id"), s.get("numTeams") or 1, s["stat"].get("age")]
                            + _stat_row(s["stat"], group))
    d = pd.DataFrame(rows, columns=_SEASON_COLS + STAT_COLS)
    d = d[d.mlbam > 0]
    return d.sort_values(["mlbam", "season", "group", "level", "league"]).reset_index(drop=True)


@functools.lru_cache(maxsize=None)
def league_lines() -> pd.DataFrame:
    """Season totals for EVERY minor leaguer, 1988-2019: one row per (mlbam, season, level,
    league, group), from the season files asked for one league at a time.

    Columns: mlbam, name, season, sport (the service's own level code), level (ours: see
    LEVEL_NAME), league, group ("hitting" | "pitching"), club (ONE of his clubs in that league:
    the service names one), n_clubs (how many he played for in that league), age (the
    service's season age), then the same counting stats as player_lines().

    A player's clubs in the SAME league are added together by the service; his clubs in
    different leagues are separate rows, so every row belongs wholly to the league it names
    (which is what league_baselines() needs)."""
    paths = _need(_league_season_paths(), "The league-by-league season files are")
    return _cached("league_lines", paths, lambda: _season_rows(paths))


@functools.lru_cache(maxsize=None)
def level_lines() -> pd.DataFrame:
    """The same totals as the service gives them when asked for a whole LEVEL at once: one row
    per (mlbam, season, sport, group), with a player's clubs at that level added together even
    when they were in different leagues, and filed under one of those leagues.

    Same columns as league_lines(). NOT used to build any record: kept only so that
    league_lines() can be checked against it (the report does) and because it is the list
    the league-by-league files were asked from."""
    paths = _need(_season_paths(("hitting", "pitching")), "The whole-season files are")
    return _cached("level_lines", paths, lambda: _season_rows(paths))


@functools.lru_cache(maxsize=None)
def season_row_positions() -> pd.DataFrame:
    """The position the service prints on each hitting SEASON ROW (whole-level files): mlbam,
    season, sport, pos, pa. NOT used to build any record. It is here so the report can show
    what that field is: from 2005 it follows the games a man played that season (the same
    games by position a record already uses); before 2005, when the source has no games by
    position, it is a placeholder for most rows and so cannot serve as a dated source."""
    paths = _need(_season_paths(("hitting",)), "The whole-season files are")

    def build():
        rows = []
        for p in paths:
            for block in _json(p).get("stats", []):
                for s in block.get("splits", []):
                    rows.append((int(s["player"]["id"]), _season_int(s["season"]), int(s["sport"]["id"]),
                                 (s.get("position") or {}).get("abbreviation") or "",
                                 s["stat"].get("plateAppearances") or 0))
        d = pd.DataFrame(rows, columns=["mlbam", "season", "sport", "pos", "pa"])
        return d[d.mlbam > 0].sort_values(["mlbam", "season", "sport"]).reset_index(drop=True)

    return _cached("season_positions", paths, build)


@functools.lru_cache(maxsize=None)
def league_fielding() -> pd.DataFrame:
    """Games by position and level for every minor leaguer, 2005-2019: mlbam, season, level,
    league, pos, g."""
    paths = _need(_season_paths(("fielding",)), "The whole-season fielding files are")

    def build():
        rows = []
        for p in paths:
            for block in _json(p).get("stats", []):
                for s in block.get("splits", []):
                    pos = (s.get("position") or {}).get("abbreviation")
                    if not pos:
                        continue
                    lg = s["league"]["id"]
                    rows.append((int(s["player"]["id"]), _season_int(s["season"]), _level(s["sport"]["id"], lg),
                                 int(lg), pos, s["stat"].get("games") or s["stat"].get("gamesPlayed") or 0))
        d = pd.DataFrame(rows, columns=["mlbam", "season", "level", "league", "pos", "g"])
        d = d[d.mlbam > 0].groupby(["mlbam", "season", "level", "league", "pos"], as_index=False).g.sum()
        return d.sort_values(["mlbam", "season", "level"]).reset_index(drop=True)

    return _cached("league_fielding", paths, build)


@functools.lru_cache(maxsize=None)
def league_baselines() -> pd.DataFrame:
    """What an average player did in each league each season. Computed from league_lines().

    One row per (season, league, level). For NON-PITCHERS (a hitting line counts unless the same
    man recorded more than 0.75 outs on the mound per plate appearance at that level that
    season): pa, obp, slg, k (strikeouts per plate appearance), bb (walks per PA). For
    pitchers: outs, ra9 (runs per nine innings), era (earned runs per nine), pk and pbb
    (strikeouts and walks per batter faced). Not park-adjusted."""
    d = league_lines()
    key = ["mlbam", "season", "level"]
    hit = d[d.group == "hitting"]
    pit = d[d.group == "pitching"]
    outs = pit.groupby(key).outs.sum().rename("mound_outs").reset_index()
    hit = hit.merge(outs, on=key, how="left")
    hit = hit[~(hit.mound_outs.fillna(0) > PITCHER_SHARE * hit.pa)]
    grp = ["season", "league", "level"]
    h = hit.groupby(grp)[["pa", "ab", "h", "d2", "d3", "hr", "bb", "so", "hbp", "sf"]].sum()
    h["n_hitters"] = hit.groupby(grp).size()
    p = pit.groupby(grp)[["outs", "r", "er", "bb", "so", "bf"]].sum()
    p["n_pitchers"] = pit.groupby(grp).size()
    out = pd.DataFrame({
        "n_hitters": h.n_hitters, "pa": h.pa,
        "obp": (h.h + h.bb + h.hbp) / (h.ab + h.bb + h.hbp + h.sf),
        "slg": (h.h + h.d2 + 2 * h.d3 + 3 * h.hr) / h.ab,
        "k": h.so / h.pa, "bb": h.bb / h.pa,
    }).join(pd.DataFrame({
        "n_pitchers": p.n_pitchers, "outs": p.outs,
        "ra9": 27 * p.r / p.outs, "era": 27 * p.er / p.outs,
        "pk": p.so / p.bf, "pbb": p.bb / p.bf,
    }), how="outer")
    return out.reset_index()


@functools.lru_cache(maxsize=None)
def _baseline_index() -> dict:
    b = league_baselines()
    return {(int(s), int(lg), int(lv)): (obp, slg, k, bb, ra9, era, pk, pbb)
            for s, lg, lv, obp, slg, k, bb, ra9, era, pk, pbb
            in zip(b.season, b.league, b.level, b.obp, b.slg, b.k, b.bb, b.ra9, b.era, b.pk, b.pbb)}


def roster_ids() -> list:
    """MLB ids of everyone a record may be asked for: every minor leaguer in the whole-season
    files, every draft pick, and the players the one-player files were fetched for.
    (pipeline/fetch_prospects.py fetches a person record for each.)"""
    ids = set(league_lines().mlbam) | set(league_fielding().mlbam) | set(draft_picks().mlbam)
    ids |= {int(p.name.split("_")[0]) for p in (fp.MLBAM / "people").glob("*_person.json")}
    return sorted(int(i) for i in ids if i and i > 0)


# ================================================================== identity
NAME_ONLY_HORIZON = 2021
"""The transaction file normally gives a bare name only for a man who had not played in the
majors when the file was compiled (it runs to February 2022). So a register row whose first
big-league season is this year or earlier is accepted for a bare name only when organisation
evidence ties him to the move. Identity work only."""
CHAIN_DAYS = 400             # how far the transaction file is searched for the move before / after this one


@dataclass(frozen=True)
class Identity:
    """Who a name in the transaction file was. `how` is the kind of evidence:

      pid                  the file gave his id: Lahman id -> Baseball-Reference id -> register -> MLB id (exact)
      register+affiliate   a man of that name in the register, and he played for an affiliate of the club
                           he left or of the club he joined in the seasons around the move
      register+draft       a man of that name in the register, drafted by the club he left in the last eight drafts
      affiliate            the register could not settle it; one man of that name played for those affiliates
      draft                the register could not settle it; one man of that name was drafted by the club he left
      register             exactly one professional of that name that year, and nothing on record to check him
                           against (confirmed = False)
      unresolved           none of the above; `note` says why. He stays unknown: never guessed.

    direction_suspect is True when his playing record says the transaction file has this move
    the WRONG WAY ROUND: he played for the club he is said to leave only in the season after the
    move (see direction_suspect()). It is for the question pool, which should drop such a move:
    the record would describe the right man on the wrong side of the trade. It looks at a later
    season, like the rest of identity work, and nothing in a record depends on it."""
    name: str
    mlbam: int | None
    how: str
    confirmed: bool
    register_key: str | None
    note: str
    n_candidates: int
    direction_suspect: bool = False

    @property
    def resolved(self) -> bool:
        return self.how != "unresolved"


def _pid(pid):
    """A Lahman id, or None (a table cell holding no id may arrive as NaN)."""
    return pid if isinstance(pid, str) and pid else None


def clean_name(name: str) -> str:
    """Undo the one encoding fault found in the transaction file: a few recent names are UTF-8
    read as Latin-1 ("RodrÃ­guez" for "Rodríguez")."""
    try:
        fixed = name.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name
    return fixed


def name_key(name: str) -> str:
    """A name for matching: no accents, case, punctuation, Jr./III or spaces, so that
    "B.J. LaMura" = "B. J. Lamura" and "Chih Hsien Chiang" = "Chih-Hsien Chiang"."""
    return norm_name(clean_name(name or "")).replace(" ", "")


@functools.lru_cache(maxsize=None)
def _register_ids() -> tuple:
    """(by Baseball-Reference id, by MLB id) -> row numbers of register(). Cheap: this is all
    that building a record needs from the register's index."""
    r = register()
    by_bbref = {bb: i for i, bb in zip(r.index, r.bbref) if isinstance(bb, str) and bb}
    by_mlbam = {int(m): i for i, m in zip(r.index, r.mlbam) if not pd.isna(m)}
    return by_bbref, by_mlbam


@functools.lru_cache(maxsize=None)
def _register_names() -> dict:
    """name key -> row numbers of register(), professionals only. A man is listed under his
    first name, his nickname and the first of his given names. Identity work only."""
    r = register()
    by_name: dict = {}
    cols = zip(r.index, r.name_first, r.name_last, r.name_given, r.name_nick, r.pro_first)
    for i, first, last, given, nick, pro in cols:
        if pd.isna(pro):
            continue
        firsts = {first, nick, (given.split(" ")[0] if isinstance(given, str) and given else "")}
        for key in {name_key(f"{f} {last}") for f in firsts if isinstance(f, str) and f}:
            by_name.setdefault(key, []).append(i)
    return by_name


def register_candidates(name: str, year: int, later_big_leaguers: bool = False) -> list:
    """Row numbers of register() that could be a name-only minor leaguer in `year`: that name, a
    professional around that year (first season no later than the next, last season no earlier
    than the one before) and no big-league season before that year. Unless
    `later_big_leaguers`, men who reached the majors by NAME_ONLY_HORIZON are left out too."""
    r = register()
    out = []
    for i in _register_names().get(name_key(name), []):
        first, last, mlb = r.pro_first.iat[i], r.pro_last.iat[i], r.mlb_first.iat[i]
        if not (first - 1 <= year <= last + 1) or mlb < year:
            continue
        if mlb <= NAME_ONLY_HORIZON and not later_big_leaguers:
            continue
        out.append(i)
    return out


def _veterans(name: str, year: int) -> list:
    """Row numbers of register(): men of that name, professionals around that year, who had
    ALREADY played in the majors before it (so a bare name may be one of them)."""
    r = register()
    return [i for i in _register_names().get(name_key(name), [])
            if r.pro_first.iat[i] - 1 <= year <= r.pro_last.iat[i] + 1 and r.mlb_first.iat[i] < year]


@functools.lru_cache(maxsize=None)
def _played_index() -> dict:
    """mlbam -> {(season, organisation id or None)}: every season he has a line, and for whom.
    From the whole-season files (one club named per level) and the one-player files (every club)."""
    club_org = _club_org()
    out: dict = {}
    for d in (league_lines(), player_lines()):
        d = d[["mlbam", "season", "club"]].drop_duplicates()
        for m, s, c in zip(d.mlbam, d.season, d.club):
            org = None if pd.isna(c) else club_org.get((int(s), int(c)))
            out.setdefault(int(m), set()).add((int(s), org))
    return out


@functools.lru_cache(maxsize=None)
def _roster_names() -> dict:
    """name key -> {mlbam} for everyone with a minor-league line, under each spelling the
    service has for him (full name; first + last; the name he goes by + last)."""
    out: dict = {}
    d = league_lines()[["mlbam", "name"]].drop_duplicates()
    for m, n in zip(d.mlbam, d.name):
        out.setdefault(name_key(n), set()).add(int(m))
    have = set(d.mlbam)
    p = persons()
    p = p[p.mlbam.isin(have)]
    for m, first, last, use in zip(p.mlbam, p.name_first, p.name_last, p.name_use):
        for f in {first, use}:
            if f and last:
                out.setdefault(name_key(f"{f} {last}"), set()).add(int(m))
    return out


DRAFT_AGE = {"high school": (16, 20), "junior college": (17, 23), "four-year college": (18, 24),
             "unknown": (16, 24)}
"""Season age at the draft that a school kind allows, for draft_links() only (the range
holds 99% of the picks whose birth date is known)."""


@functools.lru_cache(maxsize=None)
def draft_links() -> dict:
    """Row number of draft_picks() -> the MLB id of the registered player the pick belongs to,
    for picks that the draft lists file under an id of their own.

    About one pick in a hundred carries an id that nothing else knows (not in the register, no
    birth date, no playing record) although the man has a normal record under another id; found
    by checking draft findings against the transaction file. Such a pick is given to a
    registered player only when ALL of this holds: the same name; his first professional season
    is the draft year or the next; he has no pick of his own that year; his age fits the school
    kind; and he is the only such man for the pick and it the only such pick for him.
    Identity work (it may look at anything); applied the same way to every player."""
    d, r = draft_picks(), register()
    known = set(r.mlbam.dropna().astype(int))
    own: dict = {}
    for m, y in zip(d.mlbam, d.year):
        own.setdefault(int(m), set()).add(int(y))
    by_name = _register_names()
    found = {}
    for k, m, name, year, kind in zip(d.index, d.mlbam, d.name, d.year, d.school_kind):
        if int(m) in known:
            continue
        lo, hi = DRAFT_AGE.get(kind, DRAFT_AGE["unknown"])
        ok = []
        for i in by_name.get(name_key(name), []):
            mid = r.mlbam.iat[i]
            if pd.isna(mid) or r.pro_first.iat[i] not in (year, year + 1) or year in own.get(int(mid), ()):
                continue
            born = r.birth_year.iat[i]
            if not pd.isna(born) and not lo <= year - born - (1 if r.birth_month.iat[i] > 6 else 0) <= hi:
                continue
            ok.append(int(mid))
        if len(ok) == 1:
            found[int(k)] = ok[0]
    seen: dict = {}
    for k, m in found.items():
        seen.setdefault((m, int(d.year.iat[k])), []).append(k)
    return {ks[0]: m for (m, _), ks in seen.items() if len(ks) == 1}


@functools.lru_cache(maxsize=None)
def _draft_index() -> tuple:
    """(mlbam -> row numbers of draft_picks(), name key -> row numbers). A pick filed under an
    id of its own is also listed under the player draft_links() gives it to."""
    d = draft_picks()
    by_id, by_name = {}, {}
    for i, m, n in zip(d.index, d.mlbam, d.name):
        by_id.setdefault(int(m), []).append(i)
        by_name.setdefault(name_key(n), []).append(i)
    for i, m in draft_links().items():
        by_id.setdefault(m, []).append(i)
    return by_id, by_name


def _draft_on_record(year: int, date: pd.Timestamp) -> bool:
    """Was the June draft of `year` already held and known on `date`?"""
    return pd.Timestamp(year, *DRAFT_KNOWN_FROM) <= date


def _windows(date: pd.Timestamp) -> tuple:
    """Seasons around a move: (with the club he left, with the club he joined, the season in
    which he was certainly with one of the two, the same for the other side or None).

    In season Y: he was with the club he left in Y or Y-1 and with the new one in Y or Y+1.
    Between seasons L and L+1: with the old club in L or L-1, with the new one in L+1."""
    at = calendar.locate(date)
    if at.in_season:
        return (at.season, at.season - 1), (at.season, at.season + 1), at.season, None
    return (at.last_season, at.last_season - 1), (at.last_season + 1,), at.last_season, at.last_season + 1


@functools.lru_cache(maxsize=None)
def _moves_by_name() -> dict:
    """player field of the transaction file -> [(yyyymmdd, from club, to club)] for bare names."""
    t = sources.transactions()
    t = t[t.name_only & (t.from_team != "") & (t.to_team != "")]
    out: dict = {}
    for name, date, a, b in zip(t.player, t.date, t.from_team, t.to_team):
        out.setdefault(name, []).append((date, a, b))
    return out


def _chain(name: str, date: pd.Timestamp, from_team: str, to_team) -> tuple:
    """Clubs the transaction file itself links to this move: ({the club he left, plus the club
    it had got him from within CHAIN_DAYS}, {the club he joined, plus the club it passed him
    on to within CHAIN_DAYS}), as organisation ids."""
    day = date.strftime("%Y%m%d")
    lo = (date - pd.Timedelta(days=CHAIN_DAYS)).strftime("%Y%m%d")
    hi = (date + pd.Timedelta(days=CHAIN_DAYS)).strftime("%Y%m%d")
    before, after = {from_team}, ({to_team} if to_team else set())
    for d, a, b in _moves_by_name().get(name, []):
        if (d, a, b) == (day, from_team, to_team):
            continue
        if b == from_team and lo <= d <= day:
            before.add(a)
        if to_team and a == to_team and day <= d <= hi:
            after.add(b)
    return ({org_id(c) for c in before} - {None}), ({org_id(c) for c in after} - {None})


def _drafted_by(mlbam: int, orgs: set, date: pd.Timestamp) -> bool:
    """His most recent draft before the date was by one of `orgs`, within DRAFT_LOOKBACK drafts.
    (A later draft by someone else means he did not sign the first time.)"""
    d = draft_picks()
    rows = [i for i in _draft_index()[0].get(mlbam, []) if _draft_on_record(int(d.year.iat[i]), date)]
    if not rows:
        return False
    last = max(rows, key=lambda i: d.year.iat[i])
    return d.team_mlbam.iat[last] in orgs and d.year.iat[last] >= date.year - DRAFT_LOOKBACK


def _evidence(mlbam, date: pd.Timestamp, from_orgs: set, to_orgs: set) -> tuple:
    """(verdict, strength, what was found) for one man against the clubs of a move.

    verdict "yes": he played for an affiliate of the club he left (strength +1) and/or of the
    club he joined (+1) in the seasons around the move; or, failing both, for the club he left
    in the season after an offseason move (0.5: the right man, though the move did not stick
    or the file has its direction wrong); or he was drafted by the club he left (0.25).
    verdict "no": in the seasons when he must have been with one of the two clubs he has lines,
    and all of them are with other organisations. Otherwise "unknown"."""
    if mlbam is None:
        return "unknown", 0.0, ""
    played = _played_index().get(int(mlbam), set())
    from_seasons, to_seasons, pin_a, pin_b = _windows(date)
    hit_from = any((s, o) in played for s in from_seasons for o in from_orgs)
    hit_to = any((s, o) in played for s in to_seasons for o in to_orgs)
    if hit_from or hit_to:
        what = " and ".join(w for w, ok in (("the club he left", hit_from), ("the club he joined", hit_to)) if ok)
        return "yes", float(hit_from) + float(hit_to), f"played for an affiliate of {what}"
    if pin_b is not None and any((pin_b, o) in played for o in from_orgs):
        return "yes", 0.5, "played for an affiliate of the club he left, but only in the season after the move"
    both = from_orgs | to_orgs

    def elsewhere(season) -> bool:
        orgs = {o for s, o in played if s == season and o is not None}
        return bool(orgs) and not (orgs & both)

    if elsewhere(pin_a) and (pin_b is None or elsewhere(pin_b)):
        return "no", 0.0, "played those seasons for another organisation"
    if _drafted_by(int(mlbam), from_orgs, date):
        return "yes", 0.25, "drafted by the club he left"
    return "unknown", 0.0, ""


def _best(scored: dict):
    """The one key with the highest strength, or None when the top is shared."""
    if not scored:
        return None
    top = max(scored.values())
    best = [k for k, v in scored.items() if v == top]
    return best[0] if len(best) == 1 else None


def _identify(name: str, pid, date: pd.Timestamp, from_team: str, to_team: str | None = None) -> Identity:
    """resolve() without the direction test."""
    date = pd.Timestamp(date)
    pid = _pid(pid)
    r = register()
    by_bbref, by_mlbam = _register_ids()
    if pid:
        people = sources.people()
        bb = dict(zip(people.pid, people.bbref_id)).get(pid)
        i = by_bbref.get(bb) if isinstance(bb, str) else None
        if i is None or pd.isna(r.mlbam.iat[i]):
            return Identity(name, None, "unresolved", False, None if i is None else r.key.iat[i],
                            "the register has no MLB id for this Baseball-Reference id", 0 if i is None else 1)
        return Identity(name, int(r.mlbam.iat[i]), "pid", True, r.key.iat[i], "id given by the transaction file", 1)

    from_orgs, to_orgs = _chain(name, date, from_team, to_team)
    mid = lambda i: None if pd.isna(r.mlbam.iat[i]) else int(r.mlbam.iat[i])

    # 1. men of that name in the register, tested against the two clubs
    cands = register_candidates(name, date.year)
    wider = register_candidates(name, date.year, later_big_leaguers=True)
    verdicts = {i: _evidence(mid(i), date, from_orgs, to_orgs) for i in wider}
    yes = {i: verdicts[i][1] for i in wider if verdicts[i][0] == "yes"}
    if yes:
        i = _best(yes)
        if i is None:
            return Identity(name, None, "unresolved", False, None,
                            f"{len(yes)} men of that name are tied to the clubs equally", len(cands))
        how = "register+draft" if verdicts[i][2].startswith("drafted") else "register+affiliate"
        return Identity(name, mid(i), how, True, r.key.iat[i], verdicts[i][2], len(cands))

    # 2. the register cannot settle it: look for the name on the clubs' affiliates
    in_register = {mid(i) for i in wider}
    found = {}
    for m in _roster_names().get(name_key(name), ()):
        i = by_mlbam.get(m)
        if m in in_register or (i is not None and r.mlb_first.iat[i] < date.year):
            continue
        verdict, strength, what = _evidence(m, date, from_orgs, to_orgs)
        if verdict == "yes" and not what.startswith("drafted"):
            found[m] = strength
    if found:
        m = _best(found)
        if m is None:
            return Identity(name, None, "unresolved", False, None,
                            f"{len(found)} men of that name played for the clubs' affiliates", len(cands))
        i = by_mlbam.get(m)
        return Identity(name, m, "affiliate", True, None if i is None else r.key.iat[i],
                        "the one man of that name on the clubs' affiliates", len(cands))

    # 3. ... then in the draft lists of the club he left
    d = draft_picks()
    picks = set()
    for m in {int(d.mlbam.iat[k]) for k in _draft_index()[1].get(name_key(name), [])} - in_register:
        i = by_mlbam.get(m)
        if i is not None and r.mlb_first.iat[i] < date.year:
            continue
        if _evidence(m, date, from_orgs, to_orgs)[0] != "no" and _drafted_by(m, from_orgs, date):
            picks.add(m)
    if len(picks) > 1:
        return Identity(name, None, "unresolved", False, None,
                        f"{len(picks)} men of that name were drafted by the club", len(cands))
    if len(picks) == 1:
        m = picks.pop()
        i = by_mlbam.get(m)
        key = None if i is None else r.key.iat[i]
        if key is None and len(cands) == 1 and mid(cands[0]) is None:
            key = r.key.iat[cands[0]]            # the register's one man of that name, who has no MLB id there
        return Identity(name, m, "draft", True, key, "the one man of that name drafted by the club he left",
                        len(cands))

    # 4. nothing ties anyone to the clubs
    if len(cands) == 1:
        i = cands[0]
        if verdicts[i][0] == "no":
            return Identity(name, None, "unresolved", False, None,
                            "the one man of that name in the register played those seasons for another organisation", 1)
        return Identity(name, mid(i), "register", False, r.key.iat[i],
                        "the only professional of that name that year; nothing on record to check him against", 1)
    if not cands:
        why = "no professional of that name in the register, on the clubs' affiliates or in the club's draft lists"
        if wider:
            why = "the register's only man of that name later reached the majors, and nothing ties him to the clubs"
        elif _veterans(name, date.year):
            why = ("the register's only professional of that name had already played in the majors: the "
                   "transaction file gives him by name instead of by id, so he is probably not a minor leaguer at all")
        return Identity(name, None, "unresolved", False, None, why, 0)
    return Identity(name, None, "unresolved", False, None,
                    f"{len(cands)} men of that name in the register and nothing ties one of them to the clubs",
                    len(cands))


def looks_reversed(mlbam, date: pd.Timestamp, from_team: str, to_team) -> bool:
    """Does his playing record say the transaction file has this move the WRONG WAY ROUND?

    True when, in the last completed season before the move, he has lines with the club he is
    said to JOIN and none with the club he is said to LEAVE, and in the first whole season
    after it the other way round. The same test for every player, whether the file gives his
    id or only his name. It looks at later seasons, so like resolve() it is for building the
    question pool (drop the move, or turn it round), never for a record."""
    if mlbam is None or pd.isna(mlbam) or not isinstance(to_team, str):
        return False
    a, b = org_id(from_team), org_id(to_team)
    if a is None or b is None or a == b:
        return False
    at = calendar.locate(pd.Timestamp(date))
    played = _played_index().get(int(mlbam), set())
    before = {o for y, o in played if y == at.last_season}
    after = {o for y, o in played if y == (at.season + 1 if at.in_season else at.season)}
    return b in before and a not in before and a in after and b not in after


def direction_suspect(mlbam, date: pd.Timestamp, from_team: str, to_team=None) -> bool:
    """Did he play for the club he is said to LEAVE only in the season AFTER the move?

    True when, in the last completed season before the move, he has lines and none of them is
    with the organisation he is said to leave, and in the first whole season after it he has a
    line with that organisation (and, when the club he is said to join is given, none with that
    one). That is what a move the transaction file has the wrong way round looks like (Nate
    Hyatt, 8 January 2015). The same test for every player, whether the file gives his id or
    only his name. Rule 5 picks are not tested (no to_team: a pick sent back looks the same).
    It reads a later season: for building the question pool, never for a record."""
    if mlbam is None or pd.isna(mlbam) or not isinstance(to_team, str):
        return False
    a, b = org_id(from_team), org_id(to_team)
    if a is None or a == b:
        return False
    at = calendar.locate(pd.Timestamp(date))
    played = _played_index().get(int(mlbam), set())
    before = {o for y, o in played if y == at.last_season and o is not None}
    after = {o for y, o in played if y == (at.season + 1 if at.in_season else at.season)}
    return bool(before) and a not in before and a in after and (b is None or b not in after)


def resolve(name: str, pid, date: pd.Timestamp, from_team: str, to_team: str | None = None) -> Identity:
    """Who was this minor leaguer? See Identity for the kinds of evidence. Never guesses: when
    the evidence does not single out one man, the answer is "unresolved" with the reason.
    (`to_team`, when given, adds the club he joined to the organisation test, and lets
    Identity.direction_suspect be set.)"""
    ident = _identify(name, pid, date, from_team, to_team)
    if direction_suspect(ident.mlbam, date, from_team, to_team):
        ident = dataclasses.replace(ident, direction_suspect=True)
    return ident


@functools.lru_cache(maxsize=None)
def universe() -> pd.DataFrame:
    """Every minor leaguer the game can ask about, with who he was: name, pid, date, from_team,
    to_team, why, kind ("trade" | "rule 5"), then the Identity fields (mlbam, how, confirmed,
    register_key, note, n_candidates, direction_suspect) and reversed (looks_reversed(), the
    stricter form of the same test: he was also WITH the club he is said to join before the
    move)."""
    rows = []
    for u in fp.universe():
        ident = resolve(u["name"], u["pid"], u["date"], u["from_team"], u["to_team"])
        rows.append({**u, "kind": "rule 5" if u["why"].startswith("rule 5") else "trade",
                     "mlbam": ident.mlbam, "how": ident.how, "confirmed": ident.confirmed,
                     "register_key": ident.register_key, "note": ident.note, "n_candidates": ident.n_candidates,
                     "direction_suspect": ident.direction_suspect,
                     "reversed": looks_reversed(ident.mlbam, u["date"], u["from_team"], u["to_team"])})
    return pd.DataFrame(rows)


def found_ids() -> list:
    """MLB ids of the universe's identified players (so that pipeline/fetch_prospects.py can
    fetch the one-player files of men found on an affiliate or in a draft list)."""
    u = universe()
    return sorted(int(m) for m in u.mlbam.dropna().unique())


def gamelog_wanted() -> list:
    """[(MLB id, season)] whose game-by-game files pipeline/fetch_prospects.py fetches: every
    identified minor leaguer moved DURING a season of the stats era, for that season."""
    u = universe()
    out = set()
    for m, date in zip(u.mlbam, u.date):
        at = calendar.locate(pd.Timestamp(date))
        if at.in_season and era_of(date) == "stats" and not pd.isna(m):
            out.add((int(m), int(at.season)))
    return sorted(out)


# ================================================================== the record: what a line is
@dataclass(frozen=True)
class Line:
    """One level in one season (or, with level None, a whole season with its levels combined).

    Counting stats: hitting g pa ab h d2 d3 hr bb so hbp sf sb; pitching pg gs outs ph r er pbb
    pso phr bf (p = pitching: hits, walks, strikeouts, homers ALLOWED).

    Indexes compare him with HIS OWN LEAGUE that season (100 = the league's average). NOT
    park-adjusted. THEY DO NOT ALL POINT THE SAME WAY:
      higher is BETTER for the player
        ops_index  = 100 x (OBP / league OBP + SLG / league SLG - 1), league = its non-pitchers
        bb_index   his walks per plate appearance against the league's
        ra_index   = 100 x league runs per nine / his runs per nine     (era_index: earned runs)
        pk_index   a pitcher's strikeouts per batter faced against the league's
      higher is WORSE for the player
        k_index    a hitter's strikeouts per plate appearance against the league's
        pbb_index  a pitcher's walks per batter faced against the league's
    On a combined line each index is the playing-time-weighted mean of its parts (each part
    against its own league). An index is None when he has no playing time of that kind or the
    league has no baseline (`baseline` is False when some of his playing time had none).

    AN INDEX IS ONLY AS GOOD AS THE PLAYING TIME UNDER IT, and nothing here hides a small one:
    one plate appearance gives an ops_index (it can be below 0 or in the hundreds), a pitcher
    who allowed no runs gets ra_index = INDEX_CAP, and a pitcher's few plate appearances give
    him hitting indexes. Never show or use an index without pa (hitting) or outs (pitching)."""
    season: int
    level: int | None
    clubs: int
    leagues: tuple
    g: int
    pa: int
    ab: int
    h: int
    d2: int
    d3: int
    hr: int
    bb: int
    so: int
    hbp: int
    sf: int
    sb: int
    pg: int
    gs: int
    outs: int
    ph: int
    r: int
    er: int
    pbb: int
    pso: int
    phr: int
    bf: int
    obp: float | None
    slg: float | None
    ops_index: float | None
    k_pct: float | None
    bb_pct: float | None
    k_index: float | None
    bb_index: float | None
    ra9: float | None
    era: float | None
    ra_index: float | None
    era_index: float | None
    pk_pct: float | None
    pbb_pct: float | None
    pk_index: float | None
    pbb_index: float | None
    baseline: bool

    @property
    def level_name(self) -> str:
        return "all levels" if self.level is None else LEVEL_NAME.get(self.level, str(self.level))

    @property
    def innings(self) -> float:
        return self.outs / 3.0


# columns of the row tables the builder works on (one row = one club's line, or one league's)
_KEY = ["mlbam", "season", "level", "league", "club"]
_H = ["h_" + c for c in HIT]
_P = ["p_" + c for c in PIT]
_ADJ = ["ob_adj", "obden_b", "tb_adj", "ab_b", "so_adj", "bb_adj", "pa_b",
        "r_adj", "er_adj", "outs_b", "pso_adj", "pbb_adj", "bf_b", "pa_nob", "bf_nob"]
_COLS = ["season", "level", "league", "club", "org", "n_clubs", "age", "base_season"] + _H + _P + _ADJ
_C = {c: i for i, c in enumerate(_COLS)}
_SUM = slice(_C[_H[0]], len(_COLS))                    # everything that is simply added up
_BASE = ["obp", "slg", "k", "bb", "ra9", "era", "pk", "pbb"]


def _prior_baselines() -> pd.DataFrame:
    """For each (season, league, level): the league's averages in its most recent EARLIER
    season, looking back at most BASELINE_LOOKBACK seasons (base_season says which). This is
    what a this-season-to-date line is measured against: this season's own averages were not
    known on the day."""
    b = league_baselines()[["season", "league", "level"] + _BASE]
    b = b[(b.obp > 0) & (b.slg > 0) & (b.ra9 > 0) & (b.era > 0)]
    out = []
    for back in range(1, BASELINE_LOOKBACK + 1):
        x = b.copy()
        x["base_season"] = x.season
        x["season"] = x.season + back
        out.append(x)
    out = pd.concat(out, ignore_index=True).sort_values("base_season", ascending=False)
    return out.drop_duplicates(["season", "league", "level"], keep="first")


def _row_table(lines: pd.DataFrame, by_club: bool, prior: bool = False, dated: bool = False) -> pd.DataFrame:
    """Hitting and pitching rows of a lines table side by side, one row per (player, season,
    level, league[, club][, date]), with the league-adjusted sums that the indexes are built from.

    by_club   the table has one row per club (player_lines()); otherwise one per league
              (league_lines()), and the club column is left empty
    prior     measure every row against its league's last completed season instead of the
              row's own season (for this-season-to-date lines)
    dated     the table has one row per game day (game_lines()); the date column is kept."""
    key = (_KEY if by_club else _KEY[:-1]) + (["date"] if dated else [])
    hit = lines[lines.group == "hitting"]
    pit = lines[lines.group == "pitching"]
    extra = [c for c in ("n_clubs",) if c in lines.columns]
    h = hit[key + ["age"] + extra + HIT].rename(columns={c: "h_" + c for c in HIT})
    p = pit[key + ["age"] + extra + PIT].rename(columns={c: "p_" + c for c in PIT})
    w = h.merge(p, on=key, how="outer", suffixes=("", "_p"))
    w["age"] = w.age.fillna(w.age_p)
    if extra:
        w["n_clubs"] = w[["n_clubs", "n_clubs_p"]].max(axis=1)
    else:
        w["n_clubs"] = 1
    if not by_club:
        w["club"] = np.nan
    w[_H + _P] = w[_H + _P].fillna(0)
    if prior:
        b = _prior_baselines()
    else:
        b = league_baselines()[["season", "league", "level"] + _BASE].assign(base_season=lambda x: x.season)
    b = b.rename(columns={c: "l_" + c for c in _BASE})
    w = w.merge(b, on=["season", "league", "level"], how="left")
    hb = (w.l_obp > 0) & (w.l_slg > 0)                  # this league-season has a hitting baseline
    pb = (w.l_ra9 > 0) & (w.l_era > 0)
    obden = w.h_ab + w.h_bb + w.h_hbp + w.h_sf
    tb = w.h_h + w.h_d2 + 2 * w.h_d3 + 3 * w.h_hr
    w["ob_adj"] = ((w.h_h + w.h_bb + w.h_hbp) / w.l_obp).where(hb, 0.0)
    w["obden_b"] = obden.where(hb, 0.0)
    w["tb_adj"] = (tb / w.l_slg).where(hb, 0.0)
    w["ab_b"] = w.h_ab.where(hb, 0.0)
    w["so_adj"] = (w.h_so / w.l_k).where(hb, 0.0)
    w["bb_adj"] = (w.h_bb / w.l_bb).where(hb, 0.0)
    w["pa_b"] = w.h_pa.where(hb, 0.0)
    w["r_adj"] = (w.p_r / w.l_ra9).where(pb, 0.0)
    w["er_adj"] = (w.p_er / w.l_era).where(pb, 0.0)
    w["outs_b"] = w.p_outs.where(pb, 0.0)
    w["pso_adj"] = (w.p_so / w.l_pk).where(pb, 0.0)
    w["pbb_adj"] = (w.p_bb / w.l_pbb).where(pb, 0.0)
    w["bf_b"] = w.p_bf.where(pb, 0.0)
    w["pa_nob"] = w.h_pa.where(~hb, 0.0)                # playing time for which there is no baseline
    w["bf_nob"] = w.p_bf.where(~pb, 0.0)
    club_org = _club_org()
    w["org"] = [np.nan if pd.isna(c) or club_org.get((int(s), int(c))) is None else club_org[(int(s), int(c))]
                for s, c in zip(w.season, w.club)]
    w["club_listed"] = [(not pd.isna(c)) and (int(s), int(c)) in club_org for s, c in zip(w.season, w.club)]
    order = ["mlbam", "season", "level", "league", "club"] + (["date"] if dated else [])
    return w.sort_values(order).reset_index(drop=True)


class _Rows:
    """A row table as one array, with each player's rows found by his id."""

    def __init__(self, table: pd.DataFrame):
        self.data = table[_COLS].to_numpy(dtype=float)
        self.listed = table.club_listed.to_numpy(dtype=bool)
        ids = table.mlbam.to_numpy()
        cuts = np.flatnonzero(np.diff(ids)) + 1
        starts = np.concatenate([[0], cuts])
        ends = np.concatenate([cuts, [len(ids)]])
        self.where = {int(ids[a]): (int(a), int(b)) for a, b in zip(starts, ends)} if len(ids) else {}

    def of(self, mlbam) -> tuple:
        a, b = self.where.get(int(mlbam), (0, 0)) if mlbam is not None else (0, 0)
        return self.data[a:b], self.listed[a:b]


class _GameRows(_Rows):
    """Game-by-game rows, each with its day: the only door through which a game reaches a record."""

    def __init__(self, table: pd.DataFrame):
        super().__init__(table)
        self.day = table.date.to_numpy(dtype="datetime64[D]")

    def _dated(self, mlbam, season: int, date: pd.Timestamp) -> np.ndarray:
        a, b = self.where.get(int(mlbam), (0, 0)) if mlbam is not None else (0, 0)
        rows = self.data[a:b]
        return rows[(rows[:, _C["season"]] == season) & (self.day[a:b] < np.datetime64(pd.Timestamp(date).date()))]

    def elsewhere(self, mlbam, season: int, date: pd.Timestamp, org) -> int:
        """Days of `season` before `date` on which he played for a club that is NOT of
        organisation `org` (another organisation's club, or one with no parent in the lists)."""
        rows = self._dated(mlbam, season, date)
        return int((rows[:, _C["org"]] != org).sum())                 # an unknown parent (NaN) is not `org`

    def before(self, mlbam, season: int, date: pd.Timestamp, org=None) -> np.ndarray:
        """His games of `season` dated BEFORE `date` (the day itself is not counted), added up
        into one row per club: the same layout as a club's season line. With `org`, only his
        games for the clubs of that organisation."""
        rows = self._dated(mlbam, season, date)
        if org is not None:
            rows = rows[rows[:, _C["org"]] == org]
        if not len(rows):
            return rows
        _, group = np.unique(rows[:, [_C["level"], _C["league"], _C["club"]]], axis=0, return_inverse=True)
        group = np.asarray(group).ravel()
        out = np.zeros((int(group.max()) + 1, rows.shape[1]))
        for k in range(len(out)):
            part = rows[group == k]
            out[k] = part[0]
            out[k, _SUM] = part[:, _SUM].sum(axis=0)
            out[k, _C["n_clubs"]] = 1
        return out


@functools.lru_cache(maxsize=None)
def _game_rows() -> _GameRows:
    """Regular-season games of the players moved during a season, each measured against its
    league's LAST COMPLETED season."""
    g = game_lines()
    g = g[g.game_type == "R"].assign(age=np.nan)
    return _GameRows(_row_table(g, by_club=True, prior=True, dated=True))


@functools.lru_cache(maxsize=None)
def _game_have() -> frozenset:
    """(mlbam, season) whose game-by-game files, hitting and pitching both, are on disk."""
    f = game_files()
    f = f[f.group.isin(["hitting", "pitching"])]
    n = f.groupby(["mlbam", "season"]).group.nunique()
    return frozenset((int(m), int(y)) for (m, y), k in n.items() if k == 2)


@functools.lru_cache(maxsize=None)
def _game_fielding_index() -> dict:
    """mlbam -> [(season, day, position, games, organisation id or None)], regular-season games only."""
    d = game_fielding()
    d = d[d.game_type == "R"]
    club_org = _club_org()
    out: dict = {}
    for m, s, day, pos, g, c in zip(d.mlbam, d.season, d.date.to_numpy(dtype="datetime64[D]"), d.pos, d.g, d.club):
        out.setdefault(int(m), []).append((int(s), day, pos, int(g), club_org.get((int(s), int(c)))))
    return out


@functools.lru_cache(maxsize=None)
def _club_rows_by_player() -> _Rows:
    """Traded / Rule 5 players, one row per club and season (the one-player files)."""
    return _Rows(_row_table(player_lines(), by_club=True))


@functools.lru_cache(maxsize=None)
def _club_rows_to_date() -> _Rows:
    """The same rows, each measured against its league's LAST COMPLETED season: what an UNDATED
    this-season-to-date line is built from (only when UNDATED_TODATE is on)."""
    return _Rows(_row_table(player_lines(), by_club=True, prior=True))


@functools.lru_cache(maxsize=None)
def _level_rows_by_player() -> _Rows:
    """Every minor leaguer, one row per league and season (the season files)."""
    return _Rows(_row_table(league_lines(), by_club=False))


def _ratio(num: float, den: float):
    return None if den <= 0 else num / den


def _r(x, digits: int):
    return None if x is None else round(float(x), digits)


def _line(season: int, level, rows: np.ndarray) -> Line:
    """Add rows up into one Line."""
    t = rows[:, _SUM].sum(axis=0)
    v = dict(zip(_COLS[_SUM], t))
    h = {c: int(round(v["h_" + c])) for c in HIT}
    p = {c: int(round(v["p_" + c])) for c in PIT}
    tb = h["h"] + h["d2"] + 2 * h["d3"] + 3 * h["hr"]
    obp_rel, slg_rel = _ratio(v["ob_adj"], v["obden_b"]), _ratio(v["tb_adj"], v["ab_b"])
    ops_index = None if obp_rel is None or slg_rel is None else 100 * (obp_rel + slg_rel - 1)
    ra_rel = _ratio(27 * v["r_adj"], v["outs_b"])            # his runs per nine / the league's
    era_rel = _ratio(27 * v["er_adj"], v["outs_b"])
    inv = lambda rel: None if rel is None else (INDEX_CAP if rel <= 0 else min(100 / rel, INDEX_CAP))
    clubs = int(rows[:, _C["n_clubs"]].sum())
    return Line(
        season=season, level=level, clubs=clubs,
        leagues=tuple(sorted({int(x) for x in rows[:, _C["league"]]})),
        g=h["g"], pa=h["pa"], ab=h["ab"], h=h["h"], d2=h["d2"], d3=h["d3"], hr=h["hr"], bb=h["bb"], so=h["so"],
        hbp=h["hbp"], sf=h["sf"], sb=h["sb"],
        pg=p["g"], gs=p["gs"], outs=p["outs"], ph=p["h"], r=p["r"], er=p["er"], pbb=p["bb"], pso=p["so"],
        phr=p["hr"], bf=p["bf"],
        obp=_r(_ratio(h["h"] + h["bb"] + h["hbp"], h["ab"] + h["bb"] + h["hbp"] + h["sf"]), 3),
        slg=_r(_ratio(tb, h["ab"]), 3), ops_index=_r(ops_index, 1),
        k_pct=_r(_ratio(h["so"], h["pa"]), 3), bb_pct=_r(_ratio(h["bb"], h["pa"]), 3),
        k_index=_r(None if v["pa_b"] <= 0 else 100 * v["so_adj"] / v["pa_b"], 1),
        bb_index=_r(None if v["pa_b"] <= 0 else 100 * v["bb_adj"] / v["pa_b"], 1),
        ra9=_r(_ratio(27 * p["r"], p["outs"]), 2), era=_r(_ratio(27 * p["er"], p["outs"]), 2),
        ra_index=_r(inv(ra_rel), 1), era_index=_r(inv(era_rel), 1),
        pk_pct=_r(_ratio(p["so"], p["bf"]), 3), pbb_pct=_r(_ratio(p["bb"], p["bf"]), 3),
        pk_index=_r(None if v["bf_b"] <= 0 else 100 * v["pso_adj"] / v["bf_b"], 1),
        pbb_index=_r(None if v["bf_b"] <= 0 else 100 * v["pbb_adj"] / v["bf_b"], 1),
        baseline=bool(v["pa_nob"] <= 0 and v["bf_nob"] <= 0),
    )


@dataclass(frozen=True)
class SeasonLine:
    """One season on a record: the combined line, and its parts by level (highest level first)."""
    season: int
    seasons_ago: int            # 0 = this season to date; 1 = the last completed season; 2; 3
    to_date: bool
    age: int | None             # his age on 30 June that season
    total: Line
    parts: tuple
    top_level: int | None       # highest rung of the ladder with real playing time (REAL_PA / REAL_OUTS) ...
    main_level: int | None      # ... and the level with the most playing time
    baseline_season: int | None  # the season whose league averages the indexes are measured against:
    #                              the line's own season, or for a to-date line the last completed one

    @property
    def is_pitcher(self) -> bool:
        return self.total.outs > PITCHER_SHARE * self.total.pa

    @property
    def games(self) -> int:
        return self.total.g + self.total.pg


def _playing_time(line: Line) -> float:
    """Plate appearances and outs on one scale (REAL_PA plate appearances = REAL_OUTS outs)."""
    return line.pa + line.outs * REAL_PA / REAL_OUTS


def _season_line(season: int, rows: np.ndarray, seasons_ago: int, to_date: bool, age) -> SeasonLine:
    levels = sorted({int(x) for x in rows[:, _C["level"]]}, key=lambda lv: -LEVEL_RANK.get(lv, -1))
    parts = tuple(_line(season, lv, rows[rows[:, _C["level"]] == lv]) for lv in levels)
    ladder = [p for p in parts if p.level in LEVEL_RANK]
    real = [p for p in ladder if p.pa >= REAL_PA or p.outs >= REAL_OUTS]
    main = max(ladder, key=_playing_time) if ladder else None
    top = real[0] if real else main
    base = rows[:, _C["base_season"]]
    base = None if not len(base) or np.isnan(base).all() else int(np.nanmax(base))
    return SeasonLine(season, seasons_ago, to_date, age, _line(season, None, rows), parts,
                      None if top is None else top.level, None if main is None else main.level, base)


# ================================================================== the record: the man and his state
@dataclass(frozen=True)
class Draft:
    year: int
    round: str                  # the list's own label ("1", "C-A", "23")
    round_num: float
    pick: int                   # overall
    phase: str                  # always "JR": the regular June phase is the only one in the lists
    school_kind: str            # "high school" | "four-year college" | "junior college" | "unknown"
    age: int | None             # his age at the draft, in whole years
    team: str | None            # the drafting club (reveal only)


@dataclass(frozen=True)
class Facts:
    """What the sources say about the man himself. Nothing here depends on how his career went
    after the decision, except `primary_pos` (a whole-career label; build_state() reads only
    whether it says pitcher, and only for a man with no playing time on record) and any draft
    or first season later than the decision, which build_state() drops by date."""
    mlbam: int | None
    birth: pd.Timestamp | None
    birth_year: int | None
    birth_source: str           # "register" | "mlb file" | "register (year only)" | "... (year only: 1 January is
    #                             a placeholder)" | ""
    bats: str | None
    throws: str | None
    primary_pos: str | None
    first_pro: int | None       # first professional season, from the register
    drafts: tuple               # every time he was drafted: (year, round, round_num, pick, phase, school_kind, team)
    birth_alt: pd.Timestamp | None = None   # the MLB file's birth date, when the register's is used and they differ


@dataclass(frozen=True)
class ProspectState:
    """What was on record about a minor leaguer on the morning of `date`.

    PUBLIC SIDE (may be shown, or fed to the rating): everything from `era` down.
    REVEAL SIDE ONLY: `name` and `identity`. How a man was identified differs between players
    who later reached the majors and players who never did (see the report), so nothing in
    `identity` may reach a card or a rating."""
    name: str                   # real name: for the reveal only
    date: pd.Timestamp
    identity: Identity          # for the reveal and for audits only
    era: str                    # "stats" | "pedigree": depends on the date and nothing else
    season: int                 # the season the decision is about
    in_season: bool
    # the man
    age: int | None             # WHOLE years old on the date (from a birth year alone: the date's year minus it)
    season_age: int | None      # age on 30 June of `season`
    age_source: str             # "register" | "mlb file" | "register (year only)" | "register (year only: 1 January
    #                             is a placeholder)" | "mlb file (year only: ...)" | "season line" | ""
    role: str | None            # "hitter" | "pitcher"
    role_source: str            # "lines" (from his playing time before the date) | "primary position" (no
    #                             playing time on record: the person file calls him a pitcher, or something
    #                             else; when it gives no position he has no role) | ""
    position: str | None        # "P" for a pitcher; for a hitter the position he played most in the latest season
    #                             shown, from games by position before the date (2005 on); otherwise None.
    #                             NEVER from the person file's whole-career label
    position_source: str        # "fielding" (games by position before the date) | "lines" (a pitcher by his
    #                             lines) | "primary position" (a pitcher by the label, no lines) | ""
    bats: str | None
    throws: str | None
    # pedigree
    draft: Draft | None         # his most recent draft on record before the date
    draft_status: str           # "drafted" | "not drafted" | "not in the June lists" | "unknown"
    times_drafted: int
    first_pro_season: int | None
    pro_seasons: int | None     # seasons as a professional up to the date (first season = 1)
    # the playing record (stats era only)
    lines: tuple                # his lines in the last SEASONS_SHOWN completed seasons, most recent first
    current: SeasonLine | None  # this season to date (in-season decisions)
    # The next four describe the SOURCE and the DATE, never how things went later: none reads a row dated
    # after the day. They are not features (features() leaves them out).
    current_due: bool           # an in-season decision in the stats era, man identified (the date decides)
    todate_ok: bool | None      # None when not current_due; True = a to-date line is given (`current`); False = none
    #                             can be given, and todate_note says why (no game dates before 2005; his games of
    #                             this season not on disk; the club he left is not an organisation in the lists)
    todate_partial: bool        # the line is given, and he ALSO has games before the day for another club, which
    #                             are not on it (todate_note says how many days)
    todate_note: str
    seasons_played: int         # completed seasons with a line before the date (the source starts in 1988)
    last_played: int | None     # the most recent completed season with a line before the date
    career_top_level: int | None    # highest rung with real playing time in any completed season before the date
    gaps: tuple                 # holes in the source that touch the seasons shown (by date only)
    note: str                   # what kind of record this is, in plain words
    season_share: float | None = None   # in season: the share of the MAJOR-league season's days gone by on the
    #                             date (0-1; the minor-league calendar is not in the data). None out of season.
    #                             Says roughly how much of a season a to-date line can cover
    age_conflict: float | None = None   # years between the register's birth date (the one used) and the MLB
    #                             file's, when both exist and differ; None when they agree or only one exists
    record_kind: str = ""       # one of RECORD_KINDS; `note` is that kind's fixed wording

    @property
    def resolved(self) -> bool:
        return self.identity.resolved

    @property
    def has_lines(self) -> bool:
        return bool(self.lines) or (self.current is not None and self.current.games > 0)


_POS_UNKNOWN = {None, "", "X", "PH", "PR", "UT", "TWP"}
_POS_ORDER = ["C", "SS", "2B", "3B", "CF", "RF", "LF", "1B", "OF", "IF", "DH"]
POS_GROUP = {"C": "C", "1B": "IF", "2B": "IF", "3B": "IF", "SS": "IF", "IF": "IF",
             "LF": "OF", "CF": "OF", "RF": "OF", "OF": "OF"}
"""Catcher, infielder or outfielder for an exact position (for features()). The person file's
position label is NOT a source of position: it is a whole-career label, exact (LF, CF, RF, DH)
for men who reached the majors and often only "OF" / "IF" for men who did not, and even
grouped it disagrees with the games a man was playing at the time more often for one group
than for the other (see the report). A hitter's position comes from games played before the
date, or not at all."""
PLACEHOLDER_BIRTHDAY = (1, 1)
"""A birth date of 1 January is what the sources write when only the year is known (or not even
that for certain), so it is read as a birth YEAR: age_source then says "year only"."""
DRAFT_PHASES_LAST = 1986
"""The transaction file records January and secondary-phase draft picks through this year;
MLB's lists hold none of them. A man who turned professional by the next season and is not in
the June lists may have been one of those picks, so "not drafted" cannot be said of him."""


def facts(mlbam, register_key=None) -> Facts:
    """Look a man up in the register, the MLB person records and the draft lists."""
    r = register()
    i = None
    if mlbam is not None:
        i = _register_ids()[1].get(int(mlbam))
    if i is None and register_key is not None:
        i = _register_key_index().get(register_key)
    birth, birth_year, source, first_pro = None, None, "", None
    if i is not None:
        y, m, d = r.birth_year.iat[i], r.birth_month.iat[i], r.birth_day.iat[i]
        placeholder = False
        if not pd.isna(y) and not pd.isna(m) and not pd.isna(d):
            placeholder = (int(m), int(d)) == PLACEHOLDER_BIRTHDAY
            try:
                if not placeholder:
                    birth, birth_year, source = pd.Timestamp(int(y), int(m), int(d)), int(y), "register"
            except ValueError:
                pass
        if birth is None and not pd.isna(y):
            birth_year = int(y)
            source = "register (year only: 1 January is a placeholder)" if placeholder else "register (year only)"
        if not pd.isna(r.pro_first.iat[i]):
            first_pro = int(r.pro_first.iat[i])
    bats = throws = pos = birth_alt = None
    if mlbam is not None:
        j = _person_index().get(int(mlbam))
        if j is not None:
            p = persons()
            bats, throws, pos = p.bats.iat[j], p.throws.iat[j], p.pos.iat[j]
            bats, throws, pos = [x if isinstance(x, str) and x else None for x in (bats, throws, pos)]
            other = p.birth_date.iat[j]
            if not pd.isna(other) and (other.month, other.day) == PLACEHOLDER_BIRTHDAY:
                if birth is None and birth_year is None:
                    birth_year, source = int(other.year), "mlb file (year only: 1 January is a placeholder)"
                elif (birth.year if birth is not None else birth_year) != other.year:
                    birth_alt = other                                 # the two sources give different YEARS
            elif birth is None and not pd.isna(other):
                birth, birth_year, source = other, int(other.year), "mlb file"
            elif birth is not None and not pd.isna(other) and other != birth:
                birth_alt = other
    drafts = ()
    if mlbam is not None:
        d = draft_picks()
        rows = sorted(_draft_index()[0].get(int(mlbam), []), key=lambda k: d.year.iat[k])
        drafts = tuple((int(d.year.iat[k]), d["round"].iat[k], float(d.round_num.iat[k]), int(d.pick.iat[k]),
                        d.phase.iat[k], d.school_kind.iat[k], d.team.iat[k]) for k in rows)
    return Facts(None if mlbam is None else int(mlbam), birth, birth_year, source, bats, throws, pos, first_pro, drafts,
                 birth_alt)


@functools.lru_cache(maxsize=None)
def _register_key_index() -> dict:
    r = register()
    return {k: i for i, k in zip(r.index, r.key)}


@functools.lru_cache(maxsize=None)
def _person_index() -> dict:
    p = persons()
    return {int(m): i for i, m in zip(p.index, p.mlbam)}


def era_of(date: pd.Timestamp) -> str:
    """"stats" or "pedigree". The date decides, and nothing else."""
    return "stats" if pd.Timestamp(date) >= STATS_ERA_START else "pedigree"


def position_on_record(date: pd.Timestamp) -> bool:
    """Could a hitter's position be on record on this date? Games by position exist from
    FIRST_FIELDING, so: yes when the last completed season, or the season in progress, is 2005
    or later. Before that NO hitter has a position, whoever he is (a card should leave the
    line out for everyone rather than show it empty)."""
    at = calendar.locate(pd.Timestamp(date))
    return at.last_season >= FIRST_FIELDING or (at.in_season and at.season >= FIRST_GAMELOG)


def known_gaps(seasons_wanted) -> tuple:
    """The holes in the source that touch these seasons (a fact about the source and the dates,
    never about the player)."""
    out = []
    for test, text in SOURCE_GAPS:
        if any(test(s) for s in seasons_wanted) and text not in out:
            out.append(text)
    return tuple(out)


def _season_age(birth, birth_year, season: int):
    if birth is not None:
        return int(season - birth.year - (1 if birth.month > 6 else 0))
    return None


def whole_years(birth: pd.Timestamp, day: pd.Timestamp) -> int:
    """Completed years of age on `day`."""
    return int(day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day)))


_NO_ROWS = np.zeros((0, len(_COLS)))

NOT_PLAYED_NOTE = "has not played a professional game yet: no game on record before this date"
"""The fixed wording of a record of a man with no game before the date. It is a COMPLETE record
(a card of its own kind: age, hand, pitcher or hitter, draft), not a thin one: that he had not
played yet was true on the day."""
RECORD_KINDS = ("season lines", "has not played yet", "first season under way", "no line on record",
                "pedigree era", "no MLB id", "not identified")
"""ProspectState.record_kind:
  season lines            at least one line in the last SEASONS_SHOWN completed seasons, or games this season to date
  has not played yet      no game on record before the date, and nothing says he had played (NOT_PLAYED_NOTE)
  first season under way  a move during a season, no completed season behind him, and this season's games
                          cannot be given (no game dates before 2005, or see todate_note): he may have played
  no line on record       he has played, but has no line in the last SEASONS_SHOWN seasons; or the source has
                          no line of his at all while the register has him a professional in an earlier season
  pedigree era / no MLB id / not identified"""


def build_state(name: str, identity: Identity, who: Facts, date: pd.Timestamp,
                done_rows: np.ndarray, current_rows, fielding: list,
                todate_ok=None, todate_note: str = "", era: str | None = None,
                todate_partial: bool = False) -> ProspectState:
    """The one place a record is put together. PURE: it reads no file and no loader.

    It is handed only rows dated before the decision:
      done_rows      his lines of completed seasons (any later season is dropped here again, by date)
      current_rows   his lines of this season to date, or None when none is due or none can be given
      fielding       [(season, position, games)] before the date
    `era` overrides the date's era (for the rating model's fitting only; a card must not)."""
    date = pd.Timestamp(date)
    at = calendar.locate(date)
    era = era or era_of(date)
    stats = era == "stats"
    resolved = identity.resolved
    done = done_rows if done_rows is not None else _NO_ROWS
    done = done[done[:, _C["season"]] <= at.last_season]             # belt and braces: nothing after the date
    if not at.in_season:
        current_rows = None
    elif current_rows is not None:
        current_rows = current_rows[current_rows[:, _C["season"]] == at.season]

    # ---- age
    age = season_age = None
    source = who.birth_source
    if who.birth is not None:
        age = whole_years(who.birth, date)
        season_age = _season_age(who.birth, who.birth_year, at.season)
    elif who.birth_year is not None:
        season_age = at.season - who.birth_year
        age = int(date.year - who.birth_year)
    elif stats and len(done) and not np.isnan(done[:, _C["age"]]).all():
        k = int(np.nanargmax(np.where(np.isnan(done[:, _C["age"]]), -1, done[:, _C["season"]])))
        season_age = int(done[k, _C["age"]] + (at.season - done[k, _C["season"]]))
        source = "season line"

    def line_age(season: int, rows: np.ndarray):
        if who.birth is not None:
            return _season_age(who.birth, who.birth_year, season)
        if who.birth_year is not None:
            return int(season - who.birth_year)
        ages = rows[:, _C["age"]]
        return None if not len(ages) or np.isnan(ages).all() else int(np.nanmax(ages))

    # ---- lines
    lines, current, seasons_played, last_played, career_top, played = (), None, 0, None, None, []
    current_due = bool(stats and at.in_season and resolved)
    if stats and resolved:
        played = sorted({int(s) for s in done[:, _C["season"]]}, reverse=True)
        seasons_played = len(played)
        last_played = played[0] if played else None
        built = []
        for s in played:
            rows = done[done[:, _C["season"]] == s]
            ago = at.last_season - s + 1
            line = _season_line(s, rows, ago, False, line_age(s, rows))
            if ago <= SEASONS_SHOWN:
                built.append(line)
            top = line.top_level
            if top is not None and (career_top is None or LEVEL_RANK[top] > LEVEL_RANK[career_top]):
                career_top = top
        lines = tuple(built)
        if current_due and todate_ok and current_rows is not None:
            cur_age = line_age(at.season, current_rows) if len(current_rows) else None
            current = _season_line(at.season, current_rows, 0, True, season_age if cur_age is None else cur_age)
    if not current_due:
        todate_ok, todate_note, todate_partial = None, "", False
    elif not todate_ok:
        todate_ok, todate_partial = False, False

    # ---- hitter or pitcher, and position
    # Role: from his own playing time before the date. Only a man with none on record is called
    # a pitcher or a hitter by the person file's label (the documented exception). Position: a
    # pitcher is "P"; a hitter's comes from games by position before the date and from nothing else.
    role = role_source = position = position_source = None
    recent = [x for x in ([current] if current is not None else []) + list(lines) if x.total.pa + x.total.outs > 0]
    if recent:
        role, role_source = ("pitcher" if recent[0].is_pitcher else "hitter"), "lines"
    elif who.primary_pos not in _POS_UNKNOWN:
        role, role_source = ("pitcher" if who.primary_pos == "P" else "hitter"), "primary position"
    if role == "pitcher":
        position, position_source = "P", role_source
    elif role == "hitter":
        shown = {x.season for x in recent}
        games: dict = {}
        for s, pos, g in fielding:
            if stats and s in shown and s <= at.season and pos not in ("P",) and pos not in _POS_UNKNOWN:
                games.setdefault(s, {})
                games[s][pos] = games[s].get(pos, 0) + g
        if games:
            latest = games[max(games)]
            field = {k: v for k, v in latest.items() if k != "DH"} or latest
            position = max(field, key=lambda k: (field[k], -_POS_ORDER.index(k) if k in _POS_ORDER else -99))
            position_source = "fielding"
    if not resolved:
        role = position = None
        role_source = position_source = ""

    # ---- pedigree
    on_record = [d for d in who.drafts if _draft_on_record(d[0], date)]
    draft, status = None, "unknown"
    # His first professional season is on record once that season is over. The register knows
    # the year a man first played even when that was still ahead of him on the day, so a year
    # later than the last completed season is never shown as it stands: it becomes "this
    # season" when games of his this season are on record before the date, and nothing otherwise.
    first_pro = who.first_pro
    if first_pro is not None and first_pro > at.last_season:
        first_pro = at.season if (at.in_season and current is not None and current.games > 0) else None
    if played and who.first_pro is not None and played[-1] < who.first_pro:
        first_pro = played[-1]                                       # a line earlier than the register's year
    if resolved and who.mlbam is not None:
        if on_record:
            y, rnd, num, pick, phase, kind, team = on_record[-1]
            at_draft = (whole_years(who.birth, pd.Timestamp(y, *DRAFT_KNOWN_FROM)) if who.birth is not None else
                        None if who.birth_year is None else int(y - who.birth_year))
            draft, status = Draft(y, rnd, num, pick, phase, kind, at_draft, team), "drafted"
        else:
            entered = first_pro if first_pro is not None else at.season - DRAFT_LOOKBACK
            status = "not in the June lists" if entered <= DRAFT_PHASES_LAST + 1 else "not drafted"
    pro_seasons = None if first_pro is None else max(at.season - first_pro + (1 if at.in_season else 0), 0)

    # ---- what kind of record is this
    wanted = [at.last_season - k for k in range(SEASONS_SHOWN)] + ([at.season] if at.in_season else [])
    gaps = known_gaps(wanted) if stats and resolved else ()
    share = round(float(at.frac_played), 3) if at.in_season else None
    conflict = None
    if resolved and who.birth is not None and who.birth_alt is not None:
        conflict = round(abs((who.birth_alt - who.birth).days) / 365.25, 1)
    elif resolved and who.birth_year is not None and who.birth_alt is not None:
        conflict = float(abs(who.birth_alt.year - who.birth_year))   # two placeholders that name different years
    pro_before = first_pro is not None and first_pro <= at.last_season       # the register: a professional earlier
    if not resolved:
        kind, note = "not identified", f"not identified: {identity.note}"
    elif not stats:
        kind, note = "pedigree era", "pedigree era: age and pedigree only (decisions before the stats era show no season lines)"
    elif who.mlbam is None:
        kind, note = "no MLB id", "identified in the register only: no MLB id, so no season lines or draft record can be looked up"
    elif lines or (current is not None and current.games > 0):
        kind, note = "season lines", "season lines on record"
    elif seasons_played == 0 and pro_before:
        kind, note = "no line on record", (f"no minor-league line on record (the register has him a professional since "
                                         f"{first_pro})")
    elif seasons_played == 0 and current_due and (current is None or todate_partial):
        kind, note = "first season under way", "no completed minor-league season on record, and this season's games cannot be shown"
    elif seasons_played == 0:
        kind, note = "has not played yet", NOT_PLAYED_NOTE
    else:
        kind, note = "no line on record", (f"no minor-league games on record in the last {SEASONS_SHOWN} seasons "
                                         f"(last line: {last_played})")
    return ProspectState(
        name=name, date=date, identity=identity, era=era, season=at.season, in_season=at.in_season,
        age=age if resolved else None, season_age=season_age if resolved else None,
        age_source=source if resolved and (age is not None or season_age is not None) else "",
        role=role, role_source=role_source or "", position=position, position_source=position_source or "",
        bats=who.bats if resolved else None, throws=who.throws if resolved else None,
        draft=draft, draft_status=status, times_drafted=len(on_record) if resolved else 0,
        first_pro_season=first_pro if resolved else None, pro_seasons=pro_seasons if resolved else None,
        lines=lines, current=current, current_due=current_due, todate_ok=todate_ok,
        todate_partial=bool(todate_partial), todate_note=todate_note,
        seasons_played=seasons_played, last_played=last_played, career_top_level=career_top, gaps=gaps, note=note,
        season_share=share, age_conflict=conflict, record_kind=kind)


# ================================================================== line providers
TRADE_ROWS = ("T", "Tp", "Tn", "Tr", "Tv")
"""The transaction-file rows that returned_later() and joined_this_season() may read: trades and
their voided / returned / named-later forms. These are the only rows the file has for a man who
never reached the majors; signings, drafts, waiver claims and releases are recorded only for
men who did, so a flag that read them would be raised for one group and never for the other.
A record reads joined_this_season() (rows up to the day) only when UNDATED_TODATE is on, and
never returned_later() (a row after the day): that one is for the question pool."""
NO_ORG_NOTE = "the club he left is not one of the major-league organisations in the club lists"
NO_DATES_NOTE = (f"the source has no game dates before {FIRST_GAMELOG}: his games this season cannot be told "
                 "from games played after the move, so none are shown")
NOT_FETCHED_NOTE = ("his games of this season have not been downloaded by date "
                    "(python -m pipeline.fetch_prospects --only gamelogs)")


@functools.lru_cache(maxsize=None)
def _moves_by_player() -> dict:
    """Lahman id, or bare name, -> [(yyyymmdd, from club, to club)]: every TRADE_ROWS row of the
    transaction file that sends a player to a club."""
    t = sources.transactions()
    t = t[(t.to_team != "") & (t.player != "") & t.type.isin(TRADE_ROWS)]
    out: dict = {}
    for player, pid, date, a, b in zip(t.player, t.pid, t.date, t.from_team, t.to_team):
        out.setdefault(pid if isinstance(pid, str) and pid else player, []).append((date, a, b))
    return out


def returned_later(name: str, pid, date: pd.Timestamp, from_team: str) -> bool:
    """Does the transaction file send him BACK to the club he left before that season is over?

    NOT USED TO BUILD ANY RECORD (it reads a LATER row of the transaction file). It is here for
    the question pool, and only matters when UNDATED_TODATE is on: an undated to-date line is
    his season total with the club he left, which for such a man holds games after the move,
    so with the switch on the few trades this flags must stay out of the pool. A dated to-date
    line (2005 on) needs no such test."""
    date = pd.Timestamp(date)
    bounds = calendar.season_bounds().get(date.year)
    day = date.strftime("%Y%m%d")
    end = bounds[1].strftime("%Y%m%d") if bounds is not None else f"{date.year}1231"
    return any(day < d <= end and b == from_team for d, a, b in _moves_by_player().get(_pid(pid) or name, []))


def joined_this_season(name: str, pid, date: pd.Timestamp, from_team: str):
    """The day the transaction file shows him JOINING the club he is now leaving in a trade, if
    that was during this season (on or after its opening day, up to the day of the move); else
    None. Trades only (see TRADE_ROWS). Only matters when UNDATED_TODATE is on: an undated
    to-date line holds his games with the club he is leaving and so misses his games earlier
    that season for another club (todate_partial). A dated line holds every game before the day."""
    date = pd.Timestamp(date)
    bounds = calendar.season_bounds().get(date.year)
    if bounds is None:
        return None
    start, day = bounds[0].strftime("%Y%m%d"), date.strftime("%Y%m%d")
    days = [d for d, a, b in _moves_by_player().get(_pid(pid) or name, [])
            if start <= d <= day and b == from_team and a != from_team]
    return max(days) if days else None


def _fielding_before(mlbam, date: pd.Timestamp, org=None) -> list:
    """[(season, position, games)] on record before the date: completed seasons (the season
    totals), and this season's games DATED before the day for the clubs of organisation `org`
    (the game-by-game files; the same games a to-date line is made of)."""
    if mlbam is None:
        return []
    at = calendar.locate(date)
    out = [(season, pos, g) for season, _club, pos, g in _fielding_index(True).get(int(mlbam), ())
           if season <= at.last_season]
    if at.in_season and org is not None:
        day = np.datetime64(pd.Timestamp(date).date())
        out += [(season, pos, g) for season, when, pos, g, o in _game_fielding_index().get(int(mlbam), ())
                if season == at.season and when < day and o == org]
    return out


@functools.lru_cache(maxsize=None)
def _fielding_index(by_club: bool) -> dict:
    """mlbam -> [(season, club or 0, position, games)]."""
    d = player_fielding() if by_club else league_fielding()
    clubs = d.club if by_club else [0] * len(d)
    out: dict = {}
    for m, s, c, pos, g in zip(d.mlbam, d.season, clubs, d.pos, d.g):
        out.setdefault(int(m), []).append((int(s), int(c), pos, int(g)))
    return out


def calendar_allows(rows: np.ndarray, date: pd.Timestamp) -> bool:
    """Could these season-total rows (one per club) all have been played before `date`? False
    when a level's games outnumber the days since CALENDAR's opening day for it by more than
    CALENDAR_SLACK, or its starts the days / DAYS_PER_START. It can only catch the impossible:
    a total that holds a few later games passes. Used when UNDATED_TODATE is on."""
    date = pd.Timestamp(date)
    for level in {int(x) for x in rows[:, _C["level"]]}:
        part = rows[rows[:, _C["level"]] == level]
        month, day = CALENDAR.get(level, (4, 1))
        days = max((date - pd.Timestamp(date.year, month, day)).days, 0)
        games = max(part[:, _C["h_g"]].sum(), part[:, _C["p_g"]].sum())
        if games > days + CALENDAR_SLACK or part[:, _C["p_gs"]].sum() > days / DAYS_PER_START + CALENDAR_SLACK:
            return False
    return True


def _undated_rows(mlbam, name: str, pid, date: pd.Timestamp, from_team: str) -> tuple:
    """(rows or None, todate_ok, note, partial) for a season with no game dates, when
    UNDATED_TODATE is on: his season totals with affiliates of the organisation he is leaving,
    and only those (another organisation's clubs, or a club whose parent the lists do not give,
    may be later). Withheld when the club he left is not a known organisation or when the total
    holds more games than the calendar allows. `partial`: the transaction file shows him joining
    that club earlier the same season (a row dated up to the day; no later row is read)."""
    at = calendar.locate(date)
    from_org = org_id(from_team)
    if from_org is None:
        return None, False, NO_ORG_NOTE, False
    to_date, _ = _club_rows_to_date().of(mlbam)              # the same rows, against last season's league averages
    mine = to_date[(to_date[:, _C["season"]] == at.season) & (to_date[:, _C["org"]] == from_org)]
    if not calendar_allows(mine, date):
        return None, False, ("his season total with the club he left holds more games than had been played by "
                             "this date: he did not leave on the day the transaction file gives"), False
    joined = joined_this_season(name, pid, date, from_team)
    if joined:
        return mine, True, (f"he joined the club he is leaving on {pd.Timestamp(joined).strftime('%d %b %Y')}: "
                            "his games earlier that season are not on this line"), True
    return mine, True, "", False


def dated_rows(mlbam, name: str, pid, date: pd.Timestamp, from_team: str) -> tuple:
    """A traded player's lines that were on record on `date`:
    (completed seasons, this season to date or None, todate_ok, note, partial).

    This season to date, for a move during a season:
      FIRST_GAMELOG on   his games dated BEFORE the day for the clubs of the organisation he is
                         leaving (`from_team`), one row per club, measured against each
                         league's last completed season. Not given when his game-by-game files
                         are not on disk (NOT_FETCHED_NOTE) or `from_team` is not an
                         organisation in the club lists (NO_ORG_NOTE). `partial` is True when
                         he also has games before the day for another club (the note says on
                         how many days): they are not on the line.
      earlier seasons    nothing (todate_ok False, NO_DATES_NOTE): a season total has no dates.
                         With UNDATED_TODATE on: see _undated_rows().
    `name` and `pid` are read only by the undated route. No route reads anything dated after
    the day."""
    date = pd.Timestamp(date)
    at = calendar.locate(date)
    rows, _listed = _club_rows_by_player().of(mlbam)
    done = rows[rows[:, _C["season"]] <= at.last_season]
    if not at.in_season:
        return done, None, None, "", False
    if at.season >= FIRST_GAMELOG:
        if (int(mlbam), at.season) not in _game_have():
            return done, None, False, NOT_FETCHED_NOTE, False
        from_org = org_id(from_team)
        if from_org is None:
            return done, None, False, NO_ORG_NOTE, False
        games = _game_rows()
        other = games.elsewhere(mlbam, at.season, date, from_org)
        note = "" if not other else (f"he also played on {other} day(s) this season before the date for a club that is "
                                     "not one of the organisation he is leaving: those games are not on this line")
        return done, games.before(mlbam, at.season, date, from_org), True, note, bool(other)
    if not UNDATED_TODATE:
        return done, None, False, NO_DATES_NOTE, False
    return (done,) + _undated_rows(mlbam, name, pid, date, from_team)


def unplaced_rows(mlbam, season: int) -> int:
    """How many of his lines in `season` are with a club whose parent organisation the club
    lists do not give (or that is missing from that season's list). FOR THE REPORT ONLY, and it
    matters only for an undated to-date line (UNDATED_TODATE), which leaves such a line out."""
    rows, _listed = _club_rows_by_player().of(mlbam)
    this = rows[:, _C["season"]] == season
    return int(np.isnan(rows[this][:, _C["org"]]).sum())


def record(identity: Identity, name: str, pid, date: pd.Timestamp, from_team: str,
           era: str | None = None) -> ProspectState:
    """The record of an ALREADY IDENTIFIED minor leaguer on the morning of `date`.

    This is everything state() does after resolve(): it reads only what was on record that
    morning (see the module notes), which the time-machine test checks by calling it inside a
    copy of the data where everything later has been destroyed. A caller that must survive
    such a test (the grade, the cards) should resolve() once when the question pool is built,
    keep the Identity with the move, and call record() from then on.

    `from_team` decides whose games a this-season-to-date line holds: his games before the day
    for the clubs of that organisation (so `date` should be the day he left it). `name` and
    `pid` are read only when UNDATED_TODATE is on. A to-date line needs his game-by-game files,
    which are fetched for the season of each real move."""
    date = pd.Timestamp(date)
    pid = _pid(pid)
    who = facts(identity.mlbam, identity.register_key) if identity.resolved else facts(None)
    if identity.mlbam is None:
        why = "" if not identity.resolved else "no MLB id, so no playing record can be looked up"
        return build_state(clean_name(name), identity, who, date, None, None, [], False, why, era)
    done, current, ok, why, partial = dated_rows(identity.mlbam, name, pid, date, from_team)
    fielding = _fielding_before(identity.mlbam, date, org_id(from_team))
    return build_state(clean_name(name), identity, who, date, done, current, fielding, ok, why, era, bool(partial))


def state(name: str, pid, date: pd.Timestamp, from_team: str, to_team: str | None = None,
          era: str | None = None) -> ProspectState:
    """The record of a traded or Rule 5 minor leaguer on the morning of `date`.

    name, pid (Lahman id or None), from_team: as in moves.Asset. to_team only helps to identify
    him. Everything in the result was on record that morning; see the module notes. Identifying
    him may look at later seasons, so the grade and the cards should not call this: they call
    resolve() once, when the pool is built, and record() after that."""
    date = pd.Timestamp(date)
    return record(resolve(name, _pid(pid), date, from_team, to_team), name, pid, date, from_team, era)


def league_state(mlbam: int, season: int, era: str | None = None) -> ProspectState:
    """The record of ANY minor leaguer as it stood when `season` was over (on 1 November),
    built by the same build_state() from the season files. For fitting the rating.

    The era follows the date like everywhere else, so after the 1988 and 1989 seasons this
    gives a pedigree record; pass era="stats" to see the lines anyway (fitting only). To
    apply a rating fitted on these records to an in-season state(), use fold_current()."""
    date = pd.Timestamp(int(season), 11, 1)
    rows, _ = _level_rows_by_player().of(mlbam)
    rows = rows[rows[:, _C["season"]] <= season]
    j = _person_index().get(int(mlbam))
    name = persons().name.iat[j] if j is not None else str(mlbam)
    ident = Identity(name, int(mlbam), "mlbam", True, None, "asked for by MLB id", 1)
    fielding = [(s, pos, g) for s, _c, pos, g in _fielding_index(False).get(int(mlbam), ()) if s <= season]
    return build_state(name, ident, facts(int(mlbam)), date, rows, None, fielding, era=era)


def league_players(season: int) -> list:
    """MLB ids of everyone with a minor-league line in `season` (the season files)."""
    d = league_lines()
    return sorted(int(m) for m in d.mlbam[d.season == season].unique())


def fold_current(s: ProspectState) -> ProspectState:
    """An in-season record re-expressed the way league_state() expresses a record at season's
    end, so that the rating fitted on end-of-season records can be applied to it: the
    this-season-to-date line becomes the most recent season (seasons_ago 1, still marked
    to_date), the older lines move back one, `season` moves on one, and `age` becomes his age
    in whole years on 1 November of the season in progress (where league_state() measures it:
    his birth date is looked up again for that; season_age moves on one with the season). `date` and `season_share` stay as they were: season_share says how
    much of a season that most recent line can cover.

    Only when the to-date line has games; otherwise the record is returned unchanged (it
    already reads like the end of last season).

    WHAT THIS DOES NOT DO: it does not turn part of a season into a whole one. The folded
    line's counting stats (g, pa, hr, outs ...) are for part of a season; league_state() never
    produces such a line, so a rating fitted on league_state() records has never seen one and
    will read it as a short season unless the playing time is scaled (by season_share, or
    better by what is measured in the report) or left out in favour of rates and indexes."""
    if s.current is None or s.current.games == 0:
        return s
    cur = dataclasses.replace(s.current, seasons_ago=1)
    older = tuple(dataclasses.replace(x, seasons_ago=x.seasons_ago + 1) for x in s.lines)
    lines = tuple(x for x in (cur,) + older if x.seasons_ago <= SEASONS_SHOWN)
    top = s.career_top_level
    if cur.top_level is not None and (top is None or LEVEL_RANK[cur.top_level] > LEVEL_RANK[top]):
        top = cur.top_level
    age = s.age
    if age is not None and s.identity.resolved:
        who = facts(s.identity.mlbam, s.identity.register_key)
        if who.birth is not None:
            age = whole_years(who.birth, pd.Timestamp(s.season, 11, 1))
        elif who.birth_year is not None:
            age = int(s.season - who.birth_year)
    return dataclasses.replace(
        s, season=s.season + 1, in_season=False, age=age,
        season_age=None if s.season_age is None else s.season_age + 1,
        lines=lines, current=None, current_due=False, todate_ok=None, todate_partial=False, todate_note="",
        seasons_played=s.seasons_played + 1, last_played=cur.season, career_top_level=top)


# ================================================================== numbers for the rating model
_POS_EXACT = {"SS": "pos_ss", "2B": "pos_2b", "3B": "pos_3b", "1B": "pos_1b", "CF": "pos_cf",
              "LF": "pos_corner_of", "RF": "pos_corner_of", "DH": "pos_dh"}
_NAN = float("nan")


def _num(x) -> float:
    return _NAN if x is None else float(x)


_SEASON_KEYS = ["played", "to_date", "pitcher", "top_rank", "main_rank", "levels", "g", "pa", "hr", "sb", "ops_index",
                "k_index", "bb_index", "k_pct", "bb_pct", "top_pa", "top_ops_index", "pg", "gs", "outs", "ra_index",
                "era_index", "pk_index", "pbb_index", "pk_pct", "pbb_pct", "top_outs", "top_ra_index", "age"]
_HIT_KEYS = ("g", "pa", "hr", "sb", "ops_index", "k_index", "bb_index", "k_pct", "bb_pct", "top_pa", "top_ops_index")
_PIT_KEYS = ("pg", "gs", "outs", "ra_index", "era_index", "pk_index", "pbb_index", "pk_pct", "pbb_pct", "top_outs",
             "top_ra_index")


def _season_features(prefix: str, x: SeasonLine | None) -> dict:
    if x is None:
        return {f"{prefix}_{k}": (0.0 if k == "played" else _NAN) for k in _SEASON_KEYS}
    t = x.total
    top = next((p for p in x.parts if p.level == x.top_level), None)
    v = dict(played=1.0, to_date=float(x.to_date), pitcher=float(x.is_pitcher),
             top_rank=_num(LEVEL_RANK.get(x.top_level)), main_rank=_num(LEVEL_RANK.get(x.main_level)),
             levels=float(len(x.parts)), g=t.g, pa=t.pa, hr=t.hr, sb=t.sb, ops_index=_num(t.ops_index),
             k_index=_num(t.k_index), bb_index=_num(t.bb_index), k_pct=_num(t.k_pct), bb_pct=_num(t.bb_pct),
             top_pa=_num(top.pa if top else None), top_ops_index=_num(top.ops_index if top else None),
             pg=t.pg, gs=t.gs, outs=t.outs, ra_index=_num(t.ra_index), era_index=_num(t.era_index),
             pk_index=_num(t.pk_index), pbb_index=_num(t.pbb_index), pk_pct=_num(t.pk_pct), pbb_pct=_num(t.pbb_pct),
             top_outs=_num(top.outs if top else None), top_ra_index=_num(top.ra_index if top else None),
             age=_num(x.age))
    for k in (_HIT_KEYS if x.is_pitcher else _PIT_KEYS):       # the other side of the ball that season: not known
        v[k] = _NAN
    return {f"{prefix}_{k}": float(v[k]) for k in _SEASON_KEYS}


def features(s: ProspectState) -> dict:
    """A flat dict of numbers describing a state (NaN = not known / does not apply).

    s0_* is this season to date; s1_*, s2_*, s3_* are the last, second-last and third-last
    COMPLETED seasons by the calendar (played = 0 when he has no line that season, which is not
    the same as the line being unknown: see `gaps`). *_rank is the level on the ladder:
    6 Triple-A, 5 Double-A, 4 High-A, 3 Single-A, 2 short-season, 1 Rookie, 0 foreign rookie
    (the Mexican League is not on the ladder: NaN). top_* is the highest level with real
    playing time that season.

    Each season carries ONE side of the ball: s{k}_pitcher says which (1 = his line that season
    is a pitcher's), and the other side's numbers are NaN (a pitcher's handful of plate
    appearances would otherwise give him a hitting index). Indexes point different ways (see
    Line: higher is worse on k_index and pbb_index) and an index can rest on one plate
    appearance: weight or shrink by s{k}_pa / s{k}_outs.

    Position. pos_known is 1 when the record has a position, else 0: a pitcher always has one
    ("P"), a hitter only from games played, which exist from 2005, so for a hitter pos_known
    follows the DATE and says nothing about the man. pos_exact is 1 when the position comes
    from games played. grp_c / grp_if / grp_of say catcher, infielder or outfielder (all 0 for
    a pitcher, NaN when no position is on record); the pos_* flags say exactly which (NaN
    unless the position comes from games played).

    season_share is the share of the major-league season gone by on the date (NaN out of
    season): for a folded record it says how much of a season the s1_* line can cover.

    Left out on purpose: everything from `identity`, and current_due / todate_ok /
    todate_partial (they describe the source and the date, not the player).

    To rate an in-season record with a model fitted on league_state() records, call
    features(fold_current(state)): the to-date line then sits in s1_* with s1_to_date = 1. No
    league_state() record has s1_to_date = 1 or a season_share, so a model cannot LEARN what
    they mean: see fold_current()."""
    f = {
        "resolved": float(s.resolved), "stats_era": float(s.era == "stats"), "in_season": float(s.in_season),
        "age": _num(s.age), "season_age": _num(s.season_age),
        "is_pitcher": _NAN if s.role is None else float(s.role == "pitcher"),
        "bats_left": _NAN if s.bats is None else float(s.bats == "L"),
        "bats_switch": _NAN if s.bats is None else float(s.bats == "S"),
        "throws_left": _NAN if s.throws is None else float(s.throws == "L"),
        "drafted": {"drafted": 1.0, "not drafted": 0.0}.get(s.draft_status, _NAN),
        "draft_pick": _num(s.draft.pick if s.draft else None),
        "draft_round": _num(s.draft.round_num if s.draft else None),
        "draft_years_ago": _num(s.season - s.draft.year if s.draft else None),
        "draft_age": _num(s.draft.age if s.draft else None),
        "school_hs": _NAN if s.draft is None else float(s.draft.school_kind == "high school"),
        "school_jc": _NAN if s.draft is None else float(s.draft.school_kind == "junior college"),
        "school_4yr": _NAN if s.draft is None else float(s.draft.school_kind == "four-year college"),
        "times_drafted": float(s.times_drafted),
        "pro_seasons": _num(s.pro_seasons), "seasons_played": float(s.seasons_played),
        "last_played_ago": _num(None if s.last_played is None else s.season - s.last_played),
        "career_top_rank": _num(LEVEL_RANK.get(s.career_top_level)),
        "season_share": _num(s.season_share),
        "n_lines": float(len(s.lines)),
    }
    group = POS_GROUP.get(s.position)
    exact = s.position_source == "fielding"
    f["pos_known"] = float(s.position is not None)
    f["pos_exact"] = float(exact)
    for g in ("C", "IF", "OF"):                         # known for every player with a position (a pitcher: all 0)
        f[f"grp_{g.lower()}"] = _NAN if s.position is None else float(group == g)
    for flag in sorted(set(_POS_EXACT.values())):       # known only when the position comes from games played
        f[flag] = float(_POS_EXACT.get(s.position) == flag) if exact else _NAN
    by_ago = {x.seasons_ago: x for x in s.lines}
    f.update(_season_features("s0", s.current))
    for k in range(1, SEASONS_SHOWN + 1):
        f.update(_season_features(f"s{k}", by_ago.get(k)))
    return f


# ================================================================== a record in plain words
def _avg(x) -> str:
    return " --- " if x is None else f"{x:.3f}".lstrip("0") if x < 1 else f"{x:.3f}"


def _idx(x) -> str:
    return "--" if x is None else f"{x:.0f}"


def _pct(x) -> str:
    return "--" if x is None else f"{100 * x:.1f}%"


def _line_text(line: Line, pitcher: bool) -> str:
    """One level (or one whole season) as a line of text: the pitching line for a pitcher, the
    hitting line for a hitter, and a short note when he has a little of the other."""
    where = f"{line.level_name:<15}"
    if pitcher:
        ip = f"{line.outs // 3}.{line.outs % 3}"
        text = (f"{where} {line.pg:>3} G {line.gs:>3} GS {ip:>6} IP  {line.ph:>3} H {line.r:>3} R {line.er:>3} ER "
                f"{line.pbb:>3} BB {line.pso:>3} SO {line.phr:>2} HR | RA9 {_fmt2(line.ra9)}  ERA {_fmt2(line.era)} | "
                f"run index {_idx(line.ra_index)} (earned {_idx(line.era_index)})  "
                f"SO {_pct(line.pk_pct)} (index {_idx(line.pk_index)})  BB {_pct(line.pbb_pct)} (index {_idx(line.pbb_index)})")
        if line.pa:
            text += f" | also {line.pa} PA as a hitter"
    else:
        text = (f"{where} {line.g:>3} G {line.pa:>3} PA {line.ab:>3} AB {line.h:>3} H {line.d2:>2} 2B {line.d3:>2} 3B "
                f"{line.hr:>2} HR {line.bb:>3} BB {line.so:>3} SO {line.hbp:>2} HBP {line.sf:>2} SF {line.sb:>2} SB | "
                f"OBP {_avg(line.obp)} SLG {_avg(line.slg)} | OPS index {_idx(line.ops_index)}  "
                f"SO {_pct(line.k_pct)} (index {_idx(line.k_index)})  BB {_pct(line.bb_pct)} (index {_idx(line.bb_index)})")
        if line.outs:
            text += f" | also {line.outs // 3}.{line.outs % 3} IP as a pitcher"
    if not line.baseline:
        text += " | some of this has no league average to measure against"
    return text


def _fmt2(x) -> str:
    return "  -- " if x is None else f"{x:5.2f}"


def _season_text(x: SeasonLine, pitcher: bool) -> list:
    age = "age ?" if x.age is None else f"age {x.age}"
    head = f"{x.season} ({age})"
    if len(x.parts) <= 1:
        return [f"    {head:<14} {_line_text(x.parts[0] if x.parts else x.total, pitcher)}"]
    out = [f"    {head:<14} {_line_text(x.total, pitcher)}"]
    out += [f"    {'':<14} {_line_text(p, pitcher)}" for p in x.parts]
    return out


_HOW_TEXT = {
    "pid": "the transaction file gives his id (exact)",
    "register+affiliate": "by name in the register, confirmed by the clubs he played for",
    "register+draft": "by name in the register, confirmed by the club that drafted him",
    "affiliate": "by name among the players of the clubs' affiliates (the register could not settle it)",
    "draft": "by name in the draft lists of the club he left (the register could not settle it)",
    "register": "the only professional of that name in the register that year; NOT confirmed by anything else",
    "mlbam": "asked for by MLB id",
    "unresolved": "NOT IDENTIFIED",
}


INDEX_DIRECTION = {"ops_index": "higher is better", "bb_index": "higher is better", "k_index": "higher is worse",
                   "ra_index": "higher is better", "era_index": "higher is better", "pk_index": "higher is better",
                   "pbb_index": "higher is worse"}
"""Which way each index points FOR THE PLAYER (100 = his league's average)."""
INDEX_TIME = {"ops_index": "pa", "bb_index": "pa", "k_index": "pa", "ra_index": "outs", "era_index": "outs",
              "pk_index": "bf", "pbb_index": "bf"}
"""The playing time each index rests on (a field of the same Line)."""
_LEGEND = {
    False: "indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (PA) it "
           "rests on. OPS index and BB index: higher is better. SO index: higher is worse (he strikes out more)",
    True: "indexes: 100 = his league's average, not park-adjusted, each printed after the playing time (IP) it "
          "rests on. Run index, earned-run index and SO index: higher is better. BB index: higher is worse (he "
          "walks more batters)",
}


def index_reading(line: Line, name: str) -> tuple:
    """(value, playing time, unit of that playing time, which way it points) for one index of a
    line: the way a card or a rating should take an index, so that none travels without the
    playing time under it. E.g. index_reading(line, "ops_index") -> (112.0, 349, "pa", "higher is better")."""
    unit = INDEX_TIME[name]
    return getattr(line, name), getattr(line, unit), unit, INDEX_DIRECTION[name]


def describe(s: ProspectState) -> str:
    """A record written out in full, in plain words (for the report, the reveal, and for a
    human checking the layer). Ages are whole years. Every index is printed on the line of the
    playing time it rests on, and a legend says which way each one points."""
    when = f"in season {s.season}" if s.in_season else f"offseason before {s.season}"
    out = [f"{s.name} | {s.date.strftime('%d %b %Y')} ({when}) | {s.era} era"]
    out.append(f"  identity: {_HOW_TEXT.get(s.identity.how, s.identity.how)}"
               + (f" [MLB id {s.identity.mlbam}]" if s.identity.mlbam else "") + f". {s.identity.note}.")
    if not s.resolved:
        return "\n".join(out + ["  no record: he stays unknown."])
    age = "age unknown" if s.age is None and s.season_age is None else (
        f"age {s.age}" if s.age is not None else f"season age {s.season_age}")
    age += f" (in whole years; birth date from: {s.age_source})" if s.age_source else ""
    if s.age_conflict:
        age += f" [the MLB file's birth date differs by {s.age_conflict} years]"
    role = "role unknown" if s.role is None else s.role
    pos = "" if s.position in (None, "P") else f", {s.position}"
    if s.role == "hitter" and s.position is None:
        pos = ", position not on record"
    src = "" if s.role is None else f" (role from: {s.role_source}" + (
        f"; position from: games by position before the date" if s.position not in (None, "P") else "") + ")"
    hands = f"bats {s.bats or '?'}, throws {s.throws or '?'}"
    out.append(f"  {age} | {role}{pos}{src} | {hands}")
    if s.draft is not None:
        d = s.draft
        at = "" if d.age is None else f", aged {d.age}"
        again = "" if s.times_drafted < 2 else f" (drafted {s.times_drafted} times; this is the latest)"
        out.append(f"  draft: {d.year} June draft, round {d.round}, pick {d.pick} overall, out of a {d.school_kind}"
                   f"{at}{again}")
    elif s.draft_status == "not drafted":
        out.append("  draft: in no June draft list (signed as an amateur free agent)")
    elif s.draft_status == "not in the June lists":
        out.append("  draft: not in the June draft lists; he turned professional when January and secondary "
                   "drafts were still held, which the lists do not cover")
    else:
        out.append("  draft: unknown (no MLB id to look him up by)")
    pro = "first professional season unknown" if s.first_pro_season is None else (
        f"professional since {s.first_pro_season} (pro season number {s.pro_seasons})" if s.in_season else
        f"professional since {s.first_pro_season} ({s.pro_seasons} pro seasons behind him)")
    out.append(f"  experience: {pro}")
    if s.era != "stats":
        return "\n".join(out + [f"  {s.note}"])
    top = "none" if s.career_top_level is None else LEVEL_NAME[s.career_top_level]
    out.append(f"  minor-league record: {s.seasons_played} completed season(s) with a line on record; "
               f"highest level with real playing time: {top}")
    pitcher = s.role == "pitcher"
    if s.record_kind == "has not played yet":
        out.append(f"  {NOT_PLAYED_NOTE}")
    elif s.lines or (s.current is not None and s.current.games > 0):
        out.append(f"  {_LEGEND[pitcher]}")
    if s.current_due:
        if not s.todate_ok:
            out.append(f"  this season to date: NOT SHOWN: {s.todate_note}")
        else:
            base = "" if s.current.baseline_season is None else f", measured against his league's {s.current.baseline_season} averages"
            what = ("his season total with the club he is leaving" if s.season < FIRST_GAMELOG else
                    "games dated before this day with the clubs of the organisation he is leaving")
            out.append(f"  this season to date ({what}{base}):")
            if s.current.games == 0:
                out.append("    no games on record this season before the date")
            else:
                out += _season_text(s.current, pitcher)
            if s.todate_partial:
                out.append(f"    note: {s.todate_note}")
    if s.lines:
        out.append("  completed seasons:")
        for x in s.lines:
            out += _season_text(x, pitcher)
    elif s.record_kind != "has not played yet":
        out.append(f"  completed seasons: {s.note}")
    for g in s.gaps:
        out.append(f"  source hole that touches these seasons: {g}")
    return "\n".join(out)


def main() -> None:
    from . import prospects_report
    prospects_report.main()


if __name__ == "__main__":
    main()
