"""The prospect data layer (pipeline/prospects.py): the dated record of a minor leaguer.

Five groups of checks.

1. PARSING. Small made-up files in the shape MLB's service returns are parsed and compared
   with what was put in: level codes, the Mexican League's half-seasons, multi-club total rows,
   and the permitted fields of a person record. Needs no downloaded data.

2. THE TABLES. Each loader returns the columns its docstring promises, keyed as promised. The
   person table holds NONE of the later facts (debut date, last-played date, "active", ...),
   although the raw files do. The holes the module says the source has are really there.
   A league's own combined line scores exactly 100 on every index.

3. WHO IS WHO. Identity cases that can be checked by eye against the transaction file, the
   register and the club lists; a name that cannot be settled stays unknown.

4. THE RECORD. Hand-checkable records; this season to date holds only the lines with the
   organisation a man is leaving; nothing on a record is dated after the decision; the two
   routes to a record (by club for a traded player, by league for everybody) agree.

5. THE TIME MACHINE. For a fixed sample of minor leaguers and dates across thirty years
   (winter and mid-season, both eras, both ways of being identified), a second copy of the
   data is built in which everything dated after the decision is destroyed, and each record is
   built again inside it. It must come out IDENTICAL, field for field.

   What the wrecked copy destroys:
     * season lines and games by position of later seasons: deleted, in the one-player tables
       and in the every-minor-leaguer tables (so later league averages are gone too);
     * the lines of the season in progress with any club that is NOT an affiliate of the
       organisation the man is leaving (another organisation's clubs, clubs of unknown
       parent): half deleted, half overwritten with nonsense;
     * for an in-season decision, the league's own totals for that season (they were not
       known on the day): deleted;
     * club lists of later seasons and draft lists not yet held on the day: deleted;
     * the register's later facts: last professional season and big-league seasons are
       removed from the table altogether, and a first professional season that still lay
       ahead on the day is replaced with a different later year.
   What is left intact, and why (the documented exceptions):
     * who the man is. Identification may use later seasons (which organisation did this
       name play for after the move); it is done before the wrecking and handed in, and so
       are the links between a draft pick filed under an id of its own and its player;
     * the person file's primary position (the game's standing exception "a not-yet-debuted
       player's position"); the record shows it only as C / IF / OF;
     * the transaction file. The record-builder reads one later row from it: a return to
       the club a man left before that season is over, which can only take a to-date line
       away. tests/test_no_leak.py and tests/test_roster.py delete later transactions, so
       the few trades with such a return must be kept out of the question pool
       (prospects.returned_later says which);
     * the season calendar.

The whole file runs in under a minute. Set FLEECED_LEAK_FULL=1 to put every identified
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

T = pd.Timestamp
FULL = os.environ.get("FLEECED_LEAK_FULL") == "1"
HAVE_DATA = (fp.LEAGUE_INDEX.exists() and any(fp.CHADWICK.glob("people-*.csv"))
             and (fp.MLBAM / "people" / "669256_hitting.json").exists())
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


@needs_data
def test_a_record_checked_by_hand():
    """Nick Solak, traded by Tampa Bay to Texas on 13 July 2019."""
    s = P.state("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX")
    assert (s.era, s.season, s.in_season) == ("stats", 2019, True)
    assert s.age == 24.5 and s.age_source == "register"
    assert (s.role, s.role_source, s.position, s.position_source) == ("hitter", "lines", "2B", "fielding")
    assert s.draft_status == "drafted" and s.times_drafted == 1
    assert (s.draft.year, s.draft.round, s.draft.pick, s.draft.team, s.draft.school_kind) == (2016, "2", 62, "NYA", "four-year college")
    assert (s.first_pro_season, s.pro_seasons) == (2016, 4)
    assert [(x.season, x.seasons_ago, x.total.g, x.total.pa) for x in s.lines] == [(2018, 1, 126, 565), (2017, 2, 130, 538),
                                                                                  (2016, 3, 64, 279)]
    assert all(not x.to_date and x.baseline_season == x.season for x in s.lines)
    assert s.todate_ok is True and not s.todate_partial and s.current.to_date and s.current.seasons_ago == 0
    # this season to date: his 85 games for Tampa Bay's Triple-A club and NOT the 30 he then played for Texas's
    raw = _raw_games(669256, "hitting", 2019)
    tb = [c for c in raw if P._club_org()[(2019, c)] == P.org_id("TBA")]
    tx = [c for c in raw if P._club_org()[(2019, c)] == P.org_id("TEX")]
    assert len(tb) == 1 and len(tx) == 1 and raw[tb[0]] == 85 and raw[tx[0]] == 30
    assert (s.current.total.g, s.current.total.pa, s.current.total.level) == (85, 349, None)
    assert [p.level for p in s.current.parts] == [P.TRIPLE_A]
    assert s.current.baseline_season == 2018                       # measured against the league's LAST season
    assert s.note == "season lines on record" and s.gaps == ()


@needs_data
def test_to_date_holds_only_the_lines_with_the_club_he_is_leaving():
    # Jose Gomez went from Colorado to Philadelphia on 26 July 2017 and played for both that season
    s = P.state("Jose Gomez", None, T("2017-07-26"), "COL", "PHI")
    raw = _raw_games(650506, "hitting", 2017)
    col = sum(g for c, g in raw.items() if P._club_org()[(2017, c)] == P.org_id("COL"))
    phi = sum(g for c, g in raw.items() if P._club_org()[(2017, c)] == P.org_id("PHI"))
    assert col == 81 and phi == 24
    assert s.todate_ok and s.current.total.g == 81
    # asked the other way round (as if Philadelphia were trading him that day) the other lines are the ones read
    back = P.record(s.identity, "Jose Gomez", None, T("2017-07-26"), "PHI")
    assert back.current.total.g == 24
    assert back.lines == s.lines                                   # completed seasons do not depend on the club


@needs_data
def test_to_date_is_withheld_when_it_cannot_be_split():
    # David Cortes: Atlanta to Colorado on 30 July 1998, and back to Atlanta on 19 August
    s = P.state("David Cortes", "corteda01", T("1998-07-30"), "ATL", "COL")
    assert s.current_due and s.todate_ok is False and s.current is None and "returns him" in s.todate_note
    assert [x.season for x in s.lines] == [1997, 1996]             # the completed seasons are still there
    assert P.returned_later("David Cortes", "corteda01", T("1998-07-30"), "ATL")
    # ... and on the day he went back, his line with Colorado is clean but short
    s = P.state("David Cortes", "corteda01", T("1998-08-19"), "COL", "ATL")
    assert s.todate_ok and s.todate_partial and s.current.total.pg == 6 and "30 Jul 1998" in s.todate_note
    # Jeff Darwin: Seattle to Florida on 27 June 1993, back to Seattle in November, after the season:
    # every game of his 1993 total with Seattle's club was played before the move
    assert not P.returned_later("Jeff Darwin", "darwije01", T("1993-06-27"), "SEA")
    s = P.state("Jeff Darwin", "darwije01", T("1993-06-27"), "SEA", "FLO")
    assert s.todate_ok and (s.current.total.pg, s.current.total.outs) == (27, 109)
    # a club that is not one of the organisations
    ident = P.resolve("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX")
    s = P.record(ident, "Nick Solak", "solakni01", T("2019-07-13"), "Jalisco")
    assert s.todate_ok is False and s.current is None and "not one of the major-league organisations" in s.todate_note
    assert len(s.lines) == 3


@needs_data
def test_a_club_of_unknown_parent_never_enters_a_to_date_line():
    # Kevin Castleberry, Atlanta to the White Sox on 6 May 1991: his 1991 lines are with two White Sox clubs
    # and one club whose parent the lists do not give. None is Atlanta's, so the to-date line is empty.
    s = P.state("Kevin Castleberry", None, T("1991-05-06"), "ATL", "CHA")
    assert P.unplaced_rows(443570, 1991) == 1
    assert s.todate_ok and s.current is not None and s.current.games == 0 and s.current.parts == ()
    assert [x.season for x in s.lines] == [1990, 1989]
    assert any("1989" in g for g in s.gaps)                        # and the record says 1989 is an incomplete season


@needs_data
def test_no_to_date_line_out_of_season_and_none_in_the_pedigree_era():
    s = P.state("Kyle Drabek", "drabeky01", T("2009-12-16"), "PHI", "TOR")
    assert not s.in_season and not s.current_due and s.current is None and s.todate_ok is None
    assert [x.season for x in s.lines] == [2009, 2008, 2007] and s.season == 2010
    s = P.state("Steve Henderson", "hendest01", T("1977-06-15"), "CIN", "NYN")
    assert s.era == "pedigree" and s.in_season and not s.current_due and s.lines == () and s.current is None
    assert s.seasons_played == 0 and s.career_top_level is None and s.gaps == ()
    assert s.age is not None and s.role == "hitter" and s.position in ("C", "IF", "OF")   # never LF / CF / RF / DH
    # the same man, same date, with the era forced (the rating's fitting may; a card may not)
    ident = P.resolve("Dave Martinez", None, T("1990-12-04"), "CAL", "BAL")
    late = P.record(ident, "Dave Martinez", None, T("1990-12-04"), "CAL")
    early = P.record(ident, "Dave Martinez", None, T("1990-10-31"), "CAL")
    assert late.era == "stats" and early.era == "pedigree"
    assert len(late.lines) > 0 and early.lines == ()


@needs_data
def test_a_first_season_still_ahead_is_not_on_the_record():
    r, ids = P.register(), P._register_ids()[1]
    # Garrett Stallings: drafted in 2019, traded on 2 December 2020; the register has his first season as 2021
    assert r.pro_first.iat[ids[668831]] == 2021
    s = P.state("Garrett Stallings", None, T("2020-12-02"), "ANA", "BAL")
    assert s.resolved and s.first_pro_season is None and s.pro_seasons is None and s.lines == ()
    assert s.draft_status == "drafted" and s.draft.year == 2019
    assert any("2020" in g for g in s.gaps)
    # Jeff Hoffman: first professional season 2015, traded on 28 July 2015 with games already on record
    assert r.pro_first.iat[ids[656546]] == 2015
    s = P.state("Jeff Hoffman", "hoffmje02", T("2015-07-28"), "TOR", "COL")
    assert s.current.games > 0 and (s.first_pro_season, s.pro_seasons) == (2015, 1)
    # Fernando Tatis: signed in 2015, traded on 4 June 2016 before he had played a professional game
    assert r.pro_first.iat[ids[665487]] == 2016
    s = P.state("Fernando Tatis", "tatisfe02", T("2016-06-04"), "CHA", "SDN")
    assert s.todate_ok and s.current.games == 0 and s.first_pro_season is None and s.lines == ()


@needs_data
def test_a_draft_is_not_on_the_record_before_it_was_held():
    # Nick Solak was drafted in June 2016 and played 64 games that summer. Asked about him in the
    # winter before and the winter after (hypothetical dates: record() takes the man as identified):
    ident = P.resolve("Nick Solak", "solakni01", T("2019-07-13"), "TBA", "TEX")
    before = P.record(ident, "Nick Solak", "solakni01", T("2016-03-01"), "NYA")
    assert before.draft is None and before.times_drafted == 0 and before.draft_status == "not drafted"
    assert before.lines == () and before.first_pro_season is None and before.seasons_played == 0
    assert before.note == "no minor-league games on record before this date"
    after = P.record(ident, "Nick Solak", "solakni01", T("2016-12-01"), "NYA")
    assert after.draft is not None and after.draft.year == 2016 and after.draft_status == "drafted"
    assert after.draft.age == 21.4 and [(x.season, x.total.g) for x in after.lines] == [(2016, 64)]
    assert (after.first_pro_season, after.pro_seasons, after.seasons_played) == (2016, 1, 1)
    assert before.age < after.age and (before.bats, before.throws) == (after.bats, after.throws)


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
        if s.position_source == "primary position" and s.role == "hitter":
            assert s.position in ("C", "IF", "OF")
        assert s.current_due == (s.era == "stats" and s.in_season and s.resolved)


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
        assert all(x.seasons_ago <= P.SEASONS_SHOWN for x in folded.lines) and folded.age == s.age
        f = P.features(folded)
        assert f["s1_to_date"] == 1.0 and f["s0_played"] == 0.0 and f["s1_g"] == float(s.current.total.g)
    assert done >= 20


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


def wrecked_tables(date: pd.Timestamp, leaving: dict, links: dict, seed: int = 0) -> dict:
    """Copies of the layer's tables in which everything dated after `date` is destroyed (see the
    top of this file for the list). leaving = {MLB id: the organisation id he is leaving}, for
    the men whose records will be rebuilt; links = prospects.draft_links() from the real data.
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
            future = (d.season == at.season).to_numpy() & (org != his)      # not provably before the move
            drop = future & (rng.random(len(d)) < 0.5)
            junk = future & ~drop
            d.loc[junk, numbers] = rng.integers(0, 700, (int(junk.sum()), len(numbers)))
            d = d[~drop]
        return d.reset_index(drop=True)

    reg = P.register().drop(columns=_LATER_FACTS).copy()
    ahead = (reg.pro_first > at.last_season).to_numpy()             # a first season not yet complete on the day
    reg.loc[ahead, "pro_first"] = reg.pro_first[ahead] + rng.integers(1, 9, int(ahead.sum()))
    picks = P.draft_picks()
    held = np.array([P._draft_on_record(int(y), date) for y in picks.year])
    assert held[:int(held.sum())].all()                             # the picks are in year order: a clean cut
    aff = P.affiliates()
    ll, lf = P.league_lines(), P.league_fielding()
    return {
        "player_lines": by_club(P.player_lines(), P.STAT_COLS),
        "player_fielding": by_club(P.player_fielding(), ["g"]),
        "league_lines": ll[ll.season <= at.last_season].reset_index(drop=True),
        "league_fielding": lf[lf.season <= at.last_season].reset_index(drop=True),
        "affiliates": aff[aff.season <= keep_to].reset_index(drop=True),
        "draft_picks": picks[held].copy(),
        "draft_links": {k: m for k, m in links.items() if k < int(held.sum())},
        "register": reg,
    }


class Wrecked:
    """Run the layer inside wrecked copies of its tables, and put everything back afterwards."""

    def __init__(self, tables: dict):
        self.tables, self.saved = tables, {}

    def __enter__(self):
        for name, value in self.tables.items():
            self.saved[name] = getattr(P, name)
            setattr(P, name, lambda value=value: value)
        _clear()
        return self

    def __exit__(self, *exc):
        for name, fn in self.saved.items():
            setattr(P, name, fn)
        _clear()


def _same_features(a: dict, b: dict) -> bool:
    return list(a) == list(b) and all(x == y or (math.isnan(x) and math.isnan(y)) for x, y in zip(a.values(), b.values()))


def _first_difference(a, b) -> str:
    short = lambda v: (repr(v)[:117] + "...") if len(repr(v)) > 120 else repr(v)
    for f in dataclasses.fields(a):
        if getattr(a, f.name) != getattr(b, f.name):
            return f"{f.name}: {short(getattr(a, f.name))} became {short(getattr(b, f.name))}"
    return "nothing"


def _run_time_machine(cases: list, links: dict) -> tuple:
    """cases = [(name, pid, date, from club, identity, real record)]. Returns (failures, rows destroyed)."""
    failures, destroyed = [], 0
    real_lines = P.player_lines()
    for date in sorted({c[2] for c in cases}):
        group = [c for c in cases if c[2] == date]
        at = calendar.locate(date)
        leaving = {}
        for name, pid, _d, a, ident, _s in group:
            if at.in_season:
                assert leaving.get(ident.mlbam, P.org_id(a)) == P.org_id(a), "one man, two clubs, one day: not in this sample"
            leaving[ident.mlbam] = P.org_id(a)
        tables = wrecked_tables(date, leaving, links)
        ids = {c[4].mlbam for c in group}
        destroyed += int(real_lines.mlbam.isin(ids).sum()) - int(tables["player_lines"].mlbam.isin(ids).sum())
        with Wrecked(tables):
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
    failures, destroyed = _run_time_machine(cases, links)
    assert not failures, f"{len(failures)} of {len(cases)} records changed, for example: " + " | ".join(failures[:5])
    assert destroyed > 5 * len({c[4].mlbam for c in cases}), "the wrecking removed too little to prove anything"
    # the real tables are back
    assert "mlb_first" in P.register().columns and P.league_lines().season.max() == P.LAST_STATS


def test_the_time_machine_can_see_a_leak(sample):
    """The same machine, pointed at a record that DOES need the destroyed years: it must notice."""
    links = dict(P.draft_links())
    date, later = T("2009-12-16"), T("2011-12-16")
    group = [c for c in sample if c[2] == date]
    assert len(group) >= 5
    real_later = {c[0]: P.record(c[4], c[0], c[1], later, c[3]) for c in group}
    assert any(any(x.season > 2009 for x in s.lines) for s in real_later.values())
    with Wrecked(wrecked_tables(date, {c[4].mlbam: P.org_id(c[3]) for c in group}, links)):
        inside = {c[0]: P.record(c[4], c[0], c[1], later, c[3]) for c in group}
        assert P.league_lines().season.max() == 2009 and P.player_lines().season.max() == 2009
        assert "mlb_first" not in P.register().columns
    changed = [n for n in real_later if real_later[n] != inside[n]]
    assert len(changed) >= len(group) - 1, "records two years on should have lost their 2010 and 2011 lines"
    # and a naive this-season line (every club that season) is exactly what the wrecking breaks
    name, pid, d, a, ident, real = next(c for c in sample if c[0] == "Nick Solak")
    naive = lambda: int(P.player_lines().query("mlbam == 669256 and season == 2019 and group == 'hitting'").g.sum())
    before = naive()
    with Wrecked(wrecked_tables(d, {ident.mlbam: P.org_id(a)}, links)):
        assert naive() != before and P.record(ident, name, pid, d, a) == real
    assert before == 115 and naive() == 115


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
