"""The prospect rating (pipeline/prospect_value.py): what a minor leaguer was worth on the day.

Four groups of checks. They need the downloaded prospect data and the fitted constants
(`python -m pipeline.fit_prospects`); about two minutes, most of it identifying the 4,000
players the game can ask about.

1. THE WALL. prospect_value.py is decision side: it must not import, directly or through
   anything it imports, a module that knows how careers turned out (outcomes, realized,
   reveal) nor the fitting side (fit_prospects, fit, fit_market).

2. DIRECTION. All else equal, a younger player at the same level with the same record is
   never rated lower, and a better draft slot is never rated lower. Checked on real records
   (winter and in-season, hitters and pitchers, the stats model and the pedigree model) with
   exactly one fact changed.

3. THE SWITCHES. neutral={"risk"} rates him as certain to arrive; neutral={"age"} rates him as
   the usual age for his level; an unidentified player gets the average traded minor leaguer.

4. EVERY PLAYER. For every traded minor leaguer and Rule 5 pick in the universe: the outputs
   are finite, the chance is a chance, nothing is negative, the value by season adds up, nobody
   is rated above what the best band delivered, and the same holds for the neutralised ratings
   and for both readings (traded, the default, and league-wide).

5. SPEED AND REPEATABILITY. Thousands of ratings in seconds; the same record always gives the
   same rating.
"""
from __future__ import annotations

import dataclasses
import math
import time

import numpy as np
import pandas as pd
import pytest

from pipeline import fit, prospects, prospect_value as pv
from tests.test_no_leak import FUTURE_SIDE, _reachable

FITTING_SIDE = {"fit_prospects", "fit", "fit_market", "roster_fit", "backtest"}
LEAGUE_SEASONS = (1993, 2001, 2008, 2014)      # winters the direction checks draw real records from
EVERY = 40                                     # ... every 40th minor leaguer of each (about 450 records in all)


@pytest.fixture(scope="module")
def consts():
    c = fit.load()
    if "prospects" not in c:
        pytest.skip("constants.json has no 'prospects': run python -m pipeline.fit_prospects")
    return c


@pytest.fixture(scope="module")
def league(consts):
    """Real end-of-season records: every 40th minor leaguer of four winters."""
    out = []
    for season in LEAGUE_SEASONS:
        for m in prospects.league_players(season)[::EVERY]:
            out.append(prospects.league_state(m, season, era="stats"))
    return out


@pytest.fixture(scope="module")
def universe(consts):
    """The record of every traded minor leaguer and Rule 5 pick on his day."""
    return [prospects.state(r.name, r.pid, pd.Timestamp(r.date), r.from_team, r.to_team)
            for r in prospects.universe().itertuples(index=False)]


# ================================================================== 1. the wall
def test_the_rating_never_imports_the_future_or_the_fit():
    chains = _reachable("prospect_value")
    leaks = {m: " -> ".join(chains[m]) for m in (FUTURE_SIDE | FITTING_SIDE) if m in chains}
    assert not leaks, f"prospect_value reaches the wrong side: {leaks}"
    assert "prospects" in chains                      # and it does read the record


def test_the_fit_is_on_the_other_side():
    assert "players" in _reachable("fit_prospects")   # the fit may read careers; the wall above is what matters


def test_the_constants_are_there(consts):
    c = consts["prospects"]
    for key in ("shape", "stats", "calibration", "in_season", "spread", "comps", "usual", "pedigree", "unknown", "traded"):
        assert key in c, key
    for model in ("stats", "pedigree"):
        cal = c["calibration"][model]
        for raw, read in ((cal["chance"]["raw"], cal["chance"]["chance"]), (cal["value"]["raw"], cal["value"]["value"])):
            assert np.all(np.diff(raw) > 0) and np.all(np.diff(read) > 0)      # a table never turns an order round
        assert cal["chance"]["raw"][0] == 0.0 and cal["chance"]["raw"][-1] == 1.0
        assert cal["value"]["cap"] == cal["value"]["value"][-1] and cal["value"]["cap_players"] >= 75
        t = c["traded"][model]
        assert t["reach"][1] > 0 and t["value"][1] > 0 and "cap" not in t       # no cap on war6 any more
        if "bend" in t:                                  # flat above the knot, never falling
            assert t["bend"]["slope"] + t["value"][1] >= -1e-9
        assert set(t.get("reach_day", {})) <= set(pv.DAY_TERMS) and set(t.get("value_day", {})) <= set(pv.DAY_TERMS)
        # one reading per block of seasons, each fitted without that block (no trade rates itself)
        assert t["blocks"] and all(b["trades_left_out"] > 0 for b in t["blocks"])
        assert all(b["first"] <= b["last"] for b in t["blocks"])
    assert "era" in c and "traded_usual" in c and "all" in c["traded_usual"]
    assert set(c["stats"]) == {"hitter", "pitcher"}
    for role, names in (("hitter", pv.HITTER_TERMS), ("pitcher", pv.PITCHER_TERMS)):
        for part in ("reach", "value", "years"):
            assert set(c["stats"][role][part]) == set(names) | {f"level:{k}" for k in pv.LEVEL_KEY.values()}
    # the two lines whose direction the game states in words
    for role in ("hitter", "pitcher"):
        assert c["stats"][role]["reach"]["age"] < 0 and c["stats"][role]["value"]["age"] < 0
        assert c["stats"][role]["reach"]["pick"] < 0 and c["stats"][role]["value"]["pick"] < 0
    assert c["pedigree"]["reach"]["pick"] < 0 and c["pedigree"]["value"]["pick"] < 0


# ================================================================== 2. direction
def _capped(v: pv.ProspectValue, consts: dict) -> bool:
    """There is no cap on a traded rating any more (the value line is flat above its knot,
    which never turns an order round). Kept so the checks below read the same."""
    return False


def _younger(s: prospects.ProspectState, years: int = 1) -> prospects.ProspectState:
    return dataclasses.replace(s, season_age=s.season_age - years, age=None if s.age is None else s.age - years)


def _better_pick(s: prospects.ProspectState, to: int) -> prospects.ProspectState:
    return dataclasses.replace(s, draft=dataclasses.replace(s.draft, pick=to))


def test_younger_at_the_same_level_and_record_is_never_worse(consts, league, universe):
    checked = strictly = 0
    sample = league + [s for s in universe if s.resolved][::7]
    for s in sample:
        if s.season_age is None:
            continue
        base, young = pv.rate(s, consts), pv.rate(_younger(s), consts)
        assert young.war6 >= base.war6 - 1e-12, (s.name, s.date, base.war6, young.war6)
        assert young.p_reach >= base.p_reach - 1e-12
        if not _capped(young, consts):         # at the traded cap the value is cap / chance (see read_traded)
            assert young.war6_if_reached >= base.war6_if_reached - 1e-12
        checked += 1
        strictly += young.war6 > base.war6 or _capped(base, consts)
    assert checked > 500
    assert strictly > 0.9 * checked            # equal only where the age line is at its limit, or at the cap


def test_a_better_draft_slot_is_never_worse(consts, league, universe):
    checked = strictly = 0
    sample = league + [s for s in universe if s.resolved][::7]
    for s in sample:
        if s.draft is None or s.draft.pick <= 1:
            continue
        base = pv.rate(s, consts)
        for to in (max(s.draft.pick // 2, 1), 1):
            better = pv.rate(_better_pick(s, to), consts)
            assert better.war6 >= base.war6 - 1e-12, (s.name, s.date, s.draft.pick, to, base.war6, better.war6)
            assert better.p_reach >= base.p_reach - 1e-12
        checked += 1
        strictly += better.war6 > base.war6
    assert checked > 250
    assert strictly > 0.5 * checked            # equal once the draft is seven or more years back


def test_a_better_record_is_rated_higher(consts, league):
    """Not asked of every line, but the two a card will quote: a hitter's OPS index and a
    pitcher's strikeout index, raised on his latest season with nothing else changed."""
    checked = 0
    for s in league:
        if not s.lines or s.role is None:
            continue
        line = s.lines[0]
        t = line.total
        if s.role == "hitter" and t.ops_index is not None and t.pa >= 100:
            up = dataclasses.replace(t, ops_index=t.ops_index + 20)
        elif s.role == "pitcher" and t.pk_index is not None and t.outs >= 100:
            up = dataclasses.replace(t, pk_index=t.pk_index + 20)
        else:
            continue
        better = dataclasses.replace(s, lines=(dataclasses.replace(line, total=up),) + s.lines[1:])
        a, b = pv.rate(better, consts), pv.rate(s, consts)
        assert a.war6 > b.war6 or (_capped(b, consts) and a.war6 >= b.war6 - 1e-12), (s.name, s.season)
        checked += 1
    assert checked > 200


# ================================================================== 3. the switches
def test_risk_neutral_means_certain_to_arrive(consts, league, universe):
    for s in league[::3] + universe[::25]:
        base, sure = pv.rate(s, consts), pv.rate(s, consts, neutral=frozenset({"risk"}))
        assert sure.p_reach == 1.0
        assert sure.war6_if_reached == pytest.approx(base.war6_if_reached)
        assert sure.war6 == pytest.approx(base.war6_if_reached)
        assert sure.war6 >= base.war6 - 1e-12
        assert sum(sure.by_year) == pytest.approx(sure.war6)


def test_age_neutral_means_the_usual_age_for_his_level(consts, league):
    shape = consts["prospects"]["shape"]
    older = younger = 0
    for s in league:
        base = pv.rate(s, consts)
        if base.model != "stats" or s.season_age is None:
            continue
        flat = pv.rate(s, consts, neutral=frozenset({"age"}))
        level = next(k for k, v in pv.LEVEL_LABEL.items() if v == base.comps["level"])
        usual = shape["typical_age"][level]
        gap = (s.season_age - 1) - usual                 # his age last season against the usual age at his level
        same = pv.rate(_younger(s, int(gap)), consts)    # the same man at exactly the usual age
        assert flat.war6 == pytest.approx(same.war6), (s.name, s.season, gap)
        if gap > 0:
            assert flat.war6 > base.war6
            older += 1
        elif gap < 0:
            assert flat.war6 < base.war6
            younger += 1
        else:
            assert flat.war6 == pytest.approx(base.war6)
    assert older > 50 and younger > 50


def test_both_switches_together(consts, league):
    for s in league[::5]:
        both = pv.rate(s, consts, neutral=frozenset({"age", "risk"}))
        age = pv.rate(s, consts, neutral=frozenset({"age"}))
        assert both.p_reach == 1.0 and both.war6 == pytest.approx(age.war6_if_reached)


def test_an_unidentified_player_is_the_average_traded_minor_leaguer(consts, universe):
    unknown = consts["prospects"]["unknown"]
    lost = [s for s in universe if not s.resolved]
    assert lost, "the universe has no unidentified player to test with"
    for s in lost:
        v = pv.rate(s, consts)
        assert v.comps["rule"] == "unknown" and v.model == "pedigree"
        assert v.p_reach == pytest.approx(unknown["p_reach"])
        assert v.war6 == pytest.approx(unknown["p_reach"] * unknown["war6_if_reached"])
        assert pv.rate(s, consts, traded=False) == v       # already the traded average: one reading only
        assert v.typical_war6 == pytest.approx(v.war6)


def test_the_name_changes_nothing(consts, universe):
    """Only what is on the record is rated: a different name gives the same rating."""
    for s in [u for u in universe if u.resolved][::40]:
        a, b = pv.rate(s, consts), pv.rate(dataclasses.replace(s, name="Somebody Else"), consts)
        assert a == b


# ================================================================== 4. every player
def _sound(v: pv.ProspectValue) -> None:
    for x in (v.war6, v.p_reach, v.war6_if_reached, v.years_to, v.typical_war6, *v.by_year):
        assert isinstance(x, float) and math.isfinite(x) and x >= 0.0
    assert 0.0 <= v.p_reach <= 1.0
    assert v.war6 == pytest.approx(v.p_reach * v.war6_if_reached)
    assert len(v.by_year) == pv.SPREAD and sum(v.by_year) == pytest.approx(v.war6)
    assert v.model in ("stats", "pedigree")
    if v.comps["typical"] is not None:
        assert v.comps["typical"]["war6"] == v.typical_war6 and v.typical_war6 > 0.0


def test_every_player_in_the_universe_gets_a_sound_rating(consts, universe):
    c = consts["prospects"]
    rules = {"stats": 0, "pedigree": 0, "unknown": 0}
    in_season = 0
    for s in universe:
        v = pv.rate(s, consts)
        league = pv.rate(s, consts, traded=False)
        _sound(v)
        _sound(league)
        if v.comps["rule"] != "unknown":
            # nobody is rated above what the best band of players like him really delivered
            assert v.comps["reading"] == "traded" and league.comps["reading"] == "league"
            assert league.war6_if_reached <= c["calibration"][v.model]["value"]["cap"] + 1e-9
        rules[v.comps["rule"]] += 1
        assert (v.model == "stats") == (v.comps["rule"] == "stats")
        assert v.comps["in_season"] == (s.in_season and v.comps["rule"] == "stats")
        in_season += v.comps["in_season"]
        if v.comps["rule"] != "unknown":
            like = v.comps["like_him"]
            assert like["n"] > 0 and 0.0 <= like["reached"] <= 1.0
            assert all(m["times"] > 0 for m in v.comps["movers"])
        if s.era == "pedigree":
            assert v.model == "pedigree"                  # before the stats era nobody is rated on lines
    assert len(universe) > 4000
    assert rules["stats"] > 2500 and rules["pedigree"] > 1000 and in_season > 1000


def test_the_neutralised_ratings_are_sound_too(consts, universe):
    for s in universe[::4]:
        for neutral in ({"age"}, {"risk"}, {"age", "risk"}):
            for traded in (True, False):
                _sound(pv.rate(s, consts, neutral=frozenset(neutral), traded=traded))


def test_a_man_who_has_not_played_yet_is_rated_from_his_pedigree(consts, universe):
    """"Has not played yet" is a complete record (the data layer says so): he gets a real rating
    from age and draft slot, not the unknown player's average. And a to-date line marked
    partial is left out: he is rated on his record through last season."""
    waiting = [s for s in universe if getattr(s, "record_kind", "") == pv.NOT_PLAYED]
    assert waiting, "the universe has no player who had not played yet"
    for s in waiting:
        v = pv.rate(s, consts)
        _sound(v)
        assert v.model == "pedigree" and v.comps["rule"] == "pedigree" and "not played" in v.comps["basis"]
        if s.draft is not None and s.draft.pick > 1:
            assert pv.rate(_better_pick(s, 1), consts).war6 >= v.war6
    partial = [s for s in universe if s.resolved and s.todate_partial]
    for s in partial:
        record, folded = pv.as_rated(s)
        assert record is s and not folded
        assert "this season to date" not in pv.rate(s, consts).comps["basis"]


def test_the_traded_reading_keeps_the_order(consts, universe):
    """The traded reading pulls ratings together; among decisions of the same season (the same
    reading and era) and the same kind of day it must never turn the order of the chance or of
    the value round (both slopes are positive; above its knot the value line is flat)."""
    off = [s for s in universe[::5] if s.resolved and not s.in_season and s.era == "stats"]
    groups = {}
    for s in off:
        a, b = pv.rate(s, consts, traded=False), pv.rate(s, consts)
        if a.comps["rule"] == "stats":
            groups.setdefault(int(s.season), []).append((a, b))
    assert sum(len(g) for g in groups.values()) > 100
    low = []
    for pairs in groups.values():
        by_p = np.argsort([a.p_reach for a, _ in pairs], kind="stable")
        assert np.all(np.diff([pairs[i][1].p_reach for i in by_p]) >= -1e-12)
        by_v = np.argsort([a.war6_if_reached for a, _ in pairs], kind="stable")
        assert np.all(np.diff([pairs[i][1].war6_if_reached for i in by_v]) >= -1e-12)
        by_w = np.argsort([a.war6 for a, _ in pairs], kind="stable")
        low += [b.p_reach - a.p_reach for a, b in pairs if a.p_reach < 0.10]
    assert low and min(low) > 0            # a traded long shot arrives more often than his record says


def test_a_few_games_do_not_move_the_rating(consts, universe):
    """A to-date line is used only once it has real playing time (50 plate appearances or 45
    outs): with less, the man is rated on his record through last season. So on a real
    in-season trade day the rating with the to-date line's first few games equals the rating
    with none of them."""
    early = [s for s in universe if s.resolved and s.in_season and s.current is not None
             and s.current.games > 0 and s.current.total.pa < prospects.REAL_PA
             and s.current.total.outs < prospects.REAL_OUTS and not s.todate_partial]
    assert len(early) > 20
    for s in early[:60]:
        record, folded = pv.as_rated(s)
        assert record is s and not folded
        without = dataclasses.replace(s, current=None)
        a, b = pv.rate(s, consts), pv.rate(without, consts)
        assert abs(a.war6 - b.war6) <= 0.10 * max(b.war6, 1e-9) + 1e-12, (s.name, s.date, a.war6, b.war6)


def test_the_usual_traded_prospect_is_offered_beside_the_usual_minor_leaguer(consts, universe):
    """comps["typical_traded"] (the usual traded minor leaguer at his level) is the yardstick for
    a trade's "nothing special about him" switch; typical_war6 is the usual minor leaguer in the
    whole league, far below it."""
    rated = [pv.rate(s, consts) for s in universe[::25] if s.resolved]
    tt = [v.comps["typical_traded"] for v in rated]
    assert all(t is not None and t["war6"] > 0.5 for t in tt)
    assert np.mean([t["war6"] for t in tt]) > 2 * np.mean([v.typical_war6 for v in rated])
    for v in rated[:20]:
        assert abs(v.comps["typical_traded"]["war6"] - v.comps["typical_traded"]["p_reach"]
                   * v.comps["typical_traded"]["war6_if_reached"]) < 1e-3


def test_like_him_rises_band_by_band(consts):
    for model in ("stats", "pedigree"):
        rows = consts["prospects"]["comps"]["traded"][model]["rows"]
        assert all(b["mean_war6"] >= a["mean_war6"] for a, b in zip(rows, rows[1:]))


# ================================================================== 5. speed and repeatability
def test_thousands_of_ratings_in_seconds_and_always_the_same(consts, universe):
    sample = universe[:2000]
    start = time.perf_counter()
    first = [pv.rate(s, consts) for s in sample]
    took = time.perf_counter() - start
    assert took < 20.0, f"{len(sample)} ratings took {took:.1f} s"
    assert [pv.rate(s, consts) for s in sample[::20]] == first[::20]
