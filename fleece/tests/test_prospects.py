"""The prospect data layer (pipeline/prospects.py): the dated record of a minor leaguer.

Five groups of checks.

1. PARSING. Small made-up files in the shape MLB's service returns are parsed and compared
   with what was put in: level codes, the Mexican League's half-seasons, multi-club total rows,
   game-by-game files, and the permitted fields of a person record. Needs no downloaded data.

2. THE TABLES. Each loader returns the columns its docstring promises, keyed as promised. The
   person table holds NONE of the later facts (debut date, last-played date, "active", ...),
   although the raw files do. The holes the module says the source has are really there.
   A league's own combined line scores exactly 100 on every index.

3. WHO IS WHO. Identity cases that can be checked by eye against the transaction file, the
   register and the club lists; a name that cannot be settled stays unknown.

4. THE RECORD. Hand-checkable records; this season to date holds the games dated before the
   day and no other (checked against the raw game-by-game files, including the two men an
   independent reviewer caught playing on for the club they had "left"); before 2005, where no
   game is dated, nobody gets a to-date line; a hitter's position never comes from the
   whole-career label; the two routes to a record (by club for a traded player, by league for
   everybody) agree.

5. THE TIME MACHINE. For a fixed sample of minor leaguers and dates across thirty years
   (winter and mid-season, both eras, both ways of being identified), a second copy of the
   data is built in which everything dated after the decision is destroyed, and each record is
   built again inside it. It must come out IDENTICAL, field for field.

   What the wrecked copy destroys:
     * season lines and games by position of later seasons: deleted, in the one-player tables
       and in the every-minor-leaguer tables (so later league averages are gone too);
     * every season total of the season in progress, with any club: half deleted, half
       overwritten with nonsense (a total carries no dates);
     * every dated game played ON OR AFTER the decision day, hitting, pitching and fielding:
       half deleted, half overwritten with nonsense;
     * for an in-season decision, the league's own totals for that season (they were not
       known on the day): deleted;
     * club lists of later seasons and draft lists not yet held on the day: deleted;
     * the register's later facts: last professional season and big-league seasons are
       removed from the table altogether, and a first professional season that still lay
       ahead on the day is replaced with a different later year;
     * the person file's position label: every label other than "pitcher" is replaced with
       another one at random (a record may read only whether the label says pitcher);
     * the transaction file: replaced with something that fails when it is opened (building
       a record reads no transaction at all);
     * and games that never happened are PLANTED: for every man with dated games that season,
       one on the decision day itself and one three days later, for the club of his last real
       game before the day, with absurd numbers, and at catcher in the games by position.
   What is left intact, and why (the documented exceptions):
     * who the man is. Identification may use later seasons (which organisation did this
       name play for after the move); it is done before the wrecking and handed in, and so
       are the links between a draft pick filed under an id of its own and its player;
     * whether the person file calls a man a pitcher: read only for a man with no playing
       time on record before the date;
     * the season calendar.

   With prospects.UNDATED_TODATE switched on (the owner's call, off by default) a decision
   during a season before 2005 shows a man's season total with the club he is leaving. That
   mode has its own smaller time machine below, which keeps those totals, and keeps the
   transaction file only up to the day (a record never reads a later trade row).

The whole file runs in about a minute. Set FLEECED_LEAK_FULL=1 to put every identified
minor leaguer of the stats era through the time machine (about half an hour).
"""
import dataclasses
import gzip
import json
import math
import os
import random

import numpy as np
import pandas as pd
import pytest

from pipeline import fetch_prospects as fp
from pipeline import prospects as P
from pipeline import seasons as calendar
from pipeline import sources

T = pd.Timestamp
FULL = os.environ.get("FLEECED_LEAK_FULL") == "1"
HAVE_DATA = (fp.LEAGUE_INDEX.exists() and any(fp.CHADWICK.glob("people-*.csv"))
             and (fp.MLBAM / "people" / "669256_hitting.json").exists()
             and fp.gamelog_file(669256, 2019, "hitting").exists())
needs_data = pytest.mark.skipif(not HAVE_DATA, reason="prospect sources not downloaded (python -m pipeline.fetch_prospects)")


def _clear():
    """Forget everything pipeline/prospects.py has worked out, so it is worked out again from
    whatever the loaders return now."""
    for attr in list(vars(P).values()):
        clear = getattr(attr, "cache_clear", None)
        if callable(clear):
            clear()


# ====================================================================== 1. parsing
def test_level_codes():
    assert P._level(11, 117) == P.TRIPLE_A
    assert P._level(13, 123) == P.HIGH_A
    assert P._level(11, P.LEAGUE_MEXICAN) == P.MEXICAN            # filed under Triple-A by the source, but independent
    assert P._level(16, 130) == P.FOREIGN_ROOKIE                  # Dominican Summer League
    assert P._level(16, 134) == P.FOREIGN_ROOKIE                  # Venezuelan Summer League
    assert P._level(fp.ROOKIE_ADVANCED, 120) == P.ROOKIE          # the 2019 "Rookie Advanced" code
    assert P.MEXICAN not in P.LEVEL_RANK                          # off the ladder
    assert P.LEVEL_RANK[P.TRIPLE_A] > P.LEVEL_RANK[P.DOUBLE_A] > P.LEVEL_RANK[P.HIGH_A] > P.LEVEL_RANK[P.SINGLE_A] \
        > P.LEVEL_RANK[P.SHORT_A] > P.LEVEL_RANK[P.ROOKIE] > P.LEVEL_RANK[P.FOREIGN_ROOKIE]


def test_season_labels():
    assert P._season_int("2017") == 2017
    assert P._season_int("2018.1") == 2018 and P._season_int("2018.2") == 2018     # Mexican League half-seasons
    assert P._season_int(1999) == 1999


def test_stat_row_takes_each_number_from_its_own_field():
    hit = {"gamesPlayed": 10, "plateAppearances": 41, "atBats": 36, "hits": 9, "doubles": 2, "triples": 1, "homeRuns": 3,
           "baseOnBalls": 4, "strikeOuts": 8, "hitByPitch": 1, "sacFlies": 0, "stolenBases": 5, "runs": 99, "outs": 99}
    row = dict(zip(P.STAT_COLS, P._stat_row(hit, "hitting")))
    assert (row["g"], row["pa"], row["ab"], row["h"], row["d2"], row["d3"], row["hr"]) == (10, 41, 36, 9, 2, 1, 3)
    assert (row["bb"], row["so"], row["hbp"], row["sf"], row["sb"]) == (4, 8, 1, 0, 5)
    assert (row["outs"], row["r"], row["er"], row["bf"], row["gs"]) == (0, 0, 0, 0, 0)   # not a hitter's numbers
    pit = {"gamesPlayed": 7, "gamesStarted": 6, "outs": 100, "hits": 30, "runs": 15, "earnedRuns": 12, "baseOnBalls": 11,
           "strikeOuts": 40, "homeRuns": 2, "battersFaced": 140, "atBats": 99}
    row = dict(zip(P.STAT_COLS, P._stat_row(pit, "pitching")))
    assert (row["g"], row["gs"], row["outs"], row["h"], row["r"], row["er"]) == (7, 6, 100, 30, 15, 12)
    assert (row["bb"], row["so"], row["hr"], row["bf"]) == (11, 40, 2, 140)
    assert (row["pa"], row["ab"], row["sb"]) == (0, 0, 0)
    assert all(v == 0 for v in P._stat_row({}, "hitting"))                         # a missing number is 0, not an error


class _Spy(dict):
    """A person record that remembers which of its fields were looked at."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.read = set()

    def get(self, key, default=None):
        self.read.add(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.read.add(key)
        return super().__getitem__(key)


_PERSON = {"id": 900001, "fullName": "Test Player", "firstName": "Test", "lastName": "Player", "useName": "Tess",
           "birthDate": "1990-05-06", "batSide": {"code": "L"}, "pitchHand": {"code": "R"},
           "primaryPosition": {"abbreviation": "SS"},
           # later facts: must never be read
           "mlbDebutDate": "2012-09-01", "lastPlayedDate": "2019-09-29", "active": True, "currentAge": 36,
           "primaryNumber": "7", "deathDate": "2030-01-01", "draftYear": 2008, "height": "6' 1\"", "weight": 200,
           "isVerified": True, "nickName": "Champ"}


def test_person_record_reads_only_the_permitted_fields():
    assert not set(P.PERSON_FIELDS) & set(P.PERSON_FORBIDDEN)
    spy = _Spy(_PERSON)
    row = P._person_row(spy)
    assert spy.read <= set(P.PERSON_FIELDS), f"read a field that is not permitted: {spy.read - set(P.PERSON_FIELDS)}"
    assert not spy.read & set(P.PERSON_FORBIDDEN)
    assert row == (900001, "Test Player", "Test", "Player", "Tess", "1990-05-06", "L", "R", "SS")
    assert len(row) == len(P._PERSON_COLS)


def _split(season, team, league, sport, stat, **extra):
    s = {"season": str(season), "league": {"id": league}, "sport": {"id": sport}, "stat": stat}
    if team is not None:
        s["team"] = {"id": team}
    s.update(extra)
    return s


@pytest.fixture()
def tiny_source(tmp_path, monkeypatch):
    """A made-up copy of the one-player files for player 900001, in the service's own shape."""
    people = tmp_path / "people"
    people.mkdir()
    h = lambda g, pa: {"gamesPlayed": g, "plateAppearances": pa, "atBats": pa - 2, "hits": g, "baseOnBalls": 2, "age": 20}
    hitting = {"stats": [{"splits": [
        _split(2010, 500, 110, 13, h(10, 40)),
        _split(2010, 501, 110, 13, h(20, 80)),
        _split(2010, None, 110, 13, h(30, 120), numTeams=2),          # the source's own two-club total: must be dropped
        _split("2018.1", 600, P.LEAGUE_MEXICAN, 11, h(5, 20)),        # two half-seasons of one club ...
        _split("2018.2", 600, P.LEAGUE_MEXICAN, 11, h(7, 28)),        # ... are one 2018 line
        _split(2011, 700, 130, 16, h(3, 9)),
    ]}]}
    pitching = {"stats": [{"splits": [
        _split(2010, 500, 110, 13, {"gamesPlayed": 1, "outs": 3, "runs": 2, "earnedRuns": 1, "battersFaced": 6}),
    ]}]}
    fielding = {"stats": [{"splits": [
        _split(2010, 500, 110, 13, {"games": 8}, position={"abbreviation": "SS"}),
        _split(2010, 500, 110, 13, {"games": 2}, position={"abbreviation": "2B"}),
        _split(2010, 501, 110, 13, {"gamesPlayed": 19, "position": {"abbreviation": "SS"}}),
        _split(2010, None, 110, 13, {"games": 27}, position={"abbreviation": "SS"}),      # a total row: dropped
    ]}]}
    (people / "900001_hitting.json").write_text(json.dumps(hitting), encoding="utf-8")
    (people / "900001_pitching.json").write_text(json.dumps(pitching), encoding="utf-8")
    (people / "900001_fielding.json").write_text(json.dumps(fielding), encoding="utf-8")
    (people / "900001_person.json").write_text(json.dumps({"people": [_PERSON]}), encoding="utf-8")
    monkeypatch.setattr(fp, "MLBAM", tmp_path)
    monkeypatch.setattr(P, "CACHE", tmp_path / "cache")
    return tmp_path


def test_one_player_files_are_parsed_as_written(tiny_source):
    d = P.player_lines.__wrapped__()
    assert list(d.columns) == ["mlbam", "season", "club", "level", "league", "group", "age"] + P.STAT_COLS
    assert not d.duplicated(["mlbam", "season", "club", "level", "league", "group"]).any()
    hit = d[d.group == "hitting"].set_index(["season", "club"])
    assert sorted(hit.index) == [(2010, 500), (2010, 501), (2011, 700), (2018, 600)]       # no total row
    assert (hit.loc[(2010, 500), "g"], hit.loc[(2010, 500), "pa"]) == (10, 40)
    assert (hit.loc[(2010, 501), "g"], hit.loc[(2010, 501), "pa"]) == (20, 80)
    assert (hit.loc[(2018, 600), "g"], hit.loc[(2018, 600), "pa"]) == (12, 48)             # 5 + 7, 20 + 28
    assert hit.loc[(2018, 600), "level"] == P.MEXICAN
    assert hit.loc[(2011, 700), "level"] == P.FOREIGN_ROOKIE
    pit = d[d.group == "pitching"].iloc[0]
    assert (pit.club, pit.outs, pit.r, pit.er, pit.bf, pit.pa) == (500, 3, 2, 1, 6, 0)

    f = P.player_fielding.__wrapped__()
    got = {(r.club, r.pos): r.g for r in f.itertuples()}
    assert got == {(500, "SS"): 8, (500, "2B"): 2, (501, "SS"): 19}

    p = P.persons.__wrapped__()
    assert list(p.columns) == P._PERSON_COLS
    row = p.iloc[0]
    assert (row.mlbam, row["name"], row.name_use, row.bats, row.throws, row.pos) == (900001, "Test Player", "Tess", "L", "R", "SS")
    assert row.birth_date == T(1990, 5, 6)
    flat = " ".join(str(v) for v in row.tolist())
    assert "2012" not in flat and "2019" not in flat and "Champ" not in flat              # no debut, no last game


def _game(day, team, stat, league=110, sport=13, **extra):
    s = {"season": "2010", "date": day, "gameType": "R", "team": {"id": team}, "league": {"id": league},
         "sport": {"id": sport}, "stat": stat}
    s.update(extra)
    return s


def test_game_by_game_files_are_parsed_as_written(tmp_path):
    h = lambda pa: {"gamesPlayed": 1, "plateAppearances": pa, "atBats": pa, "hits": 1}
    hitting = {"stats": [{"splits": [
        _game("2010-05-01", 500, h(4)),
        _game("2010-05-02", 500, h(3)), _game("2010-05-02", 500, h(5)),          # a doubleheader: one row, two games
        _game("2010-06-10", 501, h(2)),
        _game(None, 501, h(9)),                                                  # no date: cannot be placed, dropped
        _game("2010-09-20", 501, h(1), gameType="F"),                            # a play-off game keeps its code
    ]}]}
    pitching = {"stats": [{"splits": [_game("2010-05-01", 500, {"gamesPlayed": 1, "outs": 3, "battersFaced": 5})]}]}
    fielding = {"stats": [{"splits": [
        _game("2010-05-01", 500, {"games": 1}, position={"abbreviation": "SS"}),
        _game("2010-05-02", 500, {"games": 1, "position": {"abbreviation": "2B"}}),
        _game("2010-05-02", 500, {"games": 1}, position={"abbreviation": "2B"}),
        _game("2010-06-10", 501, {"games": 1}),                                  # no position: dropped
    ]}]}
    paths = []
    for group, doc in (("hitting", hitting), ("pitching", pitching), ("fielding", fielding)):
        path = tmp_path / f"900001_2010_{group}.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        paths.append(path)
    empty = tmp_path / "900002_1998_hitting.json"
    empty.write_text(json.dumps({"stats": []}), encoding="utf-8")
    t = P._gamelog_tables(paths + [empty])
    f = {(r.mlbam, r.season, r.group): r.games for r in t["files"].itertuples()}
    assert f == {(900001, 2010, "hitting"): 6, (900001, 2010, "pitching"): 1, (900001, 2010, "fielding"): 4,
                 (900002, 1998, "hitting"): 0}                                   # an empty file is still a file
    d = t["lines"]
    assert list(d.columns) == P._GAME_KEY + P.STAT_COLS and str(d.date.dtype).startswith("datetime64")
    hit = d[d.group == "hitting"].set_index(["date", "club"])
    assert len(hit) == 4
    assert (hit.loc[(T("2010-05-02"), 500), "g"], hit.loc[(T("2010-05-02"), 500), "pa"]) == (2, 8)
    assert hit.loc[(T("2010-09-20"), 501), "game_type"] == "F" and set(hit.game_type) == {"R", "F"}
    pit = d[d.group == "pitching"].iloc[0]
    assert (pit.date, pit.outs, pit.bf, pit.pa) == (T("2010-05-01"), 3, 5, 0)
    g = {(str(r.date.date()), r.pos): r.g for r in t["fielding"].itertuples()}
    assert g == {("2010-05-01", "SS"): 1, ("2010-05-02", "2B"): 2}


def test_only_games_before_the_day_are_added_up():
    """The one door a game comes through: _GameRows.before(). Three games for one club, one for
    another; asked on the day of the third game."""
    cols = {c: 0.0 for c in P._COLS}
    rows = []
    for day, club, pa in (("2010-05-01", 500, 4), ("2010-05-02", 500, 5), ("2010-05-03", 500, 6), ("2010-05-02", 501, 3)):
        rows.append({**cols, "mlbam": 7, "date": T(day), "season": 2010, "level": 13, "league": 110, "club": club,
                     "n_clubs": 1, "h_g": 1, "h_pa": pa, "club_listed": True,
                     "org": 30.0 if club == 500 else float("nan")})
    table = pd.DataFrame(rows).sort_values(["mlbam", "season", "level", "league", "club", "date"]).reset_index(drop=True)
    games = P._GameRows(table)
    got = games.before(7, 2010, T("2010-05-03"))
    by_club = {int(r[P._C["club"]]): (r[P._C["h_g"]], r[P._C["h_pa"]], r[P._C["n_clubs"]]) for r in got}
    assert by_club == {500: (2, 9, 1), 501: (1, 3, 1)}                           # the game ON the day is not counted
    assert games.before(7, 2010, T("2010-05-01")).shape == (0, len(P._COLS))     # the morning of his first game
    assert games.before(7, 2010, T("2010-12-31"))[:, P._C["h_pa"]].sum() == 18
    assert games.before(7, 2011, T("2011-12-31")).shape[0] == 0 and games.before(8, 2010, T("2010-12-31")).shape[0] == 0
    # asked for one organisation's clubs: club 501 (no parent in the lists) is left out, and counted as "elsewhere"
    only = games.before(7, 2010, T("2010-05-03"), 30)
    assert [(int(r[P._C["club"]]), r[P._C["h_pa"]]) for r in only] == [(500, 9)]
    assert games.elsewhere(7, 2010, T("2010-05-03"), 30) == 1 and games.elsewhere(7, 2010, T("2010-05-02"), 30) == 0
    assert games.before(7, 2010, T("2010-12-31"), 31).shape[0] == 0 and games.elsewhere(7, 2010, T("2010-12-31"), 31) == 4


def test_season_files_are_parsed_as_written(tmp_path):
    stat = {"gamesPlayed": 50, "plateAppearances": 200, "atBats": 180, "hits": 50, "age": 22}
    doc = {"stats": [{"splits": [
        {"season": "2010", "player": {"id": 11, "fullName": "A One"}, "league": {"id": 110}, "sport": {"id": 13},
         "team": {"id": 500}, "numTeams": 2, "stat": stat},
        {"season": "2010", "player": {"id": 12, "fullName": "B Two"}, "league": {"id": 130}, "sport": {"id": 16},
         "stat": stat},
        {"season": "2010", "player": {"id": 0, "fullName": "Nobody"}, "league": {"id": 110}, "sport": {"id": 13},
         "stat": stat},
    ]}]}
    path = tmp_path / "hitting_13_110_2010.json.gz"
    path.write_bytes(gzip.compress(json.dumps(doc).encode()))
    d = P._season_rows([path])
    assert list(d.columns) == P._SEASON_COLS + P.STAT_COLS
    assert list(d.mlbam) == [11, 12]                               # the row without a player id is dropped
    a, b = d.iloc[0], d.iloc[1]
    assert (a.group, a.season, a.level, a.league, a.club, a.n_clubs, a.g, a.pa, a.age) == ("hitting", 2010, 13, 110, 500, 2, 50, 200, 22)
    assert b.level == P.FOREIGN_ROOKIE and b.n_clubs == 1 and pd.isna(b.club)


def test_the_cache_is_safe_to_delete(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "CACHE", tmp_path / "cache")
    raw = tmp_path / "raw.txt"
    raw.write_text("one", encoding="utf-8")
    calls = []

    def build():
        calls.append(1)
        return pd.DataFrame({"x": [len(calls)]})

    assert P._cached("t", [raw], build).x[0] == 1
    assert P._cached("t", [raw], build).x[0] == 1 and len(calls) == 1          # second time: read back, not rebuilt
    (tmp_path / "cache" / "t.pkl").unlink()
    assert P._cached("t", [raw], build).x[0] == 2                              # deleted: simply parsed again
    (tmp_path / "cache" / "t.pkl").write_bytes(b"not a pickle")
    assert P._cached("t", [raw], build).x[0] == 3                              # damaged: parsed again
    raw.write_text("one two", encoding="utf-8")
    assert P._cached("t", [raw], build).x[0] == 4                              # the raw file changed: parsed again


def test_school_kind_from_name_and_age():
    assert P.school_kind("Lakewood HS (Lakewood, CA)") == ("high school", "name")
    assert P.school_kind("Miami-Dade CC") == ("junior college", "name")
    assert P.school_kind("Stanford University")[0] == "four-year college"
    assert P.school_kind("United States Naval Academy")[0] == "four-year college"          # "academy", but not a school
    assert P.school_kind("")[0] == "unknown"
    # a name that says nothing, and an age that does
    assert P.school_kind("Stanford University", age=18.1) == ("high school", "age")
    assert P.school_kind("Stanford University", age=19.8) == ("junior college", "age")
    assert P.school_kind("Stanford University", age=21.3)[0] == "four-year college"
    assert P.school_kind("Lakewood HS", age=21.3)[0] == "high school"                      # the name wins when it speaks
    assert P.school_kind("Seminole State", marked_jc=frozenset({"Seminole State"})) == ("junior college", "marked elsewhere")
    assert P._class_kind("HS SR") == "high school" and P._class_kind("") is None


def test_names_are_matched_without_accents_case_or_punctuation():
    assert P.name_key("B.J. LaMura") == P.name_key("B. J. Lamura")
    assert P.name_key("Chih Hsien Chiang") == P.name_key("Chih-Hsien Chiang")
    assert P.name_key("José Rodríguez") == P.name_key("Jose Rodriguez")
    assert P.clean_name("RodrÃ­guez") == "Rodríguez"                         # UTF-8 read as Latin-1, undone
    assert P.clean_name("Smith") == "Smith"
    assert P.name_key("John Smith") != P.name_key("Jon Smith")


def test_the_era_depends_on_the_date_and_nothing_else():
    assert P.STATS_ERA_START == T(1990, 11, 1)
    assert P.era_of(T(1990, 10, 31)) == "pedigree"
    assert P.era_of(T(1990, 11, 1)) == "stats"
    assert P.era_of(T(1969, 4, 1)) == "pedigree" and P.era_of(T(2020, 12, 31)) == "stats"


def test_a_draft_is_on_record_from_mid_june_of_its_year():
    assert not P._draft_on_record(2015, T(2015, 6, 14))
    assert P._draft_on_record(2015, T(2015, 6, 15))
    assert P._draft_on_record(2015, T(2019, 1, 1)) and not P._draft_on_record(2015, T(2014, 12, 31))


# ====================================================================== 2. the tables
@needs_data
def test_person_table_holds_no_later_fact():
    p = P.persons()
    assert list(p.columns) == P._PERSON_COLS
    banned = {x.lower() for x in P.PERSON_FORBIDDEN} | {"debut", "mlb_debut", "last_played", "active", "current_age",
                                                         "number", "death_date", "draft_year", "final_game"}
    assert not {c.lower() for c in p.columns} & banned
    assert p.mlbam.is_unique
    assert set(p.bats.dropna()) <= {"L", "R", "S"} and set(p.throws.dropna()) <= {"L", "R", "S"}


@needs_data
def test_the_raw_person_files_do_hold_later_facts():
    """So the test above means something: the facts are in the download and are left there."""
    raw = json.loads((fp.MLBAM / "people" / "669256_person.json").read_text(encoding="utf-8"))["people"][0]
    assert {"mlbDebutDate", "active", "currentAge"} <= set(raw)
    assert set(raw) & set(P.PERSON_FORBIDDEN)


@needs_data
def test_tables_are_keyed_as_documented():
    ll = P.league_lines()
    assert not ll.duplicated(["mlbam", "season", "level", "league", "group"]).any()
    assert set(ll.group) == {"hitting", "pitching"}
    assert set(ll.level) <= set(P.LEVEL_NAME)
    assert ll.season.min() == P.FIRST_STATS == 1988 and ll.season.max() == P.LAST_STATS == 2019
    assert (ll[P.STAT_COLS] >= 0).all().all()
    pl = P.player_lines()
    assert not pl.duplicated(["mlbam", "season", "club", "level", "league", "group"]).any()
    assert set(pl.level) <= set(P.LEVEL_NAME)
    pf = P.player_fielding()
    assert not pf.duplicated(["mlbam", "season", "club", "level", "league", "pos"]).any()
    d = P.draft_picks()
    assert d.year.min() == 1965 and d.year.max() == 2020
    assert set(d.school_kind) <= {"high school", "junior college", "four-year college", "unknown"}
    assert list(d.index) == list(range(len(d))) and d.year.is_monotonic_increasing      # row number = position, in year order
    assert d.age.dropna().between(15, 30).mean() > 0.999


@needs_data
def test_the_holes_the_module_names_are_really_holes():
    ll, aff = P.league_lines(), P.affiliates()
    assert (ll.season < 1988).sum() == 0 and (ll.season == 2020).sum() == 0
    assert set(ll.level[ll.season == 1989]) == {P.TRIPLE_A, P.DOUBLE_A, P.HIGH_A, P.SINGLE_A}      # no short-season, no Rookie
    name = aff.drop_duplicates("league").set_index("league").league_name
    for hole_year, words in ((1992, ("Carolina League", "Florida State League")), (1989, ("South Atlantic League",))):
        for w in words:
            ids = [int(i) for i, n in name.items() if n == w]
            assert ids, w
            rows = ll[ll.league.isin(ids)]
            assert (rows.season == hole_year).sum() == 0, f"{w} {hole_year} is on record after all: update SOURCE_GAPS"
            assert (rows.season == hole_year - 1).sum() > 0 and (rows.season == hole_year + 1).sum() > 0
    assert ll.season[ll.league == 130].min() == 2006                # Dominican Summer League
    assert P.league_fielding().season.min() == P.FIRST_FIELDING == 2005
    assert P.player_fielding().season.min() >= P.FIRST_FIELDING
    assert set(P.draft_picks().phase) == {"JR"}                     # the regular June phase only
    # every hole the module lists is worded as a fact about seasons, never about a player
    assert P.known_gaps([1989]) and P.known_gaps([2020]) and not P.known_gaps([2012])


@needs_data
def test_dated_games_start_in_2005_and_nowhere_earlier():
    f, g, fl = P.game_files(), P.game_lines(), P.game_fielding()
    assert not f.duplicated(["mlbam", "season", "group"]).any()
    assert not g.duplicated(P._GAME_KEY).any()
    early = f[f.season < P.FIRST_GAMELOG]
    assert len(early) > 1000 and early.games.sum() == 0             # asked for, and the service has nothing
    assert P.FIRST_GAMELOG == 2005 and g.season.min() == 2005 and fl.season.min() == 2005
    first = f[(f.season == 2005) & (f.group != "fielding")].groupby("mlbam").games.sum()
    assert (first > 0).mean() > 0.9                                 # ... and from 2005 it has them
    assert (g.date.dt.year == g.season).all() and (g[P.STAT_COLS] >= 0).all().all()
    assert set(g.game_type) == {"R"}, "a play-off or all-star game has appeared: check that records still leave it out"
    # the calendar used when UNDATED_TODATE is on: no game on record before a level's opening day
    for level, grp in g.groupby("level"):
        month, day = P.CALENDAR[level]
        opening = pd.to_datetime(dict(year=grp.date.dt.year, month=month, day=day))
        assert (grp.date >= opening).all(), f"a {P.LEVEL_NAME[level]} game before {month}/{day}: move CALENDAR back"


@needs_data
def test_every_organisation_maps_to_a_club_code():
    codes = ["ANA", "ARI", "ATL", "BAL", "BOS", "CHA", "CHN", "CIN", "CLE", "COL", "DET", "HOU", "KCA", "LAN", "MIA",
             "MIL", "MIN", "NYA", "NYN", "OAK", "PHI", "PIT", "SDN", "SEA", "SFN", "SLN", "TBA", "TEX", "TOR", "WAS"]
    orgs = [P.org_id(c) for c in codes]
    assert None not in orgs and len(set(orgs)) == 30
    assert P.org_id("MON") == P.org_id("WAS") and P.org_id("FLO") == P.org_id("MIA") and P.org_id("CAL") == P.org_id("ANA")
    assert P.org_id("Jalisco") is None and P.org_id("") is None
    assert P.org_code(P.org_id("WAS"), 1997) == "MON" and P.org_code(P.org_id("WAS"), 2015) == "WAS"
    aff = P.affiliates()
    assert set(aff.org.dropna().astype(int)) <= set(orgs)
    assert not aff.duplicated(["season", "club"]).any()


@needs_data
def test_a_leagues_own_combined_line_scores_exactly_100():
    """The playing-time-weighted mean of every index over a league's players is 100, in every
    league and season (hitters: the league's non-pitchers, as the baselines define them)."""
    w = P._row_table(P.league_lines(), by_club=False)
    mound = w.groupby(["mlbam", "season", "level"]).p_outs.transform("sum")
    hitters = w[~(mound > P.PITCHER_SHARE * w.h_pa)]
    grp = ["season", "league", "level"]
    h = hitters.groupby(grp)[["ob_adj", "obden_b", "tb_adj", "ab_b", "so_adj", "bb_adj", "pa_b"]].sum()
    h = h[h.pa_b > 0]
    assert len(h) > 500
    ops = 100 * (h.ob_adj / h.obden_b + h.tb_adj / h.ab_b - 1)
    assert np.allclose(ops, 100, atol=1e-6)
    assert np.allclose(100 * h.so_adj / h.pa_b, 100, atol=1e-6) and np.allclose(100 * h.bb_adj / h.pa_b, 100, atol=1e-6)
    p = w.groupby(grp)[["r_adj", "er_adj", "outs_b", "pso_adj", "pbb_adj", "bf_b"]].sum()
    p = p[p.outs_b > 0]
    assert np.allclose(100 / (27 * p.r_adj / p.outs_b), 100, atol=1e-6)
    assert np.allclose(100 / (27 * p.er_adj / p.outs_b), 100, atol=1e-6)
    assert np.allclose(100 * p.pso_adj / p.bf_b, 100, atol=1e-6) and np.allclose(100 * p.pbb_adj / p.bf_b, 100, atol=1e-6)
    # and the same through the function that builds a line on a record: one whole league-season
    rows = P._Rows(hitters[(hitters.season == 2010) & (hitters.league == 110)].assign(mlbam=1))
    line = P._line(2010, None, rows.data)
    assert line.ops_index == 100.0 and line.k_index == 100.0 and line.bb_index == 100.0 and line.baseline


@needs_data
def test_league_averages_are_in_a_sane_range():
    b = P.league_baselines()
    assert not b.duplicated(["season", "league", "level"]).any()
    assert len(b) > 500 and b.pa.min() > 5000 and b.outs.min() > 4000       # every league-season is a real sample
    # wide bounds on purpose: this catches a broken formula (a rate of 0.1 or 0.6), not a hitters' league
    assert b.obp.between(0.29, 0.40).all() and b.slg.between(0.28, 0.50).all()
    assert b.ra9.between(3.0, 7.5).all() and (b.era < b.ra9).all() and (b.era > 0.5 * b.ra9).all()
    assert b.k.between(0.10, 0.28).all() and b.bb.between(0.05, 0.14).all()
    assert np.allclose(b.k, b.pk, atol=0.01) and np.allclose(b.bb, b.pbb, atol=0.01)     # the same events, seen from the mound
    prior = P._prior_baselines()
    assert (prior.base_season < prior.season).all() and (prior.season - prior.base_season <= P.BASELINE_LOOKBACK).all()


# ====================================================================== 3. who is who
# Each case can be checked by eye: the transaction file row, then the register / club lists.
IDENTITY = [
    # name, Lahman id, date, from, to, MLB id, kind of evidence
    ("Nick Solak", "solakni01", "2019-07-13", "TBA", "TEX", 669256, "pid"),
    # six professionals called Jose Gomez in the register; one played for both clubs' affiliates in 2017
    ("Jose Gomez", None, "2017-07-26", "COL", "PHI", 650506, "register+affiliate"),
    ("Kevin Castleberry", None, "1991-05-06", "ATL", "CHA", 443570, "register+affiliate"),
    ("Anthony Giresi", None, "1969-04-12", "PHI", "BAL", 569838, "register+draft"),
    ("Roberto Miniel", None, "2001-07-30", "MIL", "CHN", 470834, "affiliate"),
    ("Zach Peek", None, "2019-12-04", "ANA", "BAL", 686745, "draft"),
]
UNKNOWN = [
    # the only Doug Johns in the register had pitched in the majors since 1995: not a minor leaguer's name
    ("Doug Johns", "2000-04-14", "MIL", "CHN", "already played in the majors"),
    ("Jose Martinez", "2015-12-02", "KCA", "SLN", "tied to the clubs equally"),
    ("Gerardo Rodriguez", "1971-12-13", "PHI", "CHA", "nothing ties one of them to the clubs"),
    ("Ty Narcisse", "1995-12-04", "FLO", "MIL", "played those seasons for another organisation"),
    ("Jonny Tucker", "1998-07-31", "LAN", "MON", "no professional of that name"),
    ("Zzyzx Qwerty", "2010-07-26", "SEA", "BOS", "no professional of that name"),
]


@needs_data
@pytest.mark.parametrize("name,pid,date,a,b,mlbam,how", IDENTITY, ids=[c[0] for c in IDENTITY])
def test_identity_cases(name, pid, date, a, b, mlbam, how):
    got = P.resolve(name, pid, T(date), a, b)
    assert (got.mlbam, got.how, got.confirmed, got.resolved) == (mlbam, how, True, True)


@needs_data
@pytest.mark.parametrize("name,date,a,b,why", UNKNOWN, ids=[c[0] for c in UNKNOWN])
def test_a_name_that_cannot_be_settled_stays_unknown(name, date, a, b, why):
    got = P.resolve(name, None, T(date), a, b)
    assert got.mlbam is None and got.how == "unresolved" and not got.resolved and not got.confirmed
    assert why in got.note
    s = P.state(name, None, T(date), a, b)
    assert not s.resolved and s.note.startswith("not identified")
    # an unknown stays unknown in every field
    assert (s.age, s.season_age, s.role, s.position, s.bats, s.throws, s.draft, s.first_pro_season) == (None,) * 8
    assert s.lines == () and s.current is None and s.draft_status == "unknown" and not s.current_due


@needs_data
def test_the_same_name_with_the_wrong_clubs_is_not_accepted():
    assert P.resolve("Jose Gomez", None, T("2017-07-26"), "COL", "PHI").mlbam == 650506
    wrong = P.resolve("Jose Gomez", None, T("2017-07-26"), "SEA", "BOS")
    assert wrong.mlbam is None and not wrong.resolved


@needs_data
def test_a_name_alone_is_marked_unconfirmed():
    got = P.resolve("John Csefalvay", None, T("1981-04-03"), "NYN", "HOU")
    assert got.how == "register" and got.resolved and not got.confirmed and got.register_key
    s = P.record(got, "John Csefalvay", None, T("1981-04-03"), "NYN")
    assert s.era == "pedigree" and s.lines == () and s.draft is None and s.draft_status == "unknown"


# ====================================================================== 4. the record
def _raw_games(mlbam: int, group: str, season: int) -> dict:
    """{club id: games} straight from a one-player file, for checking a record by eye."""
    raw = json.loads((fp.MLBAM / "people" / f"{mlbam}_{group}.json").read_text(encoding="utf-8"))
    out = {}
    for block in raw["stats"]:
        for s in block["splits"]:
            if P._season_int(s["season"]) == season and s.get("team"):
                out[s["team"]["id"]] = out.get(s["team"]["id"], 0) + s["stat"]["gamesPlayed"]
    return out


def _raw_dates(mlbam: int, season: int, group: str) -> list:
    """[(date, club id)] of every game in a raw game-by-game file, for checking a record by eye."""
    raw = json.loads(fp.gamelog_file(mlbam, season, group).read_text(encoding="utf-8"))
    return sorted((s["date"], s["team"]["id"]) for block in raw["stats"] for s in block["splits"])


@needs_data
def test_a_record_checked_by_hand():
    """Nick Solak, traded by Tampa Bay to Texas on 13 July 2019."""
    s = P.state("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX")
    assert (s.era, s.season, s.in_season) == ("stats", 2019, True)
    assert s.age == 24 and isinstance(s.age, int) and s.age_source == "register" and s.age_conflict is None
    assert s.draft.age == 21 and s.record_kind == "season lines"
    assert (s.role, s.role_source, s.position, s.position_source) == ("hitter", "lines", "2B", "fielding")
    assert s.draft_status == "drafted" and s.times_drafted == 1
    assert (s.draft.year, s.draft.round, s.draft.pick, s.draft.team, s.draft.school_kind) == (2016, "2", 62, "NYA", "four-year college")
    assert (s.first_pro_season, s.pro_seasons) == (2016, 4)
    assert [(x.season, x.seasons_ago, x.total.g, x.total.pa) for x in s.lines] == [(2018, 1, 126, 565), (2017, 2, 130, 538),
                                                                                  (2016, 3, 64, 279)]
    assert all(not x.to_date and x.baseline_season == x.season for x in s.lines)
    assert s.todate_ok is True and not s.todate_partial and s.current.to_date and s.current.seasons_ago == 0
    # this season to date: the 85 games dated before 13 July (all for Tampa Bay's Triple-A club) and NOT the
    # 30 he then played for Texas's: his season total, which carries no dates, says 115
    games = _raw_dates(669256, 2019, "hitting")
    assert len(games) == 115 and sum(d < "2019-07-13" for d, _c in games) == 85
    assert _raw_games(669256, "hitting", 2019) and sum(_raw_games(669256, "hitting", 2019).values()) == 115
    assert (s.current.total.g, s.current.total.pa, s.current.total.level) == (85, 349, None)
    assert [p.level for p in s.current.parts] == [P.TRIPLE_A]
    assert s.current.baseline_season == 2018                       # measured against the league's LAST season
    assert s.note == "season lines on record" and s.gaps == ()
    assert 0.55 < s.season_share < 0.65                            # mid-July: about three fifths of the calendar gone


@needs_data
def test_to_date_is_his_games_before_the_day_for_the_club_he_is_leaving():
    org = lambda season, club: P._club_org().get((season, club))
    # Jose Gomez went from Colorado to Philadelphia on 26 July 2017 and played for both that season
    s = P.state("Jose Gomez", None, T("2017-07-26"), "COL", "PHI")
    games = _raw_dates(650506, 2017, "hitting")
    assert len(games) == 105 and sum(d < "2017-07-26" for d, _c in games) == 81 and len({c for _d, c in games}) == 3
    assert all(org(2017, c) == P.org_id("COL") for d, c in games if d < "2017-07-26")
    assert s.todate_ok and s.current.total.g == 81 and not s.todate_partial and s.todate_note == ""
    # two months later, leaving Philadelphia: his 24 games for its two clubs, and a note about the games elsewhere
    later = P.record(s.identity, "Jose Gomez", None, T("2017-09-30"), "PHI")
    assert later.current.total.g == 24 and later.current.total.clubs == 2
    assert later.todate_partial and "not on this line" in later.todate_note
    assert later.lines == s.lines                                  # completed seasons do not depend on the day
    # THE DAY IN THE FILE IS SOMETIMES LATE. Asdrubal Cabrera, Seattle to Cleveland on 30 June 2006, already has
    # a game for a Cleveland club dated before that day: it was played after he really moved, and is not counted
    s = P.state("Asdrubal Cabrera", "cabreas01", T("2006-06-30"), "SEA", "CLE")
    before = [(d, c) for d, c in _raw_dates(452678, 2006, "hitting") if d < "2006-06-30"]
    assert [sum(org(2006, c) == P.org_id(t) for _d, c in before) for t in ("SEA", "CLE")] == [60, 1]
    assert s.current.total.g == 60 and s.todate_partial and "1 day(s)" in s.todate_note
    # Anthony Gose went from Philadelphia to Houston to Toronto in one day (29 July 2010): leaving Houston he has
    # no game for a Houston club, and the record says his games that season were for another club
    s = P.state("Anthony Gose", "gosean01", T("2010-07-29"), "HOU", "TOR")
    assert s.todate_ok and s.current.games == 0 and s.todate_partial and s.record_kind == "season lines"
    # a club that is not one of the organisations in the lists: no line, and the note says why
    x = P.record(s.identity, "Anthony Gose", "gosean01", T("2010-07-29"), "Jalisco")
    assert x.todate_ok is False and x.current is None and x.todate_note == P.NO_ORG_NOTE
    # Luis Castillo went from Miami to San Diego on 29 July 2016 and came back on 1 August. A season total cannot
    # be split around that; dated games can: 20 games for Miami's clubs before the first day, none for San Diego's
    c = P.state("Luis Castillo", "castilu02", T("2016-07-29"), "MIA", "SDN")
    assert c.todate_ok and (c.current.total.pg, c.current.total.outs) == (20, 300) and not c.todate_partial
    assert sum(d < "2016-07-29" for d, _c in _raw_dates(622491, 2016, "pitching")) == 20
    back = P.state("Luis Castillo", "castilu02", T("2016-08-01"), "SDN", "MIA")
    assert back.todate_ok and back.current.games == 0 and back.todate_partial


@needs_data
def test_games_played_after_the_day_never_reach_a_to_date_line():
    """The two men an independent reviewer found, from dated games, still playing for the club
    the transaction file says they had left; and a man who played on the day itself."""
    # Danny Christensen, Kansas City to Detroit on 13 July 2007: 27 games for Kansas City's Wichita club that
    # season, 17 of them before the day, one on it and nine after (to 2 September)
    s = P.state("Danny Christensen", None, T("2007-07-13"), "KCA", "DET")
    games = _raw_dates(461218, 2007, "pitching")
    kc = P.org_id("KCA")
    assert all(P._club_org()[(2007, c)] == kc for _d, c in games) and len(games) == 27
    assert [sum(d < "2007-07-13" for d, _c in games), sum(d == "2007-07-13" for d, _c in games),
            sum(d > "2007-07-13" for d, _c in games)] == [17, 1, 9] and games[-1][0] == "2007-09-02"
    assert s.todate_ok and s.current.total.pg == 17 and s.current.total.outs == 267
    assert sum(_raw_games(461218, "pitching", 2007).values()) == 27          # what the season total would have shown
    # Sean Danielson, St. Louis on 31 July 2007: 103 games for St. Louis clubs, 93 before the day
    s = P.state("Sean Danielson", None, T("2007-07-31"), "SLN", "BOS")
    games = _raw_dates(489717, 2007, "hitting")
    assert len(games) == 103 and sum(d < "2007-07-31" for d, _c in games) == 93 and games[-1][0] == "2007-08-10"
    assert s.current.total.g == 93 and (s.position, s.position_source) == ("LF", "fielding")
    # Tim Federowicz, Boston to the Dodgers on 31 July 2011, played for Boston's club that very day
    s = P.state("Tim Federowicz", "federti01", T("2011-07-31"), "BOS", "LAN")
    games = _raw_dates(543148, 2011, "hitting")
    assert sum(d == "2011-07-31" for d, _c in games) == 1 and sum(d < "2011-07-31" for d, _c in games) == 89
    assert s.current.total.g == 89                                 # the morning of the 31st: that day's game is not there


@needs_data
def test_dated_games_add_up_to_the_season_total():
    """A whole season of dated games is the season total the service gives for the same man
    (so a to-date line is the same kind of number as a completed season's line)."""
    lines, games = P.player_lines(), P.game_lines()
    ids = sorted(set(games.mlbam))
    g = games[games.game_type == "R"].groupby(["mlbam", "season", "group"])[["pa", "ab", "h", "outs", "er", "so"]].sum()
    t = lines[lines.mlbam.isin(ids)].groupby(["mlbam", "season", "group"])[["pa", "ab", "h", "outs", "er", "so"]].sum()
    both = g.join(t, lsuffix="_games", rsuffix="_total", how="inner")
    assert len(both) >= 900
    same = (both[[c + "_games" for c in g.columns]].to_numpy() == both[[c + "_total" for c in g.columns]].to_numpy()).all(axis=1)
    assert same.mean() > 0.99, f"only {same.mean():.3f} of player-seasons add up"


@needs_data
def test_before_2005_nobody_gets_a_to_date_line():
    # David Cortes: Atlanta to Colorado on 30 July 1998, and back to Atlanta on 19 August
    s = P.state("David Cortes", "corteda01", T("1998-07-30"), "ATL", "COL")
    assert s.current_due and s.todate_ok is False and s.current is None and s.todate_note == P.NO_DATES_NOTE
    assert [x.season for x in s.lines] == [1997, 1996]             # the completed seasons are still there
    assert s.note == "season lines on record"
    # the same words for a man who made it and a man who did not, on the same day
    for name, pid, a, b in (("Carlos Guillen", "guillca01", "HOU", "SEA"), ("Shannon Carter", None, "BAL", "TOR")):
        x = P.state(name, pid, T("1998-07-31"), a, b)
        assert (x.current, x.todate_ok, x.todate_note, x.todate_partial) == (None, False, P.NO_DATES_NOTE, False)
    # the last day without dates and the first with: 2004 and 2005
    ident = P.resolve("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX")
    assert P.record(ident, "Nick Solak", "solakni01", T("2004-07-01"), "TBA").todate_note == P.NO_DATES_NOTE
    # ... and a season from 2005 whose games were never downloaded for this man says so, and guesses nothing
    s = P.record(ident, "Nick Solak", "solakni01", T("2018-07-01"), "TBA")
    assert s.todate_ok is False and s.current is None and s.todate_note == P.NOT_FETCHED_NOTE
    assert [x.season for x in s.lines] == [2017, 2016]
    # a man whose only games were in the season of a pre-2005 move is not said to have none
    s = P.state("Edwin Encarnacion", "encared01", T("2001-06-15"), "TEX", "CIN")
    assert s.lines == () and s.current is None and not s.has_lines
    assert s.record_kind == "no line on record" and "the register has him a professional since 2000" in s.note
    # Francisco Cruceta, 28 July 2002: no completed season behind him and no dated games; he may have played
    s = P.state("Francisco Cruceta", "crucefr01", T("2002-07-28"), "LAN", "CLE")
    assert s.lines == () and s.current is None and (s.record_kind, s.todate_note) == ("first season under way", P.NO_DATES_NOTE)
    assert "cannot be shown" in s.note and s.note != P.NOT_PLAYED_NOTE


@needs_data
def test_undated_to_date_lines_when_the_owner_switches_them_on(monkeypatch):
    """UNDATED_TODATE = True brings back the first design for seasons before 2005: his season
    total with the clubs of the organisation he is leaving, withheld when it cannot be clean."""
    monkeypatch.setattr(P, "UNDATED_TODATE", True)
    # Jeff Darwin: Seattle to Florida on 27 June 1993
    s = P.state("Jeff Darwin", "darwije01", T("1993-06-27"), "SEA", "FLO")
    assert s.todate_ok and (s.current.total.pg, s.current.total.outs) == (27, 109) and not P.returned_later(
        "Jeff Darwin", "darwije01", T("1993-06-27"), "SEA")
    # David Cortes: Atlanta to Colorado on 30 July 1998, and back to Atlanta on 19 August
    s = P.state("David Cortes", "corteda01", T("1998-07-30"), "ATL", "COL")
    # ... the record no longer looks at that later row (nothing after the day is read, switch on or off): the
    # total is given, and it is for the question pool to drop the trades returned_later() finds
    assert s.current_due and s.todate_ok and s.current is not None and s.current.games > 0
    assert P.returned_later("David Cortes", "corteda01", T("1998-07-30"), "ATL")
    s = P.state("David Cortes", "corteda01", T("1998-08-19"), "COL", "ATL")
    assert s.todate_ok and s.todate_partial and s.current.total.pg == 6 and "30 Jul 1998" in s.todate_note
    # a club that is not one of the organisations
    ident = P.resolve("David Cortes", "corteda01", T("1998-07-30"), "ATL", "COL")
    s = P.record(ident, "David Cortes", "corteda01", T("1998-07-30"), "Jalisco")
    assert s.todate_ok is False and s.current is None and s.todate_note == P.NO_ORG_NOTE
    # Kevin Castleberry, Atlanta to the White Sox on 6 May 1991: his 1991 lines are with two White Sox clubs
    # and one club whose parent the lists do not give. None is Atlanta's, so the to-date line is empty.
    s = P.state("Kevin Castleberry", None, T("1991-05-06"), "ATL", "CHA")
    assert P.unplaced_rows(443570, 1991) == 1
    assert s.todate_ok and s.current is not None and s.current.games == 0 and s.current.parts == ()
    # totals the calendar cannot hold: the reviewer's five. Josh McKinley "left" on 3 April 2004 with 83 games
    for name, pid, day, a, b in (("Josh McKinley", None, "2004-04-03", "MON", "TEX"),
                                 ("Homer Bush", "bushho01", "1997-04-22", "SDN", "NYA"),
                                 ("Gordie Amerson", None, "1997-04-22", "SDN", "NYA"),
                                 ("Brian Myrow", "myrowbr01", "2004-05-15", "NYA", "LAN"),
                                 ("Geoff Goetz", None, "1998-05-22", "NYN", "FLO")):
        s = P.state(name, pid, T(day), a, b)
        assert s.todate_ok is False and s.current is None and "more games than had been played" in s.todate_note, name
    # from 2005 the switch changes nothing: dated games are used
    assert P.state("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX").current.total.g == 85


def test_the_calendar_test_catches_only_the_impossible():
    row = lambda level, **k: [k.get(c, 0.0) if c != "level" else level for c in P._COLS]
    one = lambda level, **k: np.array([row(level, **k)])
    assert P.calendar_allows(one(P.TRIPLE_A, h_g=20), T("1997-04-22"))          # 20 games in 21 days: possible
    assert not P.calendar_allows(one(P.TRIPLE_A, h_g=38), T("1997-04-22"))      # 38 in 21: not
    assert not P.calendar_allows(one(P.DOUBLE_A, p_g=15, p_gs=15), T("1998-05-22"))     # 15 starts in 51 days
    assert P.calendar_allows(one(P.DOUBLE_A, p_g=11, p_gs=11), T("1998-05-22"))
    assert not P.calendar_allows(one(P.SHORT_A, h_g=30), T("2000-06-20"))       # short-season ball starts in June
    assert P.calendar_allows(np.zeros((0, len(P._COLS))), T("2000-04-01"))      # no games: nothing to object to


@needs_data
def test_no_to_date_line_out_of_season_and_none_in_the_pedigree_era():
    s = P.state("Kyle Drabek", "drabeky01", T("2009-12-16"), "PHI", "TOR")
    assert not s.in_season and not s.current_due and s.current is None and s.todate_ok is None
    assert [x.season for x in s.lines] == [2009, 2008, 2007] and s.season == 2010 and s.season_share is None
    s = P.state("Steve Henderson", "hendest01", T("1977-06-15"), "CIN", "NYN")
    assert s.era == "pedigree" and s.in_season and not s.current_due and s.lines == () and s.current is None
    assert s.seasons_played == 0 and s.career_top_level is None and s.gaps == ()
    assert s.age is not None and (s.role, s.role_source) == ("hitter", "primary position")
    assert s.position is None and s.position_source == ""          # no position from the whole-career label
    # the same man, same date, with the era forced (the rating's fitting may; a card may not)
    ident = P.resolve("Dave Martinez", None, T("1990-12-04"), "CAL", "BAL")
    late = P.record(ident, "Dave Martinez", None, T("1990-12-04"), "CAL")
    early = P.record(ident, "Dave Martinez", None, T("1990-10-31"), "CAL")
    assert late.era == "stats" and early.era == "pedigree"
    assert len(late.lines) > 0 and early.lines == ()


@needs_data
def test_a_hitters_position_comes_from_games_played_or_not_at_all():
    assert not P.position_on_record(T("2004-12-31")) and P.position_on_record(T("2005-07-01"))
    assert P.position_on_record(T("2005-12-01")) and not P.position_on_record(T("2005-03-01"))
    # Travis d'Arnaud, December 2009: a catcher by the games he caught in 2009
    s = P.state("Travis d'Arnaud", "darnatr01", T("2009-12-16"), "PHI", "TOR")
    assert (s.role, s.position, s.position_source) == ("hitter", "C", "fielding")
    # Carlos Guillen, July 1998: a hitter by his lines; the person file has a position for him, the record has none
    s = P.state("Carlos Guillen", "guillca01", T("1998-07-31"), "HOU", "SEA")
    assert P.facts(136722).primary_pos in P.POS_GROUP
    assert (s.role, s.role_source, s.position, s.position_source) == ("hitter", "lines", None, "")
    assert any("position" in g for g in s.gaps)
    f = P.features(s)
    assert f["pos_known"] == 0.0 and all(math.isnan(f[k]) for k in ("grp_c", "grp_if", "grp_of", "pos_ss"))
    # a pitcher is a pitcher in any year
    s = P.state("Freddy Garcia", "garcifr02", T("1998-07-31"), "HOU", "SEA")
    assert (s.role, s.position, s.position_source) == ("pitcher", "P", "lines")
    # this season's games by position count only up to the day: Sean Danielson again, asked on Opening Day 2007
    ident = P.resolve("Sean Danielson", None, T("2007-07-31"), "SLN", "BOS")
    early = P.record(ident, "Sean Danielson", None, T("2007-04-10"), "SLN")
    assert early.current.games <= 5 and early.position_source == "fielding"
    played_2006 = {pos for season, _c, pos, _g in P._fielding_index(True)[489717] if season == 2006}
    assert early.position in played_2006


@needs_data
def test_a_move_the_file_has_the_wrong_way_round_is_flagged():
    # 8 January 2015: the file sends Nate Hyatt from the Angels to Atlanta and Kyle Kubitza from Atlanta to the
    # Angels. Hyatt pitched for Atlanta's clubs in 2014 and the Angels' in 2015: he went with Kubitza.
    hyatt = P.resolve("Nate Hyatt", None, T("2015-01-08"), "ANA", "ATL")
    assert hyatt.mlbam == 571801 and "only in the season after" in hyatt.note
    assert hyatt.direction_suspect and P.direction_suspect(571801, T("2015-01-08"), "ANA", "ATL")
    assert not P.direction_suspect(571801, T("2015-01-08"), "ATL", "ANA")       # the right way round: not suspect
    assert not P.direction_suspect(605323, T("2015-01-08"), "ATL", "ANA")       # Kubitza
    assert not P.direction_suspect(None, T("2015-01-08"), "ANA", "ATL") and not P.direction_suspect(571801, T("2015-01-08"), "ANA", None)
    assert not P.resolve("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX").direction_suspect
    # the suspicion is about the move, for the pool to act on: the record itself is built as asked
    plain = dataclasses.replace(hyatt, direction_suspect=False)
    flagged = P.record(hyatt, "Nate Hyatt", None, T("2015-01-08"), "ANA")
    assert dataclasses.replace(flagged, identity=plain) == P.record(plain, "Nate Hyatt", None, T("2015-01-08"), "ANA")
    assert P.looks_reversed(571801, T("2015-01-08"), "ANA", "ATL")
    assert not P.looks_reversed(571801, T("2015-01-08"), "ATL", "ANA")
    assert not P.looks_reversed(605323, T("2015-01-08"), "ATL", "ANA")          # Kubitza: the right way round
    assert not P.looks_reversed(None, T("2015-01-08"), "ANA", "ATL") and not P.looks_reversed(571801, T("2015-01-08"), "ANA", None)


@needs_data
def test_two_birth_dates_that_disagree_are_flagged():
    # Yudith Ozorio: the register says 1 January 1975, MLB's file 1 January 1974
    s = P.state("Yudith Ozorio", None, T("1996-01-22"), "NYN", "SLN")
    who = P.facts(445844)
    # 1 January is the sources' placeholder for "day not known": it is read as a birth YEAR, and the record says so
    assert (who.birth, who.birth_year, who.birth_alt) == (None, 1975, T("1974-01-01"))
    assert who.birth_source == "register (year only: 1 January is a placeholder)" == s.age_source
    assert s.age == 21 and s.season_age == 21 and s.age_conflict == 1.0 and "differs by 1.0 years" in P.describe(s)
    assert P.state("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX").age_conflict is None


def test_ages_are_whole_years(sample):
    assert P.whole_years(T("1995-01-14"), T("2019-01-13")) == 23 and P.whole_years(T("1995-01-14"), T("2019-01-14")) == 24
    assert P.whole_years(T("1996-02-29"), T("2019-02-28")) == 22 and P.whole_years(T("1996-02-29"), T("2019-03-01")) == 23
    for *_x, s in sample:
        assert s.age is None or isinstance(s.age, int)
        assert s.draft is None or s.draft.age is None or isinstance(s.draft.age, int)
        assert all(x.age is None or isinstance(x.age, int) for x in s.lines)
        f = P.features(s)["age"]
        assert math.isnan(f) or f == int(f)
        assert "(in whole years" in P.describe(s) or s.age is None


@needs_data
def test_a_first_season_still_ahead_is_not_on_the_record():
    r, ids = P.register(), P._register_ids()[1]
    # Garrett Stallings: drafted in 2019, traded on 2 December 2020; the register has his first season as 2021
    assert r.pro_first.iat[ids[668831]] == 2021
    s = P.state("Garrett Stallings", None, T("2020-12-02"), "ANA", "BAL")
    assert s.resolved and s.first_pro_season is None and s.pro_seasons is None and s.lines == ()
    assert s.draft_status == "drafted" and s.draft.year == 2019
    # "has not played yet" is a record of its own kind, with one fixed wording: complete, not thin
    assert s.record_kind == "has not played yet" and s.note == P.NOT_PLAYED_NOTE and P.NOT_PLAYED_NOTE in P.describe(s)
    assert s.age is not None and s.role is not None and s.bats and s.throws
    assert any("2020" in g for g in s.gaps)
    # Jeff Hoffman: first professional season 2015, traded on 28 July 2015 with games already on record
    assert r.pro_first.iat[ids[656546]] == 2015
    s = P.state("Jeff Hoffman", "hoffmje02", T("2015-07-28"), "TOR", "COL")
    assert s.current.games > 0 and (s.first_pro_season, s.pro_seasons) == (2015, 1)
    # Fernando Tatis: signed in 2015, traded on 4 June 2016 before he had played a professional game
    assert r.pro_first.iat[ids[665487]] == 2016
    s = P.state("Fernando Tatis", "tatisfe02", T("2016-06-04"), "CHA", "SDN")
    assert s.todate_ok and s.current.games == 0 and s.first_pro_season is None and s.lines == ()
    assert s.record_kind == "has not played yet" and s.note == P.NOT_PLAYED_NOTE


@needs_data
def test_a_draft_is_not_on_the_record_before_it_was_held():
    # Nick Solak was drafted in June 2016 and played 64 games that summer. Asked about him in the
    # winter before and the winter after (hypothetical dates: record() takes the man as identified):
    ident = P.resolve("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX")
    before = P.record(ident, "Nick Solak", "solakni01", T("2016-03-01"), "NYA")
    assert before.draft is None and before.times_drafted == 0 and before.draft_status == "not drafted"
    assert before.lines == () and before.first_pro_season is None and before.seasons_played == 0
    assert before.note == P.NOT_PLAYED_NOTE and before.record_kind == "has not played yet"
    after = P.record(ident, "Nick Solak", "solakni01", T("2016-12-01"), "NYA")
    assert after.draft is not None and after.draft.year == 2016 and after.draft_status == "drafted"
    assert after.draft.age == 21 and [(x.season, x.total.g) for x in after.lines] == [(2016, 64)]
    assert (after.first_pro_season, after.pro_seasons, after.seasons_played) == (2016, 1, 1)
    assert before.age <= after.age and (before.bats, before.throws) == (after.bats, after.throws)


@needs_data
def test_build_state_drops_anything_dated_after_the_decision():
    """The builder is handed later rows on purpose: they must not reach the record."""
    ident = P.resolve("Kyle Drabek", "drabeky01", T("2009-12-16"), "PHI", "TOR")
    rows, _ = P._club_rows_by_player().of(ident.mlbam)
    assert rows[:, P._C["season"]].max() > 2009                    # he does have later seasons
    fielding = [(s, pos, g) for s, _c, pos, g in P._fielding_index(True).get(ident.mlbam, ())]
    leaky = P.build_state("Kyle Drabek", ident, P.facts(ident.mlbam), T("2009-12-16"), rows, rows, fielding)
    clean = P.record(ident, "Kyle Drabek", "drabeky01", T("2009-12-16"), "PHI")
    assert leaky == clean
    assert max(x.season for x in leaky.lines) == 2009 and leaky.current is None


# ---------------------------------------------------------------------- the fixed sample
# (name in the transaction file, Lahman id or None, date, club he left, club he joined, MLB id)
# Read from the transaction file through pipeline.moves; ten dates in season and six out of season.
SAMPLE = [
    ("Steve Henderson", "hendest01", "1977-06-15", "CIN", "NYN", 115751),
    ("Dan Norman", "normada01", "1977-06-15", "CIN", "NYN", 119836),
    ("Craig Hendrickson", None, "1977-06-15", "CAL", "CIN", 559548),
    ("Rick O'Keeffe", None, "1977-06-15", "MIL", "CIN", 563955),
    ("Garry Pyka", None, "1977-06-15", "MIL", "CIN", 564916),
    ("Randy Niemann", "niemara01", "1977-06-15", "NYA", "HOU", 119792),
    ("Dave Martinez", None, "1990-12-04", "CAL", "BAL", 455582),
    ("Mike Hook", None, "1990-12-04", "CAL", "BAL", 450879),
    ("Lindsay Foster", None, "1990-12-04", "CLE", "CHA", 451894),
    ("Kevin Castleberry", None, "1991-05-06", "ATL", "CHA", 443570),
    ("Matt Drews", None, "1997-11-18", "ARI", "DET", 441723),
    ("Gabe Alvarez", "alvarga01", "1997-11-18", "ARI", "DET", 134080),
    ("Jesus Martinez", None, "1997-11-18", "ARI", "FLO", 451936),
    ("Joe Fontenot", "fontejo01", "1997-11-18", "SFN", "FLO", 133227),
    ("Mick Pageler", None, "1997-11-18", "SFN", "FLO", 441760),
    ("Mike Villano", None, "1997-11-18", "SFN", "FLO", 439199),
    ("Carl Pavano", "pavanca01", "1997-11-18", "BOS", "MON", 134321),
    ("Mark Hamlin", None, "1997-11-18", "COL", "MON", 437865),
    ("John Nicholson", None, "1997-11-18", "COL", "MON", 443047),
    ("Jake Westbrook", "westbja01", "1997-11-18", "COL", "MON", 150414),
    ("John Barnes", "barnejo01", "1998-07-31", "BOS", "MIN", 348561),
    ("Matt Kinney", "kinnema01", "1998-07-31", "BOS", "MIN", 150219),
    ("Joe Thomas", None, "1998-07-31", "BOS", "MIN", 439864),
    ("Freddy Garcia", "garcifr02", "1998-07-31", "HOU", "SEA", 150119),
    ("Carlos Guillen", "guillca01", "1998-07-31", "HOU", "SEA", 136722),
    ("Dan DeYoung", None, "1998-07-31", "TEX", "FLO", 436512),
    ("Jose Santos", None, "1998-07-31", "TEX", "FLO", 463970),
    ("Shannon Carter", None, "1998-07-31", "BAL", "TOR", 436514),
    ("Leo Estrella", "estrele01", "1998-07-31", "NYN", "TOR", 150471),
    ("Scott Rivette", None, "1998-07-31", "OAK", "TOR", 440321),
    ("Chris Booker", "bookech01", "2001-07-20", "CHN", "CIN", 407094),
    ("Ben Shaffar", None, "2001-07-20", "CHN", "CIN", 407996),
    ("Jose Diaz", "diazjo01", "2006-07-31", "TEX", "KCA", 407872),
    ("Jesse Chavez", "chaveje01", "2006-07-31", "TEX", "PIT", 445926),
    ("Sergio Pedroza", None, "2006-07-31", "LAN", "TBA", 451096),
    ("Rich Scalamandre", None, "2006-07-31", "SLN", "ATL", 458666),
    ("Jose Ceda", "cedajo01", "2006-07-31", "SDN", "CHN", 469167),
    ("Brian Rogers", "rogerbr01", "2006-07-31", "DET", "PIT", 446910),
    ("Zach Ward", None, "2006-07-31", "CIN", "MIN", 458705),
    ("Kyle Drabek", "drabeky01", "2009-12-16", "PHI", "TOR", 475138),
    ("Michael Taylor", "taylomi01", "2009-12-16", "PHI", "TOR", 446345),
    ("Travis d'Arnaud", "darnatr01", "2009-12-16", "PHI", "TOR", 518595),
    ("Phillippe Aumont", "aumonph01", "2009-12-16", "SEA", "PHI", 518418),
    ("Tyson Gillies", None, "2009-12-16", "SEA", "PHI", 502265),
    ("J. C. Ramirez", "ramirjc01", "2009-12-16", "SEA", "PHI", 500724),
    ("Brett Wallace", "wallabr01", "2009-12-16", "OAK", "TOR", 477165),
    ("Tom Windle", None, "2014-12-19", "LAN", "PHI", 592874),
    ("Zach Eflin", "eflinza01", "2014-12-19", "LAN", "PHI", 621107),
    ("Gerardo Reyes", "reyesge01", "2014-12-19", "TBA", "SDN", 622103),
    ("Jose Castillo", "castijo03", "2014-12-19", "TBA", "SDN", 620454),
    ("Jake Bauers", "bauerja01", "2014-12-19", "SDN", "TBA", 641343),
    ("Travis Ott", None, "2014-12-19", "WAS", "TBA", 643477),
    ("Joe Ross", "rossjo01", "2014-12-19", "SDN", "WAS", 605452),
    ("Domingo German", "germado01", "2014-12-19", "MIA", "NYA", 593334),
    ("Aaron Northcraft", "northaa01", "2014-12-19", "ATL", "SDN", 573062),
    ("Max Fried", "friedma01", "2014-12-19", "SDN", "ATL", 608331),
    ("Jeff Hoffman", "hoffmje02", "2015-07-28", "TOR", "COL", 656546),
    ("Jesus Tinoco", "tinocje01", "2015-07-28", "TOR", "COL", 622786),
    ("Sean Manaea", "manaese01", "2015-07-28", "KCA", "OAK", 640455),
    ("Nick Pivetta", "pivetni01", "2015-07-28", "WAS", "PHI", 601713),
    ("Eric Stamets", "stameer01", "2015-07-28", "ANA", "CLE", 608715),
    ("Eduar Lopez", None, "2015-07-28", "ANA", "TBA", 622333),
    ("Fernando Tatis", "tatisfe02", "2016-06-04", "CHA", "SDN", 665487),
    ("Ryan Cordell", "cordery01", "2017-07-26", "MIL", "CHA", 641477),
    ("Jose Gomez", None, "2017-07-26", "COL", "PHI", 650506),
    ("J. D. Hammer", "hammejd01", "2017-07-26", "COL", "PHI", 670456),
    ("Alejandro Requena", None, "2017-07-26", "COL", "PHI", 650518),
    ("Shaun Anderson", "andersh01", "2017-07-26", "BOS", "SFN", 641312),
    ("Gregory Santos", "santogr01", "2017-07-26", "BOS", "SFN", 666619),
    ("Nick Solak", "solakni01", "2019-07-13", "TBA", "TEX", 669256),
    ("Elio Prado", None, "2019-07-13", "BOS", "BAL", 682799),
    ("Noelberth Romero", None, "2019-07-13", "BOS", "BAL", 682801),
    ("Joseph Jarneski", None, "2019-07-31", "TEX", "CHA", 676159),
    ("Ray Castro", None, "2019-07-31", "TEX", "CHA", 668573),
    ("Jameson Hannah", None, "2019-07-31", "OAK", "CIN", 680683),
    ("Kyle Johnston", None, "2019-07-31", "WAS", "TOR", 656594),
    ("Alfredo Garcia", None, "2019-07-31", "COL", "NYA", 672865),
    ("Niko Hulsizer", None, "2019-07-31", "LAN", "TBA", 680881),
    ("Jeffry Abreu", None, "2019-07-31", "LAN", "SLN", 674100),
    ("Joey Wentz", None, "2019-07-31", "ATL", "DET", 666214),
    ("Travis Demeritte", "demertr01", "2019-07-31", "ATL", "DET", 641513),
    ("Tristan Beck", None, "2019-07-31", "ATL", "SFN", 663941),
    ("Owen Caissie", None, "2020-12-29", "SDN", "CHN", 683357),
    ("Yeison Santana", None, "2020-12-29", "SDN", "CHN", 678220),
    ("Reginald Preciado", None, "2020-12-29", "SDN", "CHN", 691262),
    ("Ismael Mena", None, "2020-12-29", "SDN", "CHN", 691190),
    ("Cole Wilcox", None, "2020-12-29", "SDN", "TBA", 677961),
    ("Blake Hunt", None, "2020-12-29", "SDN", "TBA", 675448),
    ("Dillon Paulson", None, "2020-12-29", "LAN", "TBA", 663516),
]


@pytest.fixture(scope="module")
def sample():
    """[(name, pid, date, from club, identity, record)] for the fixed sample, in the real data."""
    if not HAVE_DATA:
        pytest.skip("prospect sources not downloaded (python -m pipeline.fetch_prospects)")
    out = []
    for name, pid, date, a, b, mlbam in SAMPLE:
        ident = P.resolve(name, pid, T(date), a, b)
        assert ident.mlbam == mlbam, f"{name} {date}: identified as {ident.mlbam}, the sample says {mlbam}"
        out.append((name, pid, T(date), a, ident, P.record(ident, name, pid, T(date), a)))
    return out


def test_state_is_resolve_then_record(sample):
    for name, pid, date, a, ident, rec in sample[::9]:
        b = next(x[4] for x in SAMPLE if x[0] == name and T(x[2]) == date and x[3] == a)
        assert P.state(name, pid, date, a, b) == rec


def test_nothing_on_a_record_is_dated_after_the_decision(sample):
    for name, pid, date, a, ident, s in sample:
        at = calendar.locate(date)
        assert (s.season, s.in_season, s.era) == (at.season, at.in_season, P.era_of(date))
        assert all(x.season <= at.last_season and not x.to_date for x in s.lines), name
        assert all(x.seasons_ago == at.last_season - x.season + 1 and 1 <= x.seasons_ago <= P.SEASONS_SHOWN for x in s.lines)
        assert [x.season for x in s.lines] == sorted((x.season for x in s.lines), reverse=True)
        assert all(p.season == x.season for x in s.lines for p in x.parts)
        assert all(x.baseline_season in (None, x.season) for x in s.lines)
        if s.current is not None:
            assert at.in_season and s.current.season == at.season and s.current.to_date and s.current.seasons_ago == 0
            assert s.current.baseline_season is None or s.current.baseline_season < at.season
        if s.last_played is not None:
            assert s.last_played <= at.last_season
        if s.first_pro_season is not None:
            assert s.first_pro_season <= at.season
            assert s.first_pro_season <= at.last_season or (s.current is not None and s.current.games > 0)
        if s.draft is not None:
            assert P._draft_on_record(s.draft.year, date)
        if s.era == "pedigree":
            assert s.lines == () and s.current is None and s.seasons_played == 0 and not s.current_due
        if s.role == "hitter":
            assert (s.position is None and s.position_source == "") or s.position_source == "fielding"
            assert s.position is None or P.position_on_record(date)
        if s.role == "pitcher":
            assert s.position == "P" and s.position_source == s.role_source
        assert s.current_due == (s.era == "stats" and s.in_season and s.resolved)
        assert (s.season_share is not None) == at.in_season
        if s.current_due:                                            # dated games from 2005, nothing before
            assert (s.current is not None) == (at.season >= P.FIRST_GAMELOG) == bool(s.todate_ok)
            assert s.todate_partial == ("not on this line" in s.todate_note)    # games before the day for another club
            assert s.todate_partial or s.todate_note == ("" if s.todate_ok else P.NO_DATES_NOTE)
            assert (ident.mlbam, at.season) in P._game_have()
            if s.current is not None:                                # every game on the line: the leaving club's, before the day
                g = P.game_lines()
                g = g[(g.mlbam == ident.mlbam) & (g.season == at.season) & (g.date < date)]
                own = [P._club_org().get((at.season, int(c))) == P.org_id(a) for c in g.club]
                assert s.current.total.pa == int(g.pa[own].sum()) and s.current.total.outs == int(g.outs[own].sum()), name
                assert s.todate_partial == (not all(own))


def test_a_combined_line_is_the_sum_of_its_parts(sample):
    seen = 0
    for *_x, s in sample:
        for x in list(s.lines) + ([s.current] if s.current is not None else []):
            for f in ("g", "pa", "ab", "h", "hr", "bb", "so", "pg", "gs", "outs", "r", "er", "pso", "bf"):
                assert getattr(x.total, f) == sum(getattr(p, f) for p in x.parts)
            if x.parts:
                assert [P.LEVEL_RANK.get(p.level, -1) for p in x.parts] == sorted((P.LEVEL_RANK.get(p.level, -1)
                                                                                  for p in x.parts), reverse=True)
                seen += 1
    assert seen > 100


def test_both_routes_to_a_record_agree(sample):
    """By club (traded players) and by league (every minor leaguer): the same record at an offseason date."""
    from pipeline.prospects_report import compare
    checked = 0
    for name, pid, date, a, ident, s in sample:
        if s.era != "stats" or s.in_season:
            continue
        other = P.league_state(ident.mlbam, s.season - 1)
        diffs = [d for d in compare(s, other) if d != "games played"]      # the service's one inconsistent column
        assert not diffs, f"{name} {date.date()}: {diffs}"
        assert other.identity.how == "mlbam" and not other.in_season and other.current is None
        checked += 1
    assert checked >= 30


def test_features_are_numbers_and_carry_no_identity(sample):
    unknown = P.state("Doug Johns", None, T("2000-04-14"), "MIL", "CHN")
    keys = list(P.features(unknown))
    assert len(keys) == len(set(keys)) > 100
    assert not [k for k in keys if any(w in k for w in ("name", "mlbam", "ident", "confirmed", "how", "register", "pid"))]
    for name, pid, date, a, ident, s in sample:
        f = P.features(s)
        assert list(f) == keys, "the same keys in the same order for every record"
        assert all(isinstance(v, float) for v in f.values())
        assert float(ident.mlbam) not in f.values()
        assert f["stats_era"] == float(s.era == "stats") and f["n_lines"] == len(s.lines)
        assert f["s1_played"] == float(any(x.seasons_ago == 1 for x in s.lines))
        assert f["s0_played"] == float(s.current is not None)
        assert math.isnan(f["season_share"]) == (not s.in_season)
        for x in s.lines:                                            # one side of the ball per season
            k = f"s{x.seasons_ago}"
            assert f[k + "_pitcher"] == float(x.is_pitcher)
            if x.is_pitcher:
                assert f[k + "_outs"] == float(x.total.outs) and math.isnan(f[k + "_pa"]) and math.isnan(f[k + "_ops_index"])
            else:
                assert f[k + "_pa"] == float(x.total.pa) and math.isnan(f[k + "_outs"]) and math.isnan(f[k + "_ra_index"])
    # what describes the source and the date, not the player, is not offered to the rating
    assert not {"todate_ok", "todate_partial", "current_due"} & set(keys) and "season_share" in keys
    f = P.features(unknown)
    assert f["resolved"] == 0.0 and math.isnan(f["age"]) and math.isnan(f["is_pitcher"]) and f["n_lines"] == 0.0


def test_fold_current_turns_a_to_date_line_into_the_latest_season(sample):
    done = 0
    for name, pid, date, a, ident, s in sample:
        folded = P.fold_current(s)
        if s.current is None or s.current.games == 0:
            assert folded is s
            continue
        done += 1
        assert folded.current is None and not folded.in_season and folded.season == s.season + 1
        assert folded.lines[0].season == s.season and folded.lines[0].seasons_ago == 1 and folded.lines[0].to_date
        assert folded.lines[0].total == s.current.total
        assert [x.seasons_ago for x in folded.lines] == sorted(x.seasons_ago for x in folded.lines)
        assert all(x.seasons_ago <= P.SEASONS_SHOWN for x in folded.lines)
        # his age where league_state() measures it, on 1 November: the same number league_state() gives him
        assert isinstance(folded.age, int) and s.age <= folded.age <= s.age + 1
        assert folded.season_age == s.season_age + 1 and (folded.date, folded.season_share) == (s.date, s.season_share)
        assert (folded.current_due, folded.todate_ok, folded.todate_partial, folded.todate_note) == (False, None, False, "")
        f = P.features(folded)
        side = "pg" if s.current.is_pitcher else "g"
        assert f["s1_to_date"] == 1.0 and f["s0_played"] == 0.0 and f["s1_" + side] == float(getattr(s.current.total, side))
        assert f["season_share"] == s.season_share
    assert done >= 15
    # the same age as the league route gives the same man after the same season
    name, pid, date, a, ident, s = next(c for c in sample if c[0] == "Nick Solak")
    assert P.fold_current(s).age == P.league_state(ident.mlbam, 2019).age
    for *_x, s in sample:                                           # every folded age is the league route's age
        if s.current is not None and s.current.games and s.season <= P.LAST_STATS:
            assert P.fold_current(s).age == P.league_state(s.identity.mlbam, s.season).age, s.name


def test_no_index_travels_without_its_playing_time_or_its_direction(sample):
    index_fields = [f.name for f in dataclasses.fields(P.Line) if f.name.endswith("_index")]
    assert sorted(index_fields) == sorted(P.INDEX_DIRECTION) == sorted(P.INDEX_TIME)
    assert sorted(k for k, v in P.INDEX_DIRECTION.items() if v == "higher is worse") == ["k_index", "pbb_index"]
    name, pid, d, a, ident, s = next(c for c in sample if c[0] == "Nick Solak")
    assert P.index_reading(s.current.total, "ops_index") == (s.current.total.ops_index, 349, "pa", "higher is better")
    assert P.index_reading(s.current.total, "k_index")[2:] == ("pa", "higher is worse")
    keys = list(P.features(s))
    pitching = ("ra_index", "era_index", "pk_index", "pbb_index")
    for k in (k for k in keys if k.endswith("_index")):              # each index has its playing time beside it
        season, what = k.split("_", 1)
        time = ("top_outs" if what == "top_ra_index" else "top_pa") if what.startswith("top_") else (
            "outs" if what in pitching else "pa")
        assert f"{season}_{time}" in keys, k
    printed = 0
    for *_x, rec in sample:
        text = P.describe(rec)
        for line in text.splitlines():
            if " index " in line and not line.lstrip().startswith("indexes:"):
                printed += 1
                assert " PA " in line or " IP " in line, line          # the playing time is on the same line
        if rec.lines or (rec.current is not None and rec.current.games):
            assert "higher is better" in text and "higher is worse" in text
    assert printed > 100


def test_describe_prints_a_record_without_error(sample):
    for *_x, s in sample[::5]:
        text = P.describe(s)
        assert text.startswith(s.name) and str(s.date.year) in text and f"{s.era} era" in text
        assert ("identity:" in text) and (len(text.splitlines()) >= 3)


# ====================================================================== 5. the wall and the time machine
def test_the_layer_cannot_reach_the_outcome_side():
    """Same wall as tests/test_no_leak.py: no chain of imports from the prospect modules to the
    modules that know how things turned out."""
    from tests.test_no_leak import FUTURE_SIDE, _reachable
    for module in ("prospects", "prospects_report", "fetch_prospects"):
        chains = _reachable(module)
        leaks = {m: " -> ".join(chains[m]) for m in FUTURE_SIDE if m in chains}
        assert not leaks, f"pipeline/{module}.py can reach the outcome side: {leaks}"


_LATER_FACTS = ["pro_last", "mlb_first", "mlb_last"]
PLANTED = {"rows": 0}           # how many rows of games that never happened wrecked_tables() has planted
_HITTER_LABELS = ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "OF", "IF", "DH"]


def wrecked_tables(date: pd.Timestamp, leaving: dict, links: dict, seed: int = 0) -> dict:
    """Copies of the layer's tables in which everything dated after `date` is destroyed (see the
    top of this file for the list). links = prospects.draft_links() from the real data.
    leaving = {} normally: every season total of the season in progress is then destroyed. Only
    the UNDATED_TODATE time machine passes {MLB id: the organisation id he is leaving}, which
    spares his totals with that organisation's clubs (what an undated to-date line is made of).
    Returns {loader name: what it should return}. Call it BEFORE patching anything."""
    date = pd.Timestamp(date)
    at = calendar.locate(date)
    rng = np.random.default_rng(seed + int(date.strftime("%Y%m%d")))
    keep_to = at.season if at.in_season else at.last_season         # the latest season any row may belong to
    club_org = P._club_org()

    def by_club(d: pd.DataFrame, numbers: list) -> pd.DataFrame:
        d = d[d.season <= keep_to].copy()
        if at.in_season:
            org = np.array([club_org.get((int(s), int(c))) or -1 for s, c in zip(d.season, d.club)])
            his = np.array([leaving.get(int(m)) or -2 for m in d.mlbam])
            future = (d.season == at.season).to_numpy() & (org != his)      # a total carries no dates
            drop = future & (rng.random(len(d)) < 0.5)
            junk = future & ~drop
            d.loc[junk, numbers] = rng.integers(0, 700, (int(junk.sum()), len(numbers)))
            d = d[~drop]
        return d.reset_index(drop=True)

    def by_day(d: pd.DataFrame, numbers: list) -> pd.DataFrame:
        d = d.copy()
        future = (d.date >= date).to_numpy()                        # played on the day or after it
        drop = future & (rng.random(len(d)) < 0.5)
        junk = future & ~drop
        d.loc[junk, numbers] = rng.integers(0, 40, (int(junk.sum()), len(numbers)))
        if "pos" in d.columns:
            d.loc[junk, "pos"] = rng.choice(["C", "SS", "CF", "1B", "DH"], int(junk.sum()))
        kept = [d[~drop]]
        if at.in_season:
            # PLANT games that never happened: for every man with a dated game this season, one on the day
            # itself and one three days later, for the club of his last real game before the day (the club he
            # is leaving: the case that matters), or failing that of his first game after it
            real = d[(d.season == at.season) & ~future]
            seeds = pd.concat([real.drop_duplicates("mlbam", keep="last"),
                               d[(d.season == at.season) & ~d.mlbam.isin(real.mlbam)].drop_duplicates("mlbam")])
            for days in (0, 3):
                fake = seeds.copy()
                fake["date"] = date + pd.Timedelta(days=days)
                fake[numbers] = 77
                if "pos" in fake.columns:
                    fake["pos"] = "C"
                kept.append(fake)
                PLANTED["rows"] += len(fake)
        return pd.concat(kept).sort_values(["mlbam", "season", "date"]).reset_index(drop=True)

    reg = P.register().drop(columns=_LATER_FACTS).copy()
    ahead = (reg.pro_first > at.last_season).to_numpy()             # a first season not yet complete on the day
    reg.loc[ahead, "pro_first"] = reg.pro_first[ahead] + rng.integers(1, 9, int(ahead.sum()))
    picks = P.draft_picks()
    held = np.array([P._draft_on_record(int(y), date) for y in picks.year])
    assert held[:int(held.sum())].all()                             # the picks are in year order: a clean cut
    aff = P.affiliates()
    ll, lf = P.league_lines(), P.league_fielding()
    per = P.persons().copy()
    labelled = per.pos.isin(_HITTER_LABELS).to_numpy()              # any label but "pitcher": another one at random
    per.loc[labelled, "pos"] = rng.choice(_HITTER_LABELS, int(labelled.sum()))
    files = P.game_files().copy()
    files["games"] = rng.integers(0, 200, len(files))               # how many games a season held in the end
    return {
        "player_lines": by_club(P.player_lines(), P.STAT_COLS),
        "player_fielding": by_club(P.player_fielding(), ["g"]),
        "game_lines": by_day(P.game_lines(), P.STAT_COLS),
        "game_fielding": by_day(P.game_fielding(), ["g"]),
        "game_files": files,
        "league_lines": ll[ll.season <= at.last_season].reset_index(drop=True),
        "league_fielding": lf[lf.season <= at.last_season].reset_index(drop=True),
        "affiliates": aff[aff.season <= keep_to].reset_index(drop=True),
        "draft_picks": picks[held].copy(),
        "draft_links": {k: m for k, m in links.items() if k < int(held.sum())},
        "register": reg,
        "persons": per,
    }


def _no_transactions():
    raise AssertionError("building a record opened the transaction file")


class Wrecked:
    """Run the layer inside wrecked copies of its tables, and put everything back afterwards.
    Unless keep_transactions, the transaction file fails when it is opened; with `until`, it is
    kept but holds no row dated after that day."""

    def __init__(self, tables: dict, keep_transactions: bool = False, until=None):
        self.tables, self.saved, self.keep_transactions, self.until = tables, {}, keep_transactions, until

    def __enter__(self):
        for name, value in self.tables.items():
            self.saved[name] = getattr(P, name)
            setattr(P, name, lambda value=value: value)
        self.transactions = sources.transactions
        if not self.keep_transactions:
            sources.transactions = _no_transactions
        elif self.until is not None:
            real, day = self.transactions, pd.Timestamp(self.until).strftime("%Y%m%d")
            sources.transactions = lambda: (lambda t: t[t.date.astype(str) <= day])(real())
        _clear()
        return self

    def __exit__(self, *exc):
        for name, fn in self.saved.items():
            setattr(P, name, fn)
        sources.transactions = self.transactions
        _clear()


def _same_features(a: dict, b: dict) -> bool:
    return list(a) == list(b) and all(x == y or (math.isnan(x) and math.isnan(y)) for x, y in zip(a.values(), b.values()))


def _first_difference(a, b) -> str:
    short = lambda v: (repr(v)[:117] + "...") if len(repr(v)) > 120 else repr(v)
    for f in dataclasses.fields(a):
        if getattr(a, f.name) != getattr(b, f.name):
            return f"{f.name}: {short(getattr(a, f.name))} became {short(getattr(b, f.name))}"
    return "nothing"


def _run_time_machine(cases: list, links: dict, undated: bool = False) -> tuple:
    """cases = [(name, pid, date, from club, identity, real record)]. Returns (failures, rows destroyed).
    undated: the UNDATED_TODATE machine (a man's totals with the club he is leaving are spared, and so is the
    transaction file)."""
    failures, destroyed = [], 0
    real_lines, real_games = P.player_lines(), P.game_lines()
    for date in sorted({c[2] for c in cases}):
        group = [c for c in cases if c[2] == date]
        at = calendar.locate(date)
        leaving = {}
        if undated:
            for name, pid, _d, a, ident, _s in group:
                if at.in_season:
                    assert leaving.get(ident.mlbam, P.org_id(a)) == P.org_id(a), "one man, two clubs, one day: not in this sample"
                leaving[ident.mlbam] = P.org_id(a)
        tables = wrecked_tables(date, leaving, links)
        ids = {c[4].mlbam for c in group}
        destroyed += int(real_lines.mlbam.isin(ids).sum()) - int(tables["player_lines"].mlbam.isin(ids).sum())
        destroyed += int(real_games.mlbam.isin(ids).sum()) - int(tables["game_lines"].mlbam.isin(ids).sum())
        with Wrecked(tables, keep_transactions=undated, until=date if undated else None):
            for name, pid, _d, a, ident, real in group:
                again = P.record(ident, name, pid, date, a)
                if again != real:
                    failures.append(f"{name} ({date.date()}): {_first_difference(real, again)}")
                elif not _same_features(P.features(real), P.features(again)) or P.describe(real) != P.describe(again):
                    failures.append(f"{name} ({date.date()}): the features or the printed record changed")
    return failures, destroyed


def test_records_survive_a_wrecked_future(sample):
    links = dict(P.draft_links())
    cases = sample
    if FULL:
        u = P.universe()
        u = u[u.mlbam.notna() & (u.date >= P.STATS_ERA_START)].drop_duplicates(["mlbam", "date"])
        cases = []
        for r in u.itertuples(index=False):
            pid = r.pid if isinstance(r.pid, str) else None
            ident = P.Identity(r.name, int(r.mlbam), r.how, bool(r.confirmed),
                               r.register_key if isinstance(r.register_key, str) else None, r.note, int(r.n_candidates))
            cases.append((r.name, pid, r.date, r.from_team, ident, P.record(ident, r.name, pid, r.date, r.from_team)))
    planted = PLANTED["rows"]
    failures, destroyed = _run_time_machine(cases, links)
    assert not failures, f"{len(failures)} of {len(cases)} records changed, for example: " + " | ".join(failures[:5])
    assert PLANTED["rows"] - planted > 1000, "no games were planted after the decision days"
    assert destroyed > 5 * len({c[4].mlbam for c in cases}), "the wrecking removed too little to prove anything"
    # the real tables are back
    assert "mlb_first" in P.register().columns and P.league_lines().season.max() == P.LAST_STATS
    assert sources.transactions is not _no_transactions and len(P.game_lines()) > 40000


def test_undated_lines_survive_their_own_time_machine(sample, monkeypatch):
    """With the owner's switch on: the in-season records of 1991-2004, each rebuilt where every
    season total of that season is destroyed except his own with the club he is leaving."""
    monkeypatch.setattr(P, "UNDATED_TODATE", True)
    cases = [(name, pid, date, a, ident, P.record(ident, name, pid, date, a)) for name, pid, date, a, ident, s in sample
             if s.current_due and s.season < P.FIRST_GAMELOG]
    assert len(cases) >= 10 and sum(c[5].current is not None and c[5].current.games > 0 for c in cases) >= 8
    failures, destroyed = _run_time_machine(cases, dict(P.draft_links()), undated=True)
    assert not failures, " | ".join(failures[:5])
    assert destroyed > 0


def test_the_time_machine_can_see_a_leak(sample):
    """The same machine, pointed at a record that DOES need the destroyed years: it must notice."""
    links = dict(P.draft_links())
    date, later = T("2009-12-16"), T("2011-12-16")
    group = [c for c in sample if c[2] == date]
    assert len(group) >= 5
    real_later = {c[0]: P.record(c[4], c[0], c[1], later, c[3]) for c in group}
    assert any(any(x.season > 2009 for x in s.lines) for s in real_later.values())
    with Wrecked(wrecked_tables(date, {}, links)):
        inside = {c[0]: P.record(c[4], c[0], c[1], later, c[3]) for c in group}
        assert P.league_lines().season.max() == 2009 and P.player_lines().season.max() == 2009
        assert "mlb_first" not in P.register().columns
    changed = [n for n in real_later if real_later[n] != inside[n]]
    assert len(changed) >= len(group) - 1, "records two years on should have lost their 2010 and 2011 lines"
    # a naive this-season line (the season total, or every dated game) is exactly what the wrecking breaks
    name, pid, d, a, ident, real = next(c for c in sample if c[0] == "Nick Solak")
    total = lambda: int(P.player_lines().query("mlbam == 669256 and season == 2019 and group == 'hitting'").g.sum())
    games = lambda: int(P.game_lines().query("mlbam == 669256 and group == 'hitting'").g.sum())
    def before_day():
        g = P.game_lines()
        return int(g[(g.mlbam == 669256) & (g.group == "hitting") & (g.date < d)].g.sum())
    month_on = P.record(ident, name, pid, d + pd.Timedelta(days=30), "TEX")     # a month on, leaving his new club
    assert (total(), games(), before_day()) == (115, 115, 85) and month_on.current.total.g > 10
    with Wrecked(wrecked_tables(d, {}, links)):
        assert total() != 115 and games() != 115 and before_day() == 85
        assert P.record(ident, name, pid, d, a) == real
        # a to-date line that looked a month past the day would have read the wreckage, and it shows
        assert P.record(ident, name, pid, d + pd.Timedelta(days=30), "TEX") != month_on
    assert (total(), games()) == (115, 115)
    # the label: a record that showed the person file's position would change, because in there the labels are
    # different for tens of thousands of men; only who is called a pitcher is the same
    labels = P.persons().pos.to_numpy().copy()
    with Wrecked(wrecked_tables(d, {}, links)):
        shuffled = P.persons().pos.to_numpy()
        assert (shuffled != labels).sum() > 10000 and ((shuffled == "P") == (labels == "P")).all()


def test_a_game_planted_after_the_day_changes_nothing_and_one_before_it_does(sample):
    """One game that never happened, with five home runs in it and 500 games at catcher, added to the
    real tables for a man traded on 13 July 2019: on the day, the day after, six weeks after."""
    name, pid, d, a, ident, real = next(c for c in sample if c[0] == "Nick Solak")
    g, f = P.game_lines(), P.game_fielding()
    last = g[(g.mlbam == 669256) & (g.group == "hitting") & (g.date < d)].iloc[[-1]]
    last_f = f[(f.mlbam == 669256) & (f.date < d)].iloc[[-1]]
    assert P._club_org()[(2019, int(last.club.iat[0]))] == P.org_id(a)           # a club of the organisation he is leaving

    def planted(day):
        x, y = last.copy(), last_f.copy()
        x["date"], y["date"] = day, day
        x[["g", "pa", "ab", "h", "hr"]] = [1, 5, 5, 5, 5]
        y["pos"], y["g"] = "C", 500
        return {"game_lines": pd.concat([g, x], ignore_index=True), "game_fielding": pd.concat([f, y], ignore_index=True)}

    for day in (d, d + pd.Timedelta(days=1), d + pd.Timedelta(days=42)):
        with Wrecked(planted(day), keep_transactions=True):
            assert len(P.game_lines()) == len(g) + 1
            assert P.record(ident, name, pid, d, a) == real, f"a game planted on {day.date()} reached the record"
    with Wrecked(planted(d - pd.Timedelta(days=1)), keep_transactions=True):     # ... and the machine can see: the day before
        seen = P.record(ident, name, pid, d, a)
    assert seen != real and seen.current.total.hr == real.current.total.hr + 5 and (real.position, seen.position) == ("2B", "C")
    assert len(P.game_lines()) == len(g)


@needs_data
def test_league_records_survive_a_wrecked_future():
    """The route the rating is fitted on: any minor leaguer's record when a season is over."""
    links = dict(P.draft_links())
    for season, seed in ((1993, 1), (2010, 2)):
        ids = random.Random(seed).sample(P.league_players(season), 60)
        real = {m: P.league_state(m, season) for m in ids}
        assert sum(len(s.lines) for s in real.values()) >= 60
        with Wrecked(wrecked_tables(T(season, 11, 1), {}, links, seed)):
            assert P.league_lines().season.max() == season
            bad = [m for m in ids if P.league_state(m, season) != real[m]]
        assert not bad, f"{len(bad)} of {len(ids)} league records changed after season {season}: {bad[:5]}"
    for m in ids[:10]:                                              # a record never holds a later season
        assert all(x.season <= 2010 for x in real[m].lines) and real[m].current is None
