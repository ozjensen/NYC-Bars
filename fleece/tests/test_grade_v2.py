"""Grade v2: the seven inputs, the club's needs, rated minor leaguers, verdicts, chips and what-ifs.

Run:  pytest tests/test_grade_v2.py     (about a minute: a few depth charts and prospect records are built)
"""
import dataclasses
import itertools

import numpy as np
import pandas as pd
import pytest

from pipeline import context, control, fit, grade, moves, players, pool, prospects, prospect_value, projection, roster

T = pd.Timestamp


@pytest.fixture(scope="module")
def consts():
    return fit.load()


@pytest.fixture(scope="module")
def trades():
    rows = pool.identities()
    out = {}
    for tr in moves.trades():
        if tr.tid in (62987, 62558, 63991, 63985, 71001, 63790, 62497, 62020):
            pool.attach_identities(tr, rows)
            out[tr.tid] = tr
    return out


# ------------------------------------------------------------------ the neutral switches
def test_an_average_regular_switched_to_ordinary_is_unchanged(consts):
    """talent off puts the average regular's RATE in place of a man's own; for a man whose own rate is the
    average, nothing changes (playing time, age path and the in-season share are his own either way)."""
    book = players.book()
    for pid, date in (("piazzmi01", T("1998-05-22")), ("mcgrifr01", T("1993-07-18")), ("maddugr01", T("1993-01-05"))):
        st = book.state(pid, date, None, None)
        own = projection.talent_rate(st, consts)
        c2 = dict(consts, talent={**consts["talent"], st.kind: own})
        for age, face in ((False, False), (True, False)):
            a = grade.ordinary_projection(st, 4, c2, neutral_age=age, face_value=face)
            b = projection.project(st, 4, consts, neutral_age=age, face_value=face)
            assert np.allclose(a, b, atol=1e-9), (pid, a, b)


def test_neutralising_everything_twice_changes_nothing(trades, consts):
    tr = trades[62558]
    side = "ATL"
    club = context.club(side, tr.date, consts)
    every = frozenset(grade.TRADE_FACTORS)
    memo = grade._Memo()
    once = grade._trade_generic(tr, side, club, consts, every, memo)[0]
    twice = grade._trade_generic(tr, side, club, consts, frozenset(list(every) + list(every)), grade._Memo())[0]
    assert once == pytest.approx(twice, abs=1e-12)
    g = grade.grade_trade(tr, side, consts)
    again = grade.grade_trade(tr, side, consts)
    assert g.net == again.net and g.deltas == again.deltas and g.chips == again.chips


def test_money_off_means_production_only(trades, consts):
    tr = trades[63991]
    side = tr.teams[0]
    club = context.club(side, tr.date, consts)
    memo = grade._Memo()
    for a in tr.assets:
        v = grade.value_asset(a, tr.date, club, consts, frozenset({"money"}), memo)
        assert all(c == 0.0 for c in v.cost)


def test_control_off_leaves_minor_leaguers_alone(trades, consts):
    tr = trades[63991]
    side = tr.teams[0]
    club = context.club(side, tr.date, consts)
    memo = grade._Memo()
    for a in tr.assets:
        if a.kind == "minor":
            v0 = grade.value_asset(a, tr.date, club, consts, frozenset(), memo)
            v1 = grade.value_asset(a, tr.date, club, consts, frozenset({"control"}), memo)
            assert v0.basis == "rating" and v0.value == v1.value


# ------------------------------------------------------------------ minor leaguers
def _fake_rating(by_year, typical):
    war6 = float(sum(by_year))
    return prospect_value.ProspectValue(war6=war6, p_reach=0.5, war6_if_reached=war6 / 0.5, years_to=2.0,
                                        by_year=tuple(by_year), model="stats", comps={}, typical_war6=typical)


def test_a_prospect_rated_exactly_average_has_no_talent_delta(trades, consts, monkeypatch):
    tr = trades[63991]
    side = tr.teams[0]
    club = context.club(side, tr.date, consts)
    a = next(x for x in tr.assets if x.kind == "minor")
    real = prospect_value.rate

    def average(st, c, neutral=frozenset(), traded=True):
        pv = real(st, c, neutral=neutral, traded=traded)
        comps = dict(pv.comps, typical_traded=dict(pv.comps.get("typical_traded") or {}, war6=pv.war6))
        return dataclasses.replace(pv, comps=comps)
    monkeypatch.setattr(prospect_value, "rate", average)
    v0 = grade.value_minor(a, tr.date, club, consts, frozenset())
    v1 = grade.value_minor(a, tr.date, club, consts, frozenset({"talent"}))
    assert v0.value == pytest.approx(v1.value, abs=1e-12)


def test_a_minor_leaguers_value_worked_by_hand(trades, consts, monkeypatch):
    """by_year -> (wins, cost) by season, worked by hand: an average club (every multiplier 1), a rating of
    0.5 WAR in each of seasons 2 and 3 (counting the decision season as 0), and the era's cost share."""
    tr = trades[63991]
    a = next(x for x in tr.assets if x.kind == "minor")
    club = context.average_club(2008, consts)
    by = [0.0, 0.0, 0.5, 0.5] + [0.0] * 8
    monkeypatch.setattr(prospect_value, "rate", lambda st, c, neutral=frozenset(), traded=True: _fake_rating(by, 0.4))
    v = grade.value_minor(a, tr.date, club, consts)
    s2 = control.prospect_cost_share(tr.date, club.season + 2, consts)
    s3 = control.prospect_cost_share(tr.date, club.season + 3, consts)
    hand = 0.92 ** 2 * (0.5 - s2 * 0.5) + 0.92 ** 3 * (0.5 - s3 * 0.5)
    assert v.value == pytest.approx(hand, abs=1e-12)
    assert v.cost[2] == pytest.approx(s2 * 0.5) and v.proj[2] == 0.5
    # talent off: the usual TRADED player of his kind (here no traded table: typical_war6 = 0.4) spread the same
    # way -> 0.2 in each season
    vt = grade.value_minor(a, tr.date, club, consts, frozenset({"talent"}))
    assert vt.proj[2] == pytest.approx(0.2) and vt.proj[3] == pytest.approx(0.2)
    # money off: no cost
    vm = grade.value_minor(a, tr.date, club, consts, frozenset({"money"}))
    assert vm.value == pytest.approx(0.92 ** 2 * 0.5 + 0.92 ** 3 * 0.5)


def test_an_unidentified_minor_leaguer_is_the_flat_token(consts):
    a = moves.Asset(kind="minor", pid=None, name="Nobody Known", from_team="NYN", to_team="FLO")
    club = context.average_club(2001, consts)
    v = grade.value_minor(a, T("2001-01-10"), club, consts)
    tok = consts["tokens"]["minor"]
    share = control.prospect_cost_share(T("2001-01-10"), club.season, consts)
    assert v.basis == "token"
    assert v.value == pytest.approx(tok["war"] * (1 - share) * 0.92 ** int(tok["arrives_in"]))


# ------------------------------------------------------------------ need
def _need_delta(m, club, rc):
    story = {"fit": m.fit, "typical": grade.typical_vec(m, rc)}
    return grade.fit_term(story, club, frozenset()) - grade.fit_term(story, club, frozenset({"need"}))


def test_need_is_zero_when_my_fit_is_the_typical_clubs(consts):
    club = context.average_club(2001, consts)
    story = {"fit": [-0.2, -0.1, 0.05], "typical": [-0.2, -0.1, 0.05]}
    assert grade.fit_term(story, club, frozenset()) - grade.fit_term(story, club, frozenset({"need"})) == 0.0


def test_need_pushes_toward_yes_at_an_empty_position_and_toward_no_behind_a_better_man(consts):
    """A hitter added where the club has nobody who can play the position comes out ABOVE the typical club;
    a modest hitter added where the club has a better man comes out below it."""
    team, date = "ATL", T("1996-03-15")
    rc = consts["roster"]
    club = context.club(team, date, consts)
    c = roster.chart(team, date, consts)
    strengths = sorted(roster.FIELD, key=lambda s: -c.slots[s].value)
    pos = strengths[0]                                   # the club's best position
    # empty it: every man who could play there goes out first (as the club's earlier moves of the day)
    gone = [e.pid for e in c.entries if e.kind == "H" and (pos in e.elig or pos in e.reach or e.pos == pos)]
    newman = roster.Piece(pid=None, proj=[3.0, 3.0, 3.0], kind="H", pos=pos)
    m_empty = roster.marginal(team, date, add=[newman], consts=consts, also=[("out", p) for p in gone])
    m_full = roster.marginal(team, date, add=[roster.Piece(pid=None, proj=[1.0, 1.0, 1.0], kind="H", pos=pos)],
                             consts=consts)
    assert m_empty.added[0]["slot"] == pos and m_full.added[0]["regular"] is False
    assert _need_delta(m_empty, club, rc) > 0
    assert _need_delta(m_full, club, rc) < 0


def test_a_trades_need_delta_is_fit_minus_typical(trades, consts):
    tr = trades[62987]
    g = grade.grade_trade(tr, "NYN", consts)
    assert g.need["ok"]
    assert g.deltas["need"] == pytest.approx(g.fit - g.fit_typical, abs=1e-12)
    assert g.net == pytest.approx(g.generic + g.fit, abs=1e-12)
    # stored for the next stage, with no names anywhere
    def names(x):
        if isinstance(x, dict):
            return ("name" in x) or any(names(v) for v in x.values())
        if isinstance(x, list):
            return any(names(v) for v in x)
        return False
    assert not names(g.need)
    assert set(g.need["before"]["slots"]) >= set(roster.FIELD)
    for s in ("DH", "RP"):
        if s in g.need["before"]["slots"]:
            assert g.need["before"]["slots"][s]["soft"]


# ------------------------------------------------------------------ verdicts, key factors, chips, what-ifs
def test_verdict_is_monotonic_in_net(consts):
    for kind in ("trade", "fa", "rule5"):
        for size in (0.0, 1.0, 3.0, 10.0):
            v = [grade.verdict_from(x, size, consts, kind) for x in np.linspace(-20, 20, 801)]
            assert all(a >= b for a, b in zip(v, v[1:]))
            assert v[0] == 3 and v[-1] == 0


def test_chips_hold_both_directions_when_both_exist():
    rng = np.random.default_rng(3)
    for i in range(3000):
        deltas = {f: float(x) for f, x in zip(grade.TRADE_FACTORS, rng.normal(0, 1, 7) * rng.choice([0, 1], 7))}
        keys = grade.key_factors(deltas)
        chips = grade.pick_chips(deltas, keys, grade.TRADE_FACTORS, seed=i)
        assert len(chips) == 4 and len(set(chips)) == 4 and set(keys) <= set(chips)
        if any(v > 1e-9 for v in deltas.values()) and any(v < -1e-9 for v in deltas.values()):
            assert any(deltas[c] > 1e-9 for c in chips) and any(deltas[c] < -1e-9 for c in chips), (deltas, chips)
        assert chips == grade.pick_chips(deltas, keys, grade.TRADE_FACTORS, seed=i)     # stable


def test_what_if_matches_a_direct_recomputation(trades, consts):
    tr = trades[62558]
    for side in tr.teams:
        g = grade.grade_trade(tr, side, consts)
        club = context.club(side, tr.date, consts)
        for f in grade.TRADE_FACTORS:
            neutral = frozenset({f})
            alt = grade._trade_generic(tr, side, club, consts, neutral, grade._Memo(), g.extra["talent_level"])[0] + \
                grade.fit_term(g.need, club, neutral)
            assert g.net - g.deltas[f] == pytest.approx(alt, abs=1e-9)
            assert g.what_if[f] == grade.verdict_from(alt, g.extra["spread"], consts, "trade")


def test_talent_switched_off_makes_the_big_leaguers_equally_good(trades, consts):
    """Both sides hold a big leaguer: with talent off every one of them is worth the same in a full first
    season (the deal's average projection). Only one side does: he becomes an average regular."""
    seen = set()
    for tid in (62558, 71001, 63790, 62497, 62020):
        tr = trades[tid]
        for side in tr.teams:
            g = grade.grade_trade(tr, side, consts, need=False)
            level, basis = g.extra["talent_level"], g.extra["talent_basis"]
            seen.add(basis)
            mlb = [v for v in g.gets + g.gives if v.kind == "mlb"]
            both = any(v.kind == "mlb" for v in g.gets) and any(v.kind == "mlb" for v in g.gives)
            assert basis == ("deal" if both else "regular")
            if not both:
                assert level == grade.REGULAR_WAR
            club = context.club(side, tr.date, consts)
            for v in mlb:
                left = 1.0 - projection.inputs_from_state(v.state).frac
                if left < 0.1:
                    continue
                off = grade.value_asset(v.asset, tr.date, club, consts, frozenset({"talent"}), grade._Memo(), level)
                assert off.proj[0] / left == pytest.approx(level, abs=1e-9), (tid, side)
            if both:
                own = [v.proj[0] / (1.0 - projection.inputs_from_state(v.state).frac) for v in mlb
                       if 1.0 - projection.inputs_from_state(v.state).frac >= 0.1]
                if len(own) == len(mlb):
                    assert level == pytest.approx(float(np.mean(own)), abs=1e-9)
    assert "deal" in seen


def test_each_inputs_effect_splits_by_man_and_adds_up(trades, consts):
    """Grade.parts: the pieces of one input (every man, and the roster fit) add up to that input's delta."""
    for tid in (62558, 71001, 63790):
        tr = trades[tid]
        for side in tr.teams:
            g = grade.grade_trade(tr, side, consts)
            assert set(g.parts) == set(grade.TRADE_FACTORS)
            for f, part in g.parts.items():
                assert len(part["gets"]) == len(g.gets) and len(part["gives"]) == len(g.gives)
                assert sum(part["gets"]) + sum(part["gives"]) + part["fit"] == pytest.approx(g.deltas[f], abs=1e-9)
            assert all(abs(x) < 1e-12 for x in g.parts["need"]["gets"] + g.parts["need"]["gives"])


def test_the_stored_pool_carries_the_split(consts):
    from pipeline import pool
    n = 0
    for d in pool.load():
        if d.kind != "trade" or not d.ok:
            continue
        g = d.grade
        n += 1
        for f, part in g.parts.items():
            assert sum(part["gets"]) + sum(part["gives"]) + part["fit"] == pytest.approx(g.deltas[f], abs=1e-6), d.id
    assert n > 500


def test_a_toy_trade_with_known_answers(consts):
    """Two players to be named for two players to be named: nothing changes hands that the grade can tell apart,
    so the net, every delta and the need are zero and the answer is the weakest yes."""
    a = [moves.Asset(kind="ptbnl", pid=None, name="", from_team="NYN", to_team="ATL"),
         moves.Asset(kind="ptbnl", pid=None, name="", from_team="ATL", to_team="NYN")]
    tr = moves.Trade(tid=1, date=T("1996-01-10"), teams=("ATL", "NYN"), assets=a)
    g = grade.grade_trade(tr, "NYN", consts)
    assert g.net == 0.0 and all(v == 0.0 for v in g.deltas.values())
    assert g.verdict == 1 and set(g.what_if.values()) == {1}
    # one player to be named for nothing: the net is minus the token's value, at my club's multiplier
    tr2 = moves.Trade(tid=2, date=T("1996-01-10"), teams=("ATL", "NYN"), assets=[a[0]])
    g2 = grade.grade_trade(tr2, "NYN", consts)
    club = context.club("NYN", T("1996-01-10"), consts)
    tok = consts["tokens"]["ptbnl"]
    k = int(tok["arrives_in"])
    want = -tok["war"] * (1 - control.prospect_cost_share(tr2.date, club.season, consts)) * 0.92 ** k * club.multiplier(k)
    assert g2.net == pytest.approx(want, abs=1e-12)
    assert g2.deltas["race"] == pytest.approx(want - want / club.multiplier(k), abs=1e-12)


def test_signings_and_picks_keep_their_inputs(consts):
    p = pool.load()
    fa = next(d for d in p if d.kind == "fa" and d.ok)
    r5 = next(d for d in p if d.kind == "rule5" and d.ok)
    assert tuple(fa.grade.deltas) == grade.FA_FACTORS and set(fa.grade.what_if) == set(grade.FA_FACTORS)
    assert tuple(r5.grade.deltas) == grade.R5_FACTORS
    assert fa.grade.deltas["need"] == pytest.approx(fa.grade.fit - fa.grade.fit_typical, abs=1e-12)


def test_the_pool_ids_are_unique_and_the_bars_give_four_even_answers():
    p = pool.load()
    ids = [d.id for d in p]
    assert len(ids) == len(set(ids))
    for k in ("F6878", "F65399", "F65908", "F70829", "F85472"):
        assert k in ids and f"{k}-2" in ids
    v = [d.grade.verdict for d in p if d.kind == "trade" and d.ok]
    counts = np.bincount(v, minlength=4) / len(v)
    assert counts.min() > 0.18 and counts.max() < 0.32


def test_talent_off_uses_the_usual_traded_minor_leaguer(trades, consts, monkeypatch):
    """The rating stage's yardstick for the talent switch is comps['typical_traded'] (the usual TRADED minor
    leaguer at his level), not the league-wide typical_war6."""
    tr = trades[63991]
    a = next(x for x in tr.assets if x.kind == "minor")
    club = context.average_club(2008, consts)
    by = [0.0, 0.0, 0.5, 0.5] + [0.0] * 8

    def rate(st, c, neutral=frozenset(), traded=True):
        pv = _fake_rating(by, 0.4)
        return dataclasses.replace(pv, comps={"typical_traded": {"war6": 0.6, "p_reach": 0.5}})
    monkeypatch.setattr(prospect_value, "rate", rate)
    vt = grade.value_minor(a, tr.date, club, consts, frozenset({"talent"}))
    assert vt.proj[2] == pytest.approx(0.3) and vt.proj[3] == pytest.approx(0.3)


# ------------------------------------------------------------------ fixes after the independent review of grade v2
def _trade(tid):
    rows = pool.identities()
    tr = next(t for t in moves.trades() if t.tid == tid)
    pool.attach_identities(tr, rows)
    return tr


def test_a_newcomer_does_not_take_the_job_of_a_far_better_starter(consts):
    """Yankees, 16 May 1976: Fran Healy (0.59) arrived; the chart used to make him the catcher over Thurman
    Munson (3.77). With the fitted in-season rule (roster.newcomer_margin) the starter keeps his job, the story
    does not say Healy displaces him, and catcher's value does not fall when a man is ADDED."""
    assert consts["roster"]["newcomer_margin"] == pytest.approx(0.0)
    g = grade.grade_trade(_trade(61227), "NYA", consts)
    healy = next(a for a in g.need["added"] if a["pid"] == "healyfr02")
    assert not healy["regular"] and (healy["displaces"] is None or healy["displaces"]["pid"] != "munsoth01")
    assert g.need["after"]["slots"]["C"]["value"] >= g.need["before"]["slots"]["C"]["value"] - 1e-9


def test_a_hurt_regular_leaving_is_not_need(consts):
    """Giants, 1 August 2016: Matt Duffy had not started for weeks (idle). The chart counts him as a bench man,
    but so does the typical club (hitter_removed_sidelined), so his idleness does not show as need."""
    g = grade.grade_trade(_trade(74965), "SFN", consts)
    duffy = next(a for a in g.need["removed"] if a["pid"] == "duffyma01")
    assert duffy["idle"] and duffy["sidelined"]
    assert abs(g.deltas["need"]) < 0.05


def test_typical_club_cancels_a_sidelined_departure():
    """typical_vec on a hand-made Marginal: a sidelined hitter removed alone gets the sidelined ratio."""
    rc = {"typical_fit": {"hitter_added": {"winter": [-0.1] * 3, "in_season": [-0.1] * 3},
                          "hitter_removed": {"winter": [0.1] * 3, "in_season": [0.1] * 3},
                          "hitter_removed_sidelined": {"winter": [0.64] * 3, "in_season": [0.64] * 3}}}
    share = [{"lineup": 0.7, "rotation": 0.0, "bullpen": 0.0}] * 3
    m = type("M", (), {"fit": [0, 0, 0], "in_season_share": 1.0, "share": share, "added": [],
                       "removed": [{"pos": "3B", "proj": [1.0, 2.0, 2.0], "sidelined": True}]})()
    assert grade.typical_vec(m, rc) == pytest.approx([0.7 * 0.64 * 1.0, 0.7 * 0.64 * 2.0, 0.7 * 0.64 * 2.0])
    m.removed[0]["sidelined"] = False
    assert grade.typical_vec(m, rc) == pytest.approx([0.07, 0.14, 0.14])


def test_minor_leaguers_are_off_the_big_league_card_until_they_are_expected(consts):
    """Mariners, 31 July 1998 (Randy Johnson for three minor leaguers): none of them holds a big-league place
    this season or is said to take anybody's job; a removed minor leaguer is never someone's 'next up'."""
    g = grade.grade_trade(_trade(63017), "SEA", consts)
    mins = [a for a in g.need["added"] if a["pid"] is None]
    assert mins
    for a, av in zip(mins, [v for v in g.gets if v.basis == "rating"]):
        if round(av.rating.years_to) >= 1:
            assert not a["on_card"] and a["slot"] == roster.OFF_CARD and not a["regular"]
        assert a["displaces"] is None
    for a in g.need["removed"]:
        assert a["next_up"] is None or a["next_up"]["pid"] is not None


def test_a_hitter_past_his_control_holds_no_place(consts):
    """A man added with one season of control is off the later cards: no place there, and no fit."""
    day = T("2010-12-10")
    one = roster.marginal("BOS", day, add=[roster.Piece(proj=[2.0, 2.0, 2.0], kind="H", pos="SS", control=1)])
    assert one.old[1] == 0.0 and one.chart[1] == pytest.approx(0.0, abs=1e-12) and one.fit[1] == pytest.approx(0.0)
    assert one.after.cards[1].place(None) is None
    assert all(e.proj[1] == 0.0 for e in one.after.entries if e.origin == "given")


def test_an_unordered_same_day_hitter_move_withholds_need(consts):
    """Seattle, 8 January 2004: Rich Aurilia signed the day the club traded its shortstop, and the file cannot
    say which came first. Need is the typical club's (zero) and the story is marked withheld."""
    from pipeline import market
    deals = market.fa_deals()
    deal = deals[deals.tid == 1734].iloc[0].to_dict()
    g = grade.grade_fa(deal, consts)
    assert g.need["withheld"] == grade.SAME_DAY_WITHHELD and g.need["same_day_hitters"] >= 1
    assert g.deltas["need"] == pytest.approx(0.0, abs=1e-12) and g.fit == pytest.approx(g.fit_typical)


def test_hinges_are_the_inputs_that_change_the_verdict(trades, consts):
    for tid, tr in trades.items():
        g = grade.grade_trade(tr, tr.teams[0], consts)
        assert set(g.hinges) == {f for f, v in g.what_if.items() if v != g.verdict}
        assert g.hinges == sorted(g.hinges, key=lambda f: -abs(g.deltas[f]))


def test_the_key_input_is_the_one_that_moves_the_verdict_most(trades, consts):
    """The owner's rule: the key is the input that moves the VERDICT most when it is switched off. So when any
    input changes the verdict the key is one of them, and no other input crosses the yes/no line if the key
    does not."""
    for tid, tr in trades.items():
        for side in tr.teams[:2]:
            g = grade.grade_trade(tr, side, consts)
            assert g.key == grade.key_factors(g.deltas, g.verdict, g.what_if)
            assert 1 <= len(g.key) <= 2 and set(g.key) <= set(g.chips)
            best = max(grade.key_rank(f, g.deltas, g.verdict, g.what_if) for f in g.deltas)
            assert grade.key_rank(g.key[0], g.deltas, g.verdict, g.what_if) == best
            if g.hinges:
                assert g.key[0] in g.hinges


def test_key_rule_on_hand_made_cases():
    k = grade.key_factors
    # Lean yes. a pulls against (-2.0, off: Do it), b helps a little (off: still Lean yes), c helps (off: Lean no)
    assert k({"a": -2.0, "b": 0.3, "c": 1.5}, 1, {"a": 0, "b": 1, "c": 2}) == ["c"]      # c crosses the line
    assert k({"a": -2.0, "b": 0.3}, 1, {"a": 0, "b": 1}) == ["a"]                         # a moves it a step
    # Do it that nothing overturns: the key is the biggest reason FOR it, not the bigger pull against it
    assert k({"a": -2.0, "b": 1.9, "c": 0.2}, 0, {"a": 0, "b": 0, "c": 0}) == ["b"]
    # two inputs both cross the line and are close in wins: both accepted
    assert k({"a": 1.0, "b": 0.9, "c": 0.2}, 0, {"a": 2, "b": 2, "c": 0}) == ["a", "b"]
    # close in wins but only one crosses: one key
    assert k({"a": 1.0, "b": 0.9, "c": 0.2}, 0, {"a": 2, "b": 1, "c": 0}) == ["a"]
    # nothing moves anything
    assert k({"a": 0.0, "b": 0.0}, 0, {"a": 0, "b": 0}) == ["a"]
    # every case is stable under a reordering of the table
    d, w = {"x": 0.7, "y": -1.2, "z": 0.65}, {"x": 2, "y": 0, "z": 2}
    assert set(k(d, 1, w)) == set(k(dict(reversed(list(d.items()))), 1, w)) == {"x", "z"}


def test_the_stored_pool_follows_the_key_rule():
    if not pool.OUT.exists():
        pytest.skip("pool not built (python -m pipeline.pool)")
    n = 0
    for d in pool.load():
        g = d.grade
        # bar_ok: fit to be a question apart from the record checks (pool.CHECK_REASONS). Those that fail only a
        # record check are graded as questions too and must follow the rule just the same
        if not d.bar_ok or g is None:
            continue
        n += 1
        assert g.key == grade.key_factors(g.deltas, g.verdict, g.what_if), d.id
        assert set(g.key) <= set(g.chips), d.id
        if g.hinges:
            assert g.key[0] in g.hinges, d.id
    assert n > 1500


def test_no_stored_story_shows_a_position_falling_when_a_man_is_added():
    """In the built pool: where a hitter is added and nobody at that position leaves in the same move, that
    position's value after the move is never below its value before IN SEASON (review: a backup 'displacing' a
    star), unless the man who was there moved to start at another position. Out of season the fitted stay-at-home
    rule may put a newcomer at his own position ahead of a man playing out of his: then the fall is under the
    home margin and the man displaced is not at his own position."""
    if not pool.OUT.exists():
        pytest.skip("pool not built")
    margin = fit.load()["roster"]["home_margin"]
    bad = []
    for d in pool.load():
        if not (d.ok and d.kind in ("trade", "fa")) or not d.grade.need or not d.grade.need.get("ok"):
            continue
        n = d.grade.need
        gone = {a["slot"] for a in n["removed"]}
        for a in n["added"]:
            s = a["slot"]
            if a["pos"] in ("SP", "RP") or s not in n["before"]["slots"] or s in gone:
                continue
            x = a.get("displaces")
            if x is not None and a.get("displaced_to") in n["before"]["slots"]:
                continue     # the man there moved to start at another position: the club is better overall
            fall = n["before"]["slots"][s]["value"] - n["after"]["slots"][s]["value"]
            if fall > 1e-9:
                if not n["before"]["in_season"] and x is not None and x["pos"] != s and fall <= margin + 1e-9:
                    continue
                bad.append((d.id, s))
    assert not bad, bad[:10]


def test_record_checks_keep_questions_out_without_moving_a_grade():
    """Pass 5. A multi-year signing is a question only when its length is in the checked list; a control line
    that rests on estimated service must agree with the record of free-agency grants. Neither may change which
    decisions the verdict bars are fitted on."""
    if not pool.OUT.exists():
        pytest.skip("pool not built (python -m pipeline.pool)")
    checked = pool.fa_checked()
    n_fa = n_tr = 0
    for d in pool.load():
        if d.grade is None:
            assert not d.ok and not d.bar_ok
            continue
        assert d.ok == (not d.why_not)
        assert d.bar_ok == (not pool.core(d.why_not)), d.id
        if d.kind == "fa" and d.bar_ok:
            years = int(d.source["years"])
            entry = checked.get(f"{d.source['tid']}:{d.source['pid']}")
            want = years < 2
            if not want and entry is not None and entry.get("years") is not None:
                total = entry.get("total_musd")
                want = (entry.get("confidence") in ("high", "medium") and int(entry["years"]) == years
                        and (not total or abs(d.source["aav"] * years / 1e6 / total - 1) <= pool.DOLLARS_TOL))
            assert d.ok == want, d.id
            n_fa += 1
        if d.kind == "trade" and d.bar_ok:
            issues = {pool.control_line_issue(v, d.date) for v in d.grade.gets + d.grade.gives if v.kind == "mlb"}
            assert d.ok == (issues <= {""}), d.id
            n_tr += 1
    assert n_fa > 600 and n_tr > 600


def test_control_line_check_on_hand_made_cases():
    import types
    import pandas as pd
    from pipeline import control

    def man(pid, season, after, basis="arb"):
        return types.SimpleNamespace(ctrl=control.Control(after, basis, 5.2, None, "service time"),
                                     state=types.SimpleNamespace(season=season), asset=types.SimpleNamespace(pid=pid))
    grants = {"walked": [(pd.Timestamp("2010-11-01"), "Fg")],
              "nontendered": [(pd.Timestamp("2010-12-02"), "Fg")],
              "released": [(pd.Timestamp("2010-06-15"), "R")],
              "extended": [(pd.Timestamp("2013-11-01"), "Fg")]}
    old = control._fa_grants
    control._fa_grants = lambda: grants
    try:
        day = pd.Timestamp("2010-07-20")
        f = pool.control_line_issue
        assert f(man("walked", 2010, 0), day) == ""                              # walk year, confirmed that autumn
        assert f(man("extended", 2010, 0), day) == pool.WALK_UNCONFIRMED         # no grant that autumn
        assert f(man("released", 2010, 0), pd.Timestamp("2010-05-01")) == pool.WALK_UNCONFIRMED
        assert f(man("nobody", 2010, 0), day) == pool.WALK_UNCONFIRMED           # nothing on record
        assert f(man("nontendered", 2010, 0), day) == pool.CONTROL_CONTRADICTED  # still under control in December
        assert f(man("walked", 2010, 1), day) == pool.CONTROL_CONTRADICTED       # card: one more season; he walked
        assert f(man("walked", 2010, 2), day) == ""                              # two or more: not judged
        assert f(man("extended", 2010, 3), day) == ""
        assert f(man("nontendered", 2009, 0), pd.Timestamp("2009-07-20")) == pool.CONTROL_CONTRADICTED
        assert f(man("walked", 2010, 0, basis="contract"), day) == ""            # only estimated lines are judged
    finally:
        control._fa_grants = old
