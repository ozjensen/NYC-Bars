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
               player_lines()  player_fielding()        (traded / Rule 5 players, by club)
               league_lines()  league_fielding()        (EVERY minor leaguer, by level)
               league_baselines()                       (computed from league_lines())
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
  * in the season of an in-season move, ONLY his lines with affiliates of the organisation
    he is leaving. The source has season totals per club, not per day; a line with the club
    he is leaving was necessarily compiled before he left. Lines that season with any other
    organisation are treated as the future and never read;
  * never: later seasons, and never the person file's debut date, last-played date,
    "active" flag, current age or uniform number (persons() does not even load them).

Not park-adjusted: every index below compares a player with his league that season, not
with his home park.

Run:  python -m pipeline.prospects      writes reports/prospects_data.md
"""
from __future__ import annotations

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
CACHE_VERSION = 1            # bump when a parser changes what it returns

# ------------------------------------------------------------------ constants (design choices, one place)
STATS_ERA_START = pd.Timestamp(1990, 11, 1)
"""Decisions on or after this day show minor-league season lines ("stats" era); earlier
decisions show age and pedigree only ("pedigree" era). It depends on the date and nothing
else. Why this day: see the coverage table in reports/prospects_data.md."""

FIRST_STATS, LAST_STATS = fp.FIRST_STATS, fp.LAST_STATS
FIRST_FIELDING = 2005        # the source has no fielding (position) rows before this season
SEASONS_SHOWN = 3            # completed seasons on a record, most recent first
DRAFT_LOOKBACK = 8           # identity: "drafted by this organisation in the previous N drafts"
DRAFT_KNOWN_FROM = (6, 15)   # a June draft counts as on record from 15 June of its year
REAL_PA = 50                 # "real playing time" at a level: plate appearances for a hitter ...
REAL_OUTS = 45               # ... outs (15 innings) for a pitcher
PITCHER_SHARE = 0.75         # he is a pitcher when outs recorded > 0.75 x plate appearances (as metric.py)
INDEX_CAP = 999.0            # a run-prevention index for a pitcher who allowed no runs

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
    s = (school or "").strip()
    if not s or s.lower() in ("no school", "none", "unknown"):
        return "unknown"
    if _JC.search(s):
        return "junior college"
    if _HS.search(s) and not _NOT_HS.search(s):
        return "high school"
    return "four-year college"


@functools.lru_cache(maxsize=None)
def draft_picks() -> pd.DataFrame:
    """One row per pick in MLB's draft lists, 1965-2020. The lists hold the regular June phase
    only (every pick carries the same phase code); the January drafts and the secondary
    phases held up to 1986 are not in them.

    Columns: year, phase, round (the list's label: "1", "C-A", ...), round_num (a number for
    sorting: supplemental rounds sit half a round after the round they follow), pick (overall),
    mlbam, name, nname (normalised), school, school_kind, kind_source ("class" when the list
    itself gives the school class, "marked elsewhere" when the same school name carries a
    junior-college class on another pick, else "name"), team_mlbam and team (the drafting
    club: MLB id and the Retrosheet code it had that year).

    There is no separate "position at the draft" in the lists: the position on a pick is the
    player's primary position, identical to persons().pos for every pick checked."""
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
                                 sch.get("name") or "", sch.get("schoolClass") or "", (k.get("team") or {}).get("id")))
        d = pd.DataFrame(rows, columns=["year", "phase", "round", "pick", "mlbam", "name", "school", "school_class",
                                        "team_mlbam"])
        d = d.sort_values(["year", "pick"]).reset_index(drop=True)
        num = pd.to_numeric(d["round"], errors="coerce")
        d["round_num"] = num.groupby(d.year).ffill().fillna(1.0) + np.where(num.isna(), 0.5, 0.0)
        d["nname"] = d.name.map(norm_name)
        by_class = d.school_class.map(_class_kind)
        marked_jc = set(d.school[by_class == "junior college"]) - {""}
        by_name = d.school.map(_name_kind)
        d["school_kind"] = by_class.where(by_class.notna(),
                                          by_name.where(~d.school.isin(marked_jc), "junior college"))
        d["kind_source"] = np.where(by_class.notna(), "class",
                                    np.where(d.school.isin(marked_jc) & (by_name != "junior college"),
                                             "marked elsewhere", "name"))
        d["team"] = [org_code(t, y) for t, y in zip(d.team_mlbam, d.year)]
        return d.drop(columns=["school_class"])

    return _cached("draft_picks", paths + _lahman_paths() + _team_paths(), build)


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
    parent's Retrosheet code that season)."""
    c = _club_rows()
    org = c.parent.where(c.parent != NO_ORG)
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


def _season_paths(groups: tuple) -> list:
    return [p for p in sorted((fp.MLBAM / "seasons").glob("*.json.gz")) if p.name.split("_")[0] in groups]


@functools.lru_cache(maxsize=None)
def league_lines() -> pd.DataFrame:
    """Season totals BY LEVEL for every minor leaguer, 1988-2019, from the whole-season files.

    One row per (mlbam, season, level, group): the source adds a player's clubs at one level
    together and names one league and one club for the row (n_clubs says how many he played
    for). Columns: mlbam, name, season, level, league, group, club, n_clubs, age, then the same
    counting stats as player_lines()."""
    paths = _need(_season_paths(("hitting", "pitching")), "The whole-season files are")

    def build():
        rows = []
        for p in paths:
            group = p.name.split("_")[0]
            for block in _json(p).get("stats", []):
                for s in block.get("splits", []):
                    lg = s["league"]["id"]
                    rows.append([int(s["player"]["id"]), s["player"].get("fullName") or "", _season_int(s["season"]),
                                 _level(s["sport"]["id"], lg), int(lg), group, (s.get("team") or {}).get("id"),
                                 s.get("numTeams") or 1, s["stat"].get("age")] + _stat_row(s["stat"], group))
        d = pd.DataFrame(rows, columns=["mlbam", "name", "season", "level", "league", "group", "club", "n_clubs",
                                        "age"] + STAT_COLS)
        d = d[d.mlbam > 0]
        return d.sort_values(["mlbam", "season", "group", "level"]).reset_index(drop=True)

    return _cached("league_lines", paths, build)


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
"""The transaction file gives a bare name only for a man who had not played in the majors when
the file was compiled (it runs to February 2022). So a name-only player cannot be a register
row whose first big-league season is this year or earlier. Identity work only."""


@dataclass(frozen=True)
class Identity:
    """Who a name in the transaction file was. `how` is the kind of evidence:

      pid                  the file gave his id: Lahman id -> Baseball-Reference id -> register -> MLB id (exact)
      register+affiliate   a man of that name in the register, and he played for an affiliate of the club
                           he left (that season or the one before) or of the club he joined (that season or the next)
      register+draft       a man of that name in the register, drafted by the club he left in the last eight drafts
      affiliate            the register could not settle it; exactly one man of that name played for those affiliates
      draft                the register could not settle it; exactly one man of that name was drafted by the club he left
      register             exactly one professional of that name that year, and nothing on record to check him against
                           (confirmed = False)
      unresolved           none of the above; `note` says why. He stays unknown: never guessed."""
    name: str
    mlbam: int | None
    how: str
    confirmed: bool
    register_key: str | None
    note: str
    n_candidates: int

    @property
    def resolved(self) -> bool:
        return self.how != "unresolved"


@functools.lru_cache(maxsize=None)
def _register_index() -> tuple:
    """(by Baseball-Reference id, by (first name, last name), by MLB id) -> row numbers of register()."""
    r = register()
    by_bbref, by_name, by_mlbam = {}, {}, {}
    cols = zip(r.index, r.bbref, r.mlbam, r.name_first, r.name_last, r.name_given, r.name_nick, r.pro_first)
    for i, bb, mid, first, last, given, nick, pro in cols:
        if isinstance(bb, str) and bb:
            by_bbref[bb] = i
        if not pd.isna(mid):
            by_mlbam[int(mid)] = i
        if pd.isna(pro):
            continue
        nl = norm_name(last)
        ng = norm_name(given).split(" ")[0] if given else ""
        for nf in {norm_name(first), norm_name(nick), ng}:
            if nf:
                by_name.setdefault((nf, nl), []).append(i)
    return by_bbref, by_name, by_mlbam


def _splits(name: str) -> list:
    """(first, last) readings of a name: "Juan De Paula" -> ("juan", "de paula")."""
    parts = norm_name(name).split(" ")
    return [(parts[0], " ".join(parts[1:]))] if len(parts) >= 2 else []


def register_candidates(name: str, year: int) -> list:
    """Row numbers of register() that could be a name-only minor leaguer in `year`: that name,
    a professional around that year (first season no later than the next, last season no
    earlier than the one before), and no big-league season through NAME_ONLY_HORIZON."""
    r = register()
    _, by_name, _ = _register_index()
    out = []
    for key in _splits(name):
        for i in by_name.get(key, []):
            first, last, mlb = r.pro_first.iat[i], r.pro_last.iat[i], r.mlb_first.iat[i]
            if first - 1 <= year <= last + 1 and not (mlb <= NAME_ONLY_HORIZON) and i not in out:
                out.append(i)
    return out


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
    """normalised name -> {mlbam} for everyone with a minor-league line, under each spelling the
    service has for him (full name; first + last; the name he goes by + last)."""
    out: dict = {}
    d = league_lines()[["mlbam", "name"]].drop_duplicates()
    for m, n in zip(d.mlbam, d.name):
        out.setdefault(norm_name(n), set()).add(int(m))
    have = set(d.mlbam)
    p = persons()
    p = p[p.mlbam.isin(have)]
    for m, first, last, use in zip(p.mlbam, p.name_first, p.name_last, p.name_use):
        for f in {first, use}:
            if f and last:
                out.setdefault(norm_name(f"{f} {last}"), set()).add(int(m))
    return out


@functools.lru_cache(maxsize=None)
def _draft_index() -> tuple:
    """(mlbam -> row numbers of draft_picks(), normalised name -> row numbers)."""
    d = draft_picks()
    by_id, by_name = {}, {}
    for i, m, n in zip(d.index, d.mlbam, d.nname):
        by_id.setdefault(int(m), []).append(i)
        by_name.setdefault(n, []).append(i)
    return by_id, by_name


def _draft_on_record(year: int, date: pd.Timestamp) -> bool:
    """Was the June draft of `year` already held and known on `date`?"""
    return pd.Timestamp(year, *DRAFT_KNOWN_FROM) <= date


def _windows(date: pd.Timestamp) -> tuple:
    """(seasons in which he would have played for the club he left, ... for the club he joined)."""
    at = calendar.locate(date)
    if at.in_season:
        return (at.season, at.season - 1), (at.season, at.season + 1)
    return (at.last_season, at.last_season - 1), (at.last_season + 1,)


def _drafted_by(mlbam: int, org, date: pd.Timestamp) -> bool:
    """Drafted by `org` in the last DRAFT_LOOKBACK drafts before the date, and not drafted again
    afterwards by anyone else (which would mean he did not sign the first time)."""
    d = draft_picks()
    rows = [i for i in _draft_index()[0].get(mlbam, []) if _draft_on_record(int(d.year.iat[i]), date)]
    if not rows:
        return False
    last = max(rows, key=lambda i: d.year.iat[i])
    return d.team_mlbam.iat[last] == org and d.year.iat[last] >= date.year - DRAFT_LOOKBACK


def _evidence(mlbam, date: pd.Timestamp, from_org, to_org) -> tuple:
    """("yes" | "no" | "unknown", what was found) for one man against the two clubs of a move."""
    if mlbam is None:
        return "unknown", ""
    played = _played_index().get(int(mlbam), set())
    from_seasons, to_seasons = _windows(date)
    if from_org is not None and any((s, from_org) in played for s in from_seasons):
        return "yes", "played for an affiliate of the club he left"
    if to_org is not None and any((s, to_org) in played for s in to_seasons):
        return "yes", "played for an affiliate of the club he joined"
    window = set(from_seasons) | set(to_seasons)
    if any(s in window and org is not None for s, org in played):
        return "no", "played those seasons for another organisation"
    if from_org is not None and _drafted_by(int(mlbam), from_org, date):
        return "yes", "drafted by the club he left"
    return "unknown", ""


def _on_affiliates(name: str, date: pd.Timestamp, from_org, to_org) -> set:
    """MLB ids of men of that name who played for the right affiliates in the right seasons."""
    played = _played_index()
    from_seasons, to_seasons = _windows(date)
    r = register()
    by_mlbam = _register_index()[2]
    out = set()
    for m in _roster_names().get(norm_name(name), ()):
        i = by_mlbam.get(m)
        if i is not None and r.mlb_first.iat[i] <= NAME_ONLY_HORIZON:
            continue                                   # a big leaguer would have been given by id, not by name
        seen = played.get(m, set())
        if (from_org is not None and any((s, from_org) in seen for s in from_seasons)) or \
                (to_org is not None and any((s, to_org) in seen for s in to_seasons)):
            out.add(m)
    return out


def _in_draft_lists(name: str, date: pd.Timestamp, from_org) -> set:
    """MLB ids of men of that name whose most recent draft, in the last DRAFT_LOOKBACK, was by `from_org`."""
    if from_org is None:
        return set()
    d = draft_picks()
    ids = {int(d.mlbam.iat[i]) for i in _draft_index()[1].get(norm_name(name), [])}
    r = register()
    by_mlbam = _register_index()[2]
    out = set()
    for m in ids:
        i = by_mlbam.get(m)
        if i is not None and r.mlb_first.iat[i] <= NAME_ONLY_HORIZON:
            continue
        if _drafted_by(m, from_org, date):
            out.add(m)
    return out


def resolve(name: str, pid, date: pd.Timestamp, from_team: str, to_team: str | None = None) -> Identity:
    """Who was this minor leaguer? See Identity for the kinds of evidence. Never guesses: when
    the evidence does not single out one man, the answer is "unresolved" with the reason."""
    date = pd.Timestamp(date)
    r = register()
    by_bbref, _, by_mlbam = _register_index()
    if pid:
        people = sources.people()
        bb = dict(zip(people.pid, people.bbref_id)).get(pid)
        i = by_bbref.get(bb) if isinstance(bb, str) else None
        if i is None or pd.isna(r.mlbam.iat[i]):
            return Identity(name, None, "unresolved", False, None if i is None else r.key.iat[i],
                            "the register has no MLB id for this Baseball-Reference id", 0 if i is None else 1)
        return Identity(name, int(r.mlbam.iat[i]), "pid", True, r.key.iat[i], "id given by the transaction file", 1)

    from_org, to_org = org_id(from_team), (org_id(to_team) if to_team else None)
    cands = register_candidates(name, date.year)
    verdicts = {}
    for i in cands:
        m = None if pd.isna(r.mlbam.iat[i]) else int(r.mlbam.iat[i])
        verdicts[i] = _evidence(m, date, from_org, to_org)
    yes = [i for i in cands if verdicts[i][0] == "yes"]
    if len(yes) == 1:
        i = yes[0]
        how = "register+draft" if verdicts[i][1].startswith("drafted") else "register+affiliate"
        return Identity(name, int(r.mlbam.iat[i]), how, True, r.key.iat[i], verdicts[i][1], len(cands))
    if len(yes) > 1:
        return Identity(name, None, "unresolved", False, None,
                        f"{len(yes)} men of that name are tied to the club", len(cands))

    found = _on_affiliates(name, date, from_org, to_org)
    if len(found) > 1:
        return Identity(name, None, "unresolved", False, None,
                        f"{len(found)} men of that name played for the clubs' affiliates", len(cands))
    if len(found) == 1:
        m = found.pop()
        i = by_mlbam.get(m)
        return Identity(name, m, "affiliate", True, None if i is None else r.key.iat[i],
                        "the only man of that name on the clubs' affiliates", len(cands))

    picks = _in_draft_lists(name, date, from_org)
    if len(picks) > 1:
        return Identity(name, None, "unresolved", False, None,
                        f"{len(picks)} men of that name were drafted by the club", len(cands))
    if len(picks) == 1:
        m = picks.pop()
        i = by_mlbam.get(m)
        key = None if i is None else r.key.iat[i]
        if key is None and len(cands) == 1 and pd.isna(r.mlbam.iat[cands[0]]):
            key = r.key.iat[cands[0]]            # the register's one man of that name, who has no MLB id there
        return Identity(name, m, "draft", True, key, "the only man of that name drafted by the club he left",
                        len(cands))

    if len(cands) == 1:
        i = cands[0]
        if verdicts[i][0] == "no":
            return Identity(name, None, "unresolved", False, None,
                            "the one man of that name in the register played those seasons for another organisation", 1)
        m = None if pd.isna(r.mlbam.iat[i]) else int(r.mlbam.iat[i])
        return Identity(name, m, "register", False, r.key.iat[i],
                        "the only professional of that name that year; nothing on record to check him against", 1)
    if not cands:
        return Identity(name, None, "unresolved", False, None,
                        "no professional of that name in the register, on the clubs' affiliates or in the club's draft lists", 0)
    return Identity(name, None, "unresolved", False, None,
                    f"{len(cands)} men of that name in the register and nothing ties one of them to the club", len(cands))


@functools.lru_cache(maxsize=None)
def universe() -> pd.DataFrame:
    """Every minor leaguer the game can ask about, with who he was: name, pid, date, from_team,
    to_team, why, kind ("trade" | "rule 5"), then the Identity fields (mlbam, how, confirmed,
    register_key, note, n_candidates)."""
    rows = []
    for u in fp.universe():
        ident = resolve(u["name"], u["pid"], u["date"], u["from_team"], u["to_team"])
        rows.append({**u, "kind": "rule 5" if u["why"].startswith("rule 5") else "trade",
                     "mlbam": ident.mlbam, "how": ident.how, "confirmed": ident.confirmed,
                     "register_key": ident.register_key, "note": ident.note, "n_candidates": ident.n_candidates})
    return pd.DataFrame(rows)


def found_ids() -> list:
    """MLB ids of the universe's identified players (so that pipeline/fetch_prospects.py can
    fetch the one-player files of men found on an affiliate or in a draft list)."""
    u = universe()
    return sorted(int(m) for m in u.mlbam.dropna().unique())
