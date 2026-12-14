"""The club depth chart (pipeline/roster.py): membership rules, the calendar, the arithmetic of a
change, what the lineups decide in season, league ranks, and proof that a chart never sees its
own future.

Six groups of checks.

1. WHO A CLUB HAD. Hand-checkable cases read from the transaction file, the WAR file and
   Lahman's People table. Each test says which rows it rests on, so it can be checked by eye.

2. THE CALENDAR. roster.season_point() is built from games played BEFORE the date and nothing
   else: it gives the same answer when every later game is deleted, it does not know that the
   1981 and 1994 seasons are about to be cut by a strike, and in no season from 1966 to 2021
   does it call a season over while games remain.

3. WHAT A CHANGE IS WORTH. Adding and removing the same man is worth nothing; the same star is
   worth less where the club is strong than where it is weak; the numbers add up; the blend
   follows the fitted shares unit by unit; a player to be named later is never looked up; in
   season a bare player id is read from completed seasons only, and a man said to be moving
   without both clubs is an error; the club's earlier moves of the same day can be applied.

4. IN SEASON THE LINEUPS DECIDE. The first string is who has been starting; a man who has not
   started lately holds no place; a man who debuted this season gets his role from the games
   he has started, or is left off the chart.

5. RANKS AND FLAGS. Every position and unit is ranked 1..n across the league with no gaps or
   ties; flags are the top and bottom quarter unless one is withheld for a stated reason; an
   expansion club with no players yet is not ranked.

6. THE WALL AND THE TIME MACHINE. roster.py may not import the outcome side or its own fitting
   module. Then, for a sample of dates in winter, spring and mid-season across the decades
   (two of them in the strike seasons of 1981 and 1994), a second copy of the data is built
   in which everything dated on or after the date is deleted or scrambled, and every club's
   chart in both leagues, the value of the real trades made that day, and a handful of what-ifs
   about men who did not move must come out IDENTICAL, league ranks and flags included.

   What the wrecked copy destroys:
     * EVERY GAME on or after the date is deleted, from the games table and from the raw
       game-log file the lineups are parsed from (the parser is handed a copy of the file cut
       off at the date). So the season in progress has no end and no length: nothing of the
       calendar is preserved;
     * WAR-file rows of later seasons are deleted; rows of the season in progress get nonsense
       numbers AND a nonsense club;
     * every transaction dated on or after the date is deleted (all types), and so is every
       transaction whose day or month is unknown and which the chart may not yet count;
     * debuts and deaths on or after the date are erased;
     * games-by-position rows of this season and later are deleted or scrambled, for everybody,
       men who debuted this season included;
     * later club records are scrambled.
   What is left intact, and why (the documented exceptions):
     * which league a club plays in and whether a club exists (public beforehand);
     * for a man who debuted this season before the date: which club he debuted with (fixed on
       the day of his debut, which is before the date);
     * for the players IN the move being valued, and only when both their clubs are given,
       exactly what grade.py already reads: this season's clubs in order, the stints finished
       before the move, and the OLD club's games-by-position row (players.py; proved
       separately in test_no_leak.py).
   Three planted leaks (a projection, a calendar and a lineup count that each peek ahead)
   prove the machine notices.

Everything but the time machine runs in about twenty seconds; the time machine takes two to
three minutes (it rebuilds the whole data world eleven times). Set FLEECED_LEAK_FULL=1 for more
dates.
"""
import ast
import copy
import math
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "pipeline"
FULL = os.environ.get("FLEECED_LEAK_FULL") == "1"
T = pd.Timestamp


@pytest.fixture(scope="module")
def R():
    from pipeline import roster
    return roster


# ====================================================================== 1. who a club had
def test_trade_counts_from_the_morning_after(R):
    """Tom Seaver: transaction file row 19770615 T NYN -> CIN. On the morning of the trade he is
    still a Met; the next morning he is a Red, and the Mets no longer list him."""
    assert R.where("seaveto01", T("1977-06-15")) == R.franchise("NYN")
    assert R.where("seaveto01", T("1977-06-16")) == R.franchise("CIN")
    cin = {m.pid: m for m in R.members("CIN", T("1977-06-16"))}
    assert cin["seaveto01"].how == "trade" and cin["seaveto01"].since == 19770615
    assert "seaveto01" not in {m.pid for m in R.members("NYN", T("1977-06-16"))}
    assert "seaveto01" in {m.pid for m in R.members("NYN", T("1977-06-15"))}


def test_free_agent_compensation_pick_is_an_arrival(R):
    """Seaver again: row 19840120 Fc NYN -> CHA (the White Sox took him as compensation)."""
    assert R.where("seaveto01", T("1984-01-19")) == R.franchise("NYN")
    assert R.where("seaveto01", T("1984-01-21")) == R.franchise("CHA")


def test_voided_purchase_sends_him_back(R):
    """Vida Blue: 19760615 P OAK -> NYA, then 19760618 Pv NYA -> OAK (the sale was voided)."""
    assert R.where("bluevi01", T("1976-06-15")) == R.franchise("OAK")
    assert R.where("bluevi01", T("1976-06-17")) == R.franchise("NYA")
    assert R.where("bluevi01", T("1976-06-19")) == R.franchise("OAK")


def test_free_agent_belongs_to_nobody_until_he_signs(R):
    """Pat Listach: 19960823 T MIL -> NYA; 19961002 Tr NYA -> MIL (sent back) and Fg the same day;
    19961202 F -> HOU. Between the grant and the signing no club has him."""
    assert R.where("listapa01", T("1996-08-24")) == R.franchise("NYA")
    assert R.where("listapa01", T("1996-11-15")) is None
    assert "listapa01" not in {m.pid for m in R.members("MIL", T("1996-11-15"))}
    assert R.where("listapa01", T("1996-12-03")) == R.franchise("HOU")


def test_nobody_is_on_a_chart_before_his_debut(R):
    """Derek Jeter: People.debut = 1995-05-29, first 1995 stint with NYA."""
    from pipeline import sources
    debut = sources.people().set_index("pid").at["jeterde01", "debut"]
    assert debut == T("1995-05-29")
    assert R.where("jeterde01", debut) is None                      # that morning he had not yet played
    assert R.where("jeterde01", debut + pd.Timedelta(days=1)) == R.franchise("NYA")
    m = {x.pid: x for x in R.members("NYA", T("1995-07-01"))}
    assert m["jeterde01"].how == "debuted here this season" and m["jeterde01"].last_played == 0


def test_a_man_unseen_for_two_seasons_is_dropped(R):
    """Paul Ratliff: big-league stints with MIN in 1963 and then not until 1970, no move between.
    He stays on Minnesota's chart for the two seasons after 1963 and is then dropped as stale."""
    assert R.where("ratlipa01", T("1964-03-01")) == R.franchise("MIN")
    assert R.where("ratlipa01", T("1965-03-01")) == R.franchise("MIN")
    assert R.where("ratlipa01", T("1966-03-01")) is None


def test_a_month_only_date_counts_from_the_next_month(R):
    """Ed Hobaugh: row 19690400 T PIT -> CHA (day unknown), voided 19690708. The chart may not
    count the April trade until April is over."""
    assert R.where("hobaued01", T("1969-04-20")) != R.franchise("CHA")
    assert R.where("hobaued01", T("1969-05-01")) == R.franchise("CHA")
    assert R.where("hobaued01", T("1969-07-09")) == R.franchise("PIT")


def test_a_year_only_date_counts_once_that_season_has_begun(R):
    """Jim Adduci: row 19890000 U MIL -> PHI (the file's readme: month 00 = 'sometime prior to the
    start of the season'). The first game of 1989 was played on 3 April. In March, and on the
    morning of the opener, no game of 1989 has been played and the move is not counted; the next
    morning it is."""
    from pipeline import seasons
    assert seasons.season_bounds()[1989][0] == T("1989-04-03")
    assert R.where("adducji01", T("1989-03-01")) == R.franchise("MIL")
    assert R.where("adducji01", T("1989-04-03")) == R.franchise("MIL")
    assert R.where("adducji01", T("1989-04-04")) == R.franchise("PHI")


def test_a_man_who_has_died_is_on_no_chart(R):
    """Darryl Kile: People death date 2002-06-22, a Cardinal in 2001."""
    assert R._deaths()["kileda01"] == 20020622
    assert R.where("kileda01", T("2002-06-20")) == R.franchise("SLN")
    assert R.where("kileda01", T("2002-07-01")) is None


def test_a_franchise_keeps_its_players_when_it_moves(R):
    """Jose Vidro: 2004 with MON, 2005 with WAS. Washington's chart in February 2005 has him."""
    assert R.franchise("MON") == R.franchise("WAS")
    assert "vidrojo01" in {m.pid for m in R.members("WAS", T("2005-02-01"))}


def test_the_designated_hitter_slot(R):
    assert "DH" in R.chart("BOS", T("1975-03-20")).slots          # American League from 1973
    assert "DH" not in R.chart("BOS", T("1972-03-20")).slots
    assert "DH" not in R.chart("CIN", T("1975-03-20")).slots      # no DH in the National League


def test_a_code_that_is_not_a_club_is_an_error(R):
    """A typo must not come back as an empty chart worth nothing."""
    day = T("1988-01-20")
    for call in (lambda: R.chart("XYZ", day), lambda: R.marginal("XYZ", day, add=["henderi01"]),
                 lambda: R.members("XYZ", day), lambda: R.league("XYZ", day),
                 lambda: R.chart("TBA", T("1990-03-01")),            # Tampa Bay first played in 1998
                 lambda: R.marginal("ARI", T("1990-03-01"), add=["henderi01"])):
        with pytest.raises(ValueError):
            call()
    assert R.chart("TBA", T("1998-03-01")).team == "TBA"


# ====================================================================== 2. the calendar
CAL_DATES = ["1969-07-01", "1972-04-20", "1976-06-15", "1981-05-20", "1981-06-08", "1981-07-10", "1981-08-15",
             "1985-09-25", "1989-04-03", "1989-04-04", "1993-10-05", "1993-10-08", "1994-07-20", "1994-08-25",
             "1994-09-20", "1994-09-28", "1995-07-31", "2001-09-15", "2008-12-10", "2014-03-25", "2019-03-25",
             "2020-08-31", "2021-07-30"]


def test_the_calendar_reads_no_game_on_or_after_the_date(R):
    """Delete every game dated on or after the date from the games table and ask again: the answer
    must not move. (1981 and 1994 are in the sample: the old calendar read those seasons' last day
    and length off the season itself, and so knew about the strikes.)"""
    from pipeline import seasons, sources
    real = sources.games()
    before = {d: R.season_point(T(d)) for d in CAL_DATES}
    saved = sources.games
    try:
        for d in CAL_DATES:
            cut = real[real.date < T(d)].copy()
            sources.games = lambda cut=cut: cut
            seasons.season_bounds.cache_clear()
            R.cache_clear()
            assert R.season_point(T(d)) == before[d], f"{d}: the calendar changed when later games were deleted"
    finally:
        sources.games = saved
        seasons.season_bounds.cache_clear()
        R.cache_clear()


def test_a_strike_that_had_not_happened_is_unknown(R):
    """20 July 1994, three weeks before the season stopped: the typical club had played 93 games and
    the chart must expect about as much baseball still to come as on 20 July 1993 (a full season).
    The game logs say the 1994 season ended on 11 August, so a calendar that read the season's own
    last day would put the share left near 0.17. The same on 20 May 1981 against 20 May 1980."""
    from pipeline import seasons
    assert seasons.season_bounds()[1994][1] == T("1994-08-11")
    a, b = R.season_point(T("1994-07-20")), R.season_point(T("1993-07-20"))
    assert a.in_season and a.season == 1994 and a.played == 93
    assert 0.38 < a.frac_left < 0.46 and abs(a.frac_left - b.frac_left) < 0.03
    assert 0.98 < a.scale < 1.05                       # a line to date is scaled as in a full season
    a, b = R.season_point(T("1981-05-20")), R.season_point(T("1980-05-20"))
    assert a.in_season and 0.72 < a.frac_left < 0.82 and abs(a.frac_left - b.frac_left) < 0.03
    # in the middle of the 1981 strike nobody knew when, or whether, play would resume: still in season
    mid = R.season_point(T("1981-07-10"))
    assert mid.in_season and mid.season == 1981 and mid.played < 60


def test_a_season_is_never_called_over_while_games_remain(R):
    """Every season in the game logs, every day from the morning after its first game to the day of
    its last: the calendar must say that season is under way. And it must be called over soon after
    the last game: four days after it in every season but one. In 1994 nobody could know on 15 August
    that the season was finished, so it runs until late September, the usual end."""
    from pipeline import seasons
    waits = {}
    for y, (first, last, _) in sorted(seasons.season_bounds().items()):
        opener = R.season_point(first)
        assert not opener.in_season and opener.season == y and opener.frac_left == 1.0     # nothing played yet
        d = first + pd.Timedelta(days=1)
        while d <= last:
            c = R.season_point(d)
            assert c.in_season and c.season == y, f"{d.date()}: called over or not begun while games remain"
            assert 0.0 <= c.frac_left <= 1.0 and c.last_season == y - 1
            d += pd.Timedelta(days=1)
        k = 1
        while R.season_point(last + pd.Timedelta(days=k)).in_season:
            k += 1
        waits[y] = k
        after = R.season_point(last + pd.Timedelta(days=k))
        assert after.season == y + 1 and after.last_season == y and after.frac_left == 1.0
    assert len(waits) >= 56
    assert {k for y, k in waits.items() if y != 1994} == {4}
    assert waits[1994] > 40


# ====================================================================== 3. what a change is worth
SAMPLE = [("NYA", "1978-12-05"), ("LAN", "1988-01-20"), ("ATL", "1996-03-15"), ("SEA", "2001-12-12"),
          ("SLN", "2011-02-10"), ("KCA", "1985-06-20"), ("SFN", "2002-07-25"), ("BOS", "2018-07-20")]


@pytest.mark.parametrize("team,day", SAMPLE)
def test_units_add_up_and_slots_are_the_first_string(R, team, day):
    c = R.chart(team, T(day))
    for card in c.cards:
        assert card.unit["club"] == pytest.approx(card.unit["lineup"] + card.unit["rotation"] + card.unit["bullpen"])
        field = [s for s in c.slot_names() if not s.startswith("SP") and s != "RP"]
        assert card.unit["lineup"] == pytest.approx(sum(card.slot[s] for s in field) + card.unit["bench"])
        for s in field:
            men = card.strings[s]
            assert card.slot[s] == pytest.approx(men[0][1] if men else 0.0)
        # nobody is dealt to two places, and every hitter is somewhere
        placed = [e.pid for s in field for e, _ in card.strings[s]] + [e.pid for e in card.bench]
        assert len(placed) == len(set(placed)) == sum(1 for e in c.entries if e.kind == "H")
        assert len(card.rotation) == sum(1 for e in c.entries if e.kind == "SP")
        assert len(card.bullpen) == sum(1 for e in c.entries if e.kind == "RP")
        # the rotation queue: men with a claim to a place best first, then the sidelined, best first
        side = [R._sidelined(e, c.window > 0) for e, _ in card.rotation]
        assert side == sorted(side)
        for flag in (False, True):
            proj = [e.proj[card.h] for (e, _), s in zip(card.rotation, side) if s == flag]
            assert proj == sorted(proj, reverse=True)
        assert [e.proj[card.h] for e, _ in card.bullpen] == sorted((e.proj[card.h] for e, _ in card.bullpen), reverse=True)


@pytest.mark.parametrize("team,day", [s for s in SAMPLE if T(s[1]).month in (12, 1, 2, 3)])
def test_adding_and_removing_the_same_man_is_worth_nothing(R, team, day):
    """Offseason dates, the club's own best hitter, best starter and a man from another club."""
    date = T(day)
    c = R.chart(team, date)
    best_h = max((e for e in c.entries if e.kind == "H"), key=lambda e: e.proj[0])
    best_p = max((e for e in c.entries if e.kind == "SP"), key=lambda e: e.proj[0])
    other = R.league(team, date)
    outsider = max((e for code, ch in other.items() if code != c.team for e in ch.entries), key=lambda e: e.proj[0])
    for pid in (best_h.pid, best_p.pid, outsider.pid):
        m = R.marginal(team, date, add=[pid], remove=[pid])
        assert m.chart == pytest.approx([0.0, 0.0, 0.0], abs=1e-9)
        assert m.old == pytest.approx([0.0, 0.0, 0.0], abs=1e-9)
        assert m.blend == pytest.approx([0.0, 0.0, 0.0], abs=1e-9)
    m = R.marginal(team, date, add=[best_h.pid, outsider.pid], remove=[outsider.pid, best_h.pid])
    assert m.total_chart == pytest.approx(0.0, abs=1e-9)


def test_a_star_is_worth_less_where_the_club_is_strong(R):
    """The same five-win hitter, given by an explicit projection, added at the club's strongest position
    and at its weakest. The old way cannot tell the two apart; the chart must.

    'All else equal' needs care: if the man at the strong position can himself play the weak one, the
    chart may move him there and the two additions come to the same thing. So: never worth MORE at the
    strong position, and strictly less in most of the sample."""
    strict = 0
    for team, day in SAMPLE:
        date = T(day)
        c = R.chart(team, date)
        field = [s for s in R.FIELD if c.men(s)]
        strong = max(field, key=lambda s: c.card.slot[s])
        weak = min(field, key=lambda s: c.card.slot[s])
        assert c.card.slot[strong] - c.card.slot[weak] > 1.0 * c.frac_left, "the sample club should have a clear gap"
        star = [5.0 * c.frac_left, 5.0, 5.0]
        at_strong = R.marginal(team, date, add=[R.Piece(proj=star, kind="H", pos=strong, name="Star")])
        at_weak = R.marginal(team, date, add=[R.Piece(proj=star, kind="H", pos=weak, name="Star")])
        assert at_strong.old == pytest.approx(star) and at_weak.old == pytest.approx(star)
        assert at_weak.chart[0] >= at_strong.chart[0] - 1e-9, (team, day)
        assert at_weak.blend[0] >= at_strong.blend[0] - 1e-9, (team, day)
        strict += at_weak.chart[0] > at_strong.chart[0] + 1e-6
        # a newcomer always pushes somebody down, so he is never worth more than his own projection
        assert at_strong.chart[0] < star[0] and at_weak.chart[0] <= star[0] + 1e-9
        # at the weak position he starts, and the story names the man he pushes out of the place
        story = at_weak.added[0]
        assert story["regular"] and story["slot"] == weak
        assert story["displaces"]["pid"] == c.men(weak)[0][0].pid
    assert strict >= len(SAMPLE) - 2


def test_a_blocked_star_is_a_backup(R):
    """St. Louis, February 2011 (chart: Albert Pujols first string at first base). A five-win first
    baseman who can play nowhere else has no place to start, a five-win third baseman does; the old
    way gives both the same five wins."""
    date = T("2011-02-10")
    c = R.chart("SLN", date)
    assert c.men("1B")[0][0].pid == "pujolal01" and c.men("1B")[0][0].proj[0] > 5.0
    star = [5.0, 5.0, 5.0]
    first = R.marginal("SLN", date, add=[R.Piece(proj=star, kind="H", pos="1B", name="Star")])
    third = R.marginal("SLN", date, add=[R.Piece(proj=star, kind="H", pos="3B", name="Star")])
    assert first.added[0]["slot"] == "1B backup" and not first.added[0]["regular"]
    assert third.added[0]["slot"] == "3B" and third.added[0]["regular"]
    assert first.old == third.old == star
    assert first.chart[0] < third.chart[0] - 1.0
    assert first.blend[0] < third.blend[0] - 1.0


def test_before_and_after_are_ranked_against_the_league(R):
    """The club without the move must rank exactly as chart() ranks it (in winter the two are built from
    the same men); with its best starter gone the rotation cannot rank better."""
    day = T("1988-01-20")
    c = R.chart("LAN", day)
    ace = c.card.rotation[0][0]
    m = R.marginal("LAN", day, remove=[ace.pid])
    for k, s in {**c.slots, **c.units}.items():
        b = {**m.before.slots, **m.before.units}[k]
        assert (b.rank, b.of, b.flag, b.held) == (s.rank, s.of, s.flag, s.held), k
    assert m.after.units["rotation"].rank >= m.before.units["rotation"].rank
    assert m.after.units["rotation"].value < m.before.units["rotation"].value
    assert all(s.rank is not None and 1 <= s.rank <= s.of for s in m.after.slots.values())


def test_the_blend_follows_the_fitted_shares(R):
    """share = squeeze x fade, unit by unit. With the squeeze switched off for a unit the blend is the old
    way there; switched on, this season's blend is the chart."""
    from pipeline import fit as pfit
    day = T("1988-01-20")
    c = R.chart("LAN", day)
    ace, bat = c.card.rotation[0][0], c.men("1B")[0][0]
    base = pfit.load()
    for sq in ({"lineup": 1.0, "rotation": 0.0, "bullpen": 0.0}, {"lineup": 1.0, "rotation": 1.0, "bullpen": 1.0},
               {"lineup": 0.5, "rotation": 0.0, "bullpen": 0.0}):
        consts = copy.deepcopy(base)
        consts["roster"]["squeeze"] = sq
        rc = consts["roster"]
        m = R.marginal("LAN", day, remove=[ace.pid, bat.pid], consts=consts)
        for h in range(3):
            for u in ("lineup", "rotation", "bullpen"):
                assert m.share[h][u] == pytest.approx(sq[u] * rc["fade"][u][h])
                assert m.blend_by_unit[h][u] == pytest.approx(m.share[h][u] * m.by_unit[h][u]
                                                              + (1 - m.share[h][u]) * m.old_by_unit[h][u])
            assert m.blend[h] == pytest.approx(sum(m.blend_by_unit[h].values()))
        if sq["rotation"] == 0.0 and sq["lineup"] == 1.0:
            only_ace = R.marginal("LAN", day, remove=[ace.pid], consts=consts)
            assert only_ace.blend == pytest.approx(only_ace.old)          # a starter counts the old way
            only_bat = R.marginal("LAN", day, remove=[bat.pid], consts=consts)
            assert only_bat.blend[0] == pytest.approx(only_bat.chart[0])  # a hitter through the chart


def test_the_blend_is_quoted_unit_by_unit(R):
    """A move that mixes hitters and pitchers: each unit's blend lies between that unit's chart figure
    and its old-way figure, every season. (The three TOTALS need not be in order when the units pull
    in different directions, which is why Marginal says to quote the units.)"""
    for team, day in SAMPLE:
        date = T(day)
        c = R.chart(team, date)
        ace = c.card.rotation[0][0]
        slot = max(R.FIELD, key=lambda s: c.card.slot[s])
        m = R.marginal(team, date, add=[R.Piece(proj=[4.0 * c.frac_left, 4.0, 4.0], kind="H", pos=slot, name="Bat")],
                       remove=[R.Piece(pid=ace.pid, moving=False)])
        for h in range(3):
            for u in ("lineup", "rotation", "bullpen"):
                lo, hi = sorted((m.by_unit[h][u], m.old_by_unit[h][u]))
                assert lo - 1e-9 <= m.blend_by_unit[h][u] <= hi + 1e-9
                assert 0.0 <= m.share[h][u] <= 1.0 and 0.0 <= m.fade[h][u] <= 1.0
            assert m.fit_by_unit[h] == pytest.approx({u: m.blend_by_unit[h][u] - m.old_by_unit[h][u] for u in m.by_unit[h]})
        assert m.fade[0]["lineup"] == 1.0 and m.fade[2]["lineup"] <= m.fade[1]["lineup"] <= 1.0
        assert m.fit == pytest.approx([b - o for b, o in zip(m.blend, m.old)])
        assert m.total_blend == pytest.approx(sum(m.blend))


def test_soft_flags_are_left_out_of_the_solid_lists(R):
    for c in R.league("AL", T("1993-04-20")).values():
        assert "RP" not in c.strengths + c.weaknesses
        assert not (set(c.solid_strengths) | set(c.solid_weaknesses)) & R.SOFT_FLAGS
        assert set(c.solid_strengths) <= set(c.strengths) and set(c.solid_weaknesses) <= set(c.weaknesses)


def test_removing_a_regular_names_the_next_man_up(R):
    date = T("1996-03-15")
    c = R.chart("ATL", date)
    slot = max(R.FIELD, key=lambda s: c.card.slot[s])
    star = c.men(slot)[0][0]
    m = R.marginal("ATL", date, remove=[star.pid])
    story = m.removed[0]
    assert story["slot"] == slot and story["regular"]
    assert story["next_up"] is not None and story["next_up"]["pid"] != star.pid
    assert story["next_up"]["proj"] <= star.proj[0]
    assert m.old[0] == pytest.approx(-star.proj[0])
    assert m.old[0] - 1e-9 <= m.chart[0] < 0          # losing him costs at most his own projection
    assert star.pid not in {e.pid for e in m.after.entries}


def test_a_prospect_with_a_supplied_projection_can_be_added_and_others_are_reported(R):
    date = T("2011-02-10")
    m = R.marginal("SLN", date, add=[R.Piece(proj=[0.0, 1.5, 2.5], kind="SP", name="Prospect A"),
                                     R.Piece(name="Prospect B")])
    assert m.old == pytest.approx([0.0, 1.5, 2.5])
    assert [s["name"] for s in m.skipped] == ["Prospect B"]
    assert m.added[0]["name"] == "Prospect A"


def test_a_pitcher_story_names_only_a_man_who_changes_place(R):
    day = T("1988-01-20")
    c = R.chart("LAN", day)
    rot = [e for e, _ in c.card.rotation]
    assert len(rot) >= 6
    ace, third, fifth, sixth = rot[0], rot[2], rot[4], rot[5]
    # the ace leaves and nobody comes: the sixth starter steps into the rotation
    m = R.marginal("LAN", day, remove=[ace.pid])
    assert m.removed[0]["next_up"]["pid"] == sixth.pid and m.removed[0]["next_up_from"] == "spare starter 6"
    # a new ace comes and the third starter leaves in the same move: the fifth starter keeps his place,
    # so the story is one man for the other, and the fifth starter is not mentioned
    new = R.Piece(pid=None, name="New Ace", proj=[9.0, 8.0, 7.0], kind="SP")
    m = R.marginal("LAN", day, add=[new], remove=[third.pid])
    assert m.added[0]["slot"] == "SP1" and m.added[0]["displaces"]["pid"] == third.pid
    assert m.added[0]["displaced_to"] == "leaves in the same move"
    assert m.removed[0]["next_up"]["name"] == "New Ace" and m.removed[0]["next_up_from"] == "arrives in the same move"
    # a new ace comes and nobody leaves: the fifth starter drops out of the rotation
    m = R.marginal("LAN", day, add=[new])
    assert m.added[0]["displaces"]["pid"] == fifth.pid and m.added[0]["displaced_to"] == "spare starter 6"
    # the fifth starter is swapped for the new ace: the newcomer takes the place of the man leaving
    m = R.marginal("LAN", day, add=[new], remove=[fifth.pid])
    assert m.added[0]["displaced_to"] == "leaves in the same move"
    assert m.removed[0]["next_up"]["name"] == "New Ace" and m.removed[0]["next_up_from"] == "arrives in the same move"


def test_a_player_to_be_named_is_never_looked_up(R):
    """The file names him afterwards; on the day he was unknown, so a moves.Asset of kind 'ptbnl' must be
    skipped even when it carries the id of a star."""
    from pipeline import moves
    day = T("1988-01-20")
    star = max(R.chart("NYN", day).entries, key=lambda e: e.proj[0])
    later = moves.Asset(kind="ptbnl", pid=star.pid, name=star.name, from_team="NYN", to_team="LAN")
    m = R.marginal("LAN", day, add=[later])
    assert m.chart == pytest.approx([0.0, 0.0, 0.0]) and m.old == pytest.approx([0.0, 0.0, 0.0])
    assert m.added == [] and len(m.skipped) == 1 and m.skipped[0]["pid"] is None
    assert star.name not in str(m.skipped)


def test_years_of_control_limit_the_seasons_counted(R):
    date = T("1988-01-20")
    other = R.league("LAN", date)
    outsider = max((e for code, ch in other.items() if code != "LAN" for e in ch.entries if e.kind == "H"),
                   key=lambda e: e.proj[0])
    full = R.marginal("LAN", date, add=[outsider.pid])
    rental = R.marginal("LAN", date, add=[R.Piece(pid=outsider.pid, control=1)])
    assert rental.old[0] == pytest.approx(full.old[0]) and rental.old[1:] == [0.0, 0.0]
    assert rental.chart[0] == pytest.approx(full.chart[0])


def test_in_season_a_bare_id_is_read_from_completed_seasons_only(R):
    """Rickey Henderson, traded NYA -> OAK on 21 June 1989 (transaction row 19890621 T).

    Given with the club he is leaving, he is a man changing clubs: his line with the Yankees ended that
    day, so it is read, exactly as mover_projection() gives it. Given as a bare id, nothing says he is
    moving, so he is read like any roster member, from completed seasons only (the number the Yankees'
    chart has for him that morning), and the Marginal says so in a note. The two differ; before this
    rule a bare id was silently read a third way."""
    day = T("1989-06-21")
    yankees = {e.pid: e for e in R.chart("NYA", day).entries}
    with_club = R.marginal("OAK", day, add=[R.Piece(pid="henderi01", from_team="NYA")])
    bare = R.marginal("OAK", day, add=["henderi01"])
    told = R.marginal("OAK", day, add=[R.Piece(pid="henderi01", moving=False)])
    assert with_club.added[0]["proj"][:3] == pytest.approx(R.mover_projection("henderi01", day, "NYA", "OAK")[:3])
    assert with_club.notes == []
    assert bare.added[0]["proj"][:3] == pytest.approx(list(yankees["henderi01"].proj[:3]))
    assert bare.old == pytest.approx(told.old) and bare.chart == pytest.approx(told.chart)
    assert any("henderi01" in n and "completed seasons only" in n for n in bare.notes)
    assert told.notes == []                               # the caller said so himself: nothing to point out
    assert abs(with_club.old[0] - bare.old[0]) > 0.05     # the two readings really are different numbers
    # a moves.Asset carries both clubs, so it is read as a mover without more ado
    from pipeline import moves
    asset = moves.Asset(kind="mlb", pid="henderi01", name="Rickey Henderson", from_team="NYA", to_team="OAK")
    assert R.marginal("OAK", day, add=[asset]).old == pytest.approx(with_club.old)
    # Don Mattingly did not move that day: a bare id on the club's own side is the chart's own number
    m = R.marginal("NYA", day, remove=["mattido01"])
    assert m.removed[0]["proj"][:3] == pytest.approx(list(yankees["mattido01"].proj[:3]))
    assert m.before.units["club"].value == pytest.approx(R.chart("NYA", day).units["club"].value)


def test_in_season_a_mover_without_both_clubs_is_an_error(R):
    day = T("1989-06-21")
    with pytest.raises(ValueError, match="both clubs"):
        R.marginal("OAK", day, add=[R.Piece(pid="henderi01", moving=True)])
    with pytest.raises(ValueError, match="both clubs"):
        R.marginal("NYA", day, remove=[R.Piece(pid="henderi01", moving=True)])
    # out of season nothing of a season in progress exists to be misread, so the same call is fine
    assert R.marginal("OAK", T("1988-12-10"), add=[R.Piece(pid="henderi01", moving=True)]).notes == []


def test_mover_projection_is_the_pipeline_projection_on_this_calendar(R):
    """Out of season it IS projection.project() on players.py's state. In season it differs only by how
    far along the season is taken to be, so in a normal season the two are close; in a strike season
    they are not, because the pipeline's calendar knows how the season ended."""
    from pipeline import fit as pfit, players, projection
    consts = pfit.load()
    st = players.book().state("henderi01", T("1988-12-10"), "NYA", "OAK")
    assert R.mover_projection("henderi01", T("1988-12-10"), "NYA", "OAK") == pytest.approx(projection.project(st, 5, consts))
    for pid, day, frm, to in (("henderi01", "1989-06-21", "NYA", "OAK"), ("seaveto01", "1977-06-15", "NYN", "CIN")):
        st = players.book().state(pid, T(day), frm, to)
        mine, theirs = R.mover_projection(pid, T(day), frm, to), projection.project(st, 5, consts)
        assert mine[0] == pytest.approx(theirs[0], abs=0.25) and mine[1:] == pytest.approx(theirs[1:], abs=0.1)
    # Shawn Boskie, PHI -> SEA on 21 July 1994 (row 19940721 T): the pipeline's calendar has 84% of the
    # season gone that morning (it ended on 11 August); by games played it was 58%
    day = T("1994-07-21")
    st = players.book().state("boskish01", day, "PHI", "SEA")
    assert st.frac_played > 0.8 and 0.55 < R.season_point(day).frac_played < 0.62
    assert R.mover_projection("boskish01", day, "PHI", "SEA")[0] > 1.5 * projection.project(st, 5, consts)[0] > 0
    assert R.mover_projection("jeterde01", T("1995-05-29"), "NYA", "SEA") is None        # not yet a big leaguer


def test_the_clubs_earlier_moves_of_the_same_day_can_be_applied(R):
    """A chart for the morning of a date knows nothing dated that day. St. Louis, February 2011: a
    five-win third baseman is worth less if another five-win third baseman was signed earlier the same
    day, and the story then names that man as the one pushed aside."""
    date = T("2011-02-10")
    star = [5.0, 5.0, 5.0]
    first = R.Piece(proj=star, kind="H", pos="3B", name="Signed First")
    second = R.Piece(proj=star, kind="H", pos="3B", name="Signed Second")
    alone = R.marginal("SLN", date, add=[second])
    after_first = R.marginal("SLN", date, add=[second], earlier_add=[first])
    assert after_first.old == alone.old == star                     # the earlier move is not part of the value
    assert after_first.chart[0] < alone.chart[0] - 0.5
    assert "Signed First" in {e.name for e in after_first.before.entries}
    assert "Signed First" in {e.name for e in after_first.after.entries}
    assert {after_first.added[0]["slot"], (after_first.added[0]["displaces"] or {}).get("name")} & {"3B backup", "Signed First"}
    # a man who left earlier the same day is in neither chart and is not part of the value
    c = R.chart("SLN", date)
    regular = c.men("C")[0][0]
    m = R.marginal("SLN", date, add=[second], earlier_remove=[regular.pid])
    assert regular.pid not in {e.pid for e in m.before.entries} | {e.pid for e in m.after.entries}
    assert m.old == star and m.removed == []


def test_same_day_lists_the_clubs_other_moves_of_the_day(R):
    """5 November 1976, the American League expansion draft. Transaction rows: 19761105 X KCA -> TOR
    Al Fitzmorris; 19761105 T TOR -> CLE Fitzmorris for Alan Ashby and Doug Howard; 19761105 X CLE -> TOR
    Rico Carty. Cleveland's chart that morning still has Carty and does not have Fitzmorris; same_day()
    is how the caller finds the day's other moves."""
    day = T("1976-11-05")
    cle = R.same_day("CLE", day)
    got = {(d["pid"], d["type"], d["way"]) for d in cle}
    assert {("fitzmal01", "T", "in"), ("ashbyal01", "T", "out"), ("howardo01", "T", "out"), ("cartyri01", "X", "out")} <= got
    assert all(d["from_team"] == "CLE" or d["to_team"] == "CLE" for d in cle)
    tor = {(d["pid"], d["type"], d["way"]) for d in R.same_day("TOR", day)}
    assert {("fitzmal01", "X", "in"), ("fitzmal01", "T", "out")} <= tor
    morning = {m.pid for m in R.members("CLE", day)}
    assert "cartyri01" in morning and "fitzmal01" not in morning
    trade = dict(add=[R.Piece(pid="fitzmal01", from_team="TOR")], remove=[R.Piece(pid="ashbyal01", to_team="TOR"),
                                                                           R.Piece(pid="howardo01", to_team="TOR")])
    plain = R.marginal("CLE", day, **trade)
    drafted = R.marginal("CLE", day, earlier_remove=["cartyri01"], **trade)
    assert "cartyri01" in {e.pid for e in plain.before.entries}
    assert "cartyri01" not in {e.pid for e in drafted.before.entries} | {e.pid for e in drafted.after.entries}
    assert drafted.old == pytest.approx(plain.old)
    assert R.same_day("CLE", T("1976-11-04")) == []


# ====================================================================== 4. in season the lineups decide
IN_SEASON = [("NL", "1969-07-01"), ("AL", "1985-06-20"), ("NL", "2002-07-25"), ("AL", "2018-07-20")]


@pytest.mark.parametrize("lg,day", IN_SEASON)
def test_the_first_string_is_who_has_been_starting(R, lg, day):
    """For every club of the league: if the chart's man at a position has not started there in the
    club's last twenty games, then nobody who HAS started there is left without a first-string place at
    a position he started. And a man who has been with the club all through those games without starting
    one (idle) holds no regular place, this season or on the later cards."""
    checked = 0
    for c in R.league(lg, T(day)).values():
        assert c.in_season and c.window == R.WINDOW and c.games_played >= R.WINDOW
        card = c.card
        first = {s: (men[0][0] if men else None) for s, men in card.strings.items()}
        holds = {e.pid: s for s, e in first.items() if e is not None}
        for s, f in first.items():
            if f is not None and f.started(s) > 0:
                checked += 1
                continue
            for e in c.entries:
                if e.kind == "H" and not e.idle and e.started(s) > 0:
                    assert e.pid in holds and e.started(holds[e.pid]) > 0, (c.team, s, e.name)
        for h, cd in enumerate(c.cards):
            placed = {e.pid for men in cd.strings.values() for e, _ in men}
            assert not any(e.idle and e.pid in placed for e in c.entries), (c.team, h)
            idle = [e.idle for e, _ in cd.rotation]
            assert idle == sorted(idle), (c.team, h)                 # idle starters at the back of the queue
        for e in c.entries:
            if e.idle and e.kind == "H":
                assert not any(p in R.POS_LABELS for p, _ in e.recent)
            if e.idle and e.kind == "SP":
                assert e.started(R.STARTER) == 0
        for m in c.unplaced:
            assert m.last_played == 0 and m.pid not in {e.pid for e in c.entries}
            assert not {k for k in R._count(m.pid, c.season, 0, int(T(day).strftime("%Y%m%d")))}
    assert checked >= 8 * 10


def test_a_star_rookie_plays_and_a_man_who_has_stopped_playing_does_not(R):
    """Seattle, 1 July 2001. The game log: Ichiro Suzuki (debut 2 April 2001) started 18 of Seattle's
    last 20 games in right field; Jay Buhner, last year's right fielder, had not started a game all
    season. The chart has Suzuki first string in right and Buhner idle. Suzuki has no completed season,
    so his projection is the one any man with no record gets, right field ranks last in the league on
    it, and the weakness flag is WITHHELD ('no record') rather than shown."""
    day = T("2001-07-01")
    c = R.chart("SEA", day)
    assert c.games_played == 79 and c.window == 20
    rf = c.men("RF")[0][0]
    assert rf.pid == "suzukic01" and rf.rookie and rf.started("RF") == 18 and not rf.idle
    buhner = next(e for e in c.entries if e.pid == "buhneja01")
    assert buhner.idle and buhner.recent == () and R._count("buhneja01", 2001, 0, 20010701) == {}
    assert c.card.place("buhneja01") is None and any(e.pid == "buhneja01" for e in c.card.bench)
    assert R.chart("SEA", T("2001-03-01")).men("RF")[0][0].pid == "buhneja01"       # in spring it was still his
    s = c.slots["RF"]
    assert s.rank == s.of and s.flag == "" and s.held == R.HELD_NO_RECORD
    assert "RF" not in c.weaknesses and c.held["RF"] == R.HELD_NO_RECORD


def test_a_debutant_gets_his_role_from_the_games_he_has_started(R):
    """Derek Jeter debuted on 29 May 1995 and started 13 games at shortstop before 1 July (game log).
    His role comes from those dated starts, never from his season's games-by-position row. A man who
    debuted but has started nothing (Jermaine Clark, back with Seattle on 19 April 2001 after a Rule 5
    return, no start by 1 July) is left off the chart and listed as unplaced."""
    assert R._dated_role("jeterde01", 1995, 19950529) is None            # the morning of his debut: nothing yet
    assert R._dated_role("jeterde01", 1995, 19950601) == ("H", "SS")
    assert R._count("jeterde01", 1995, 0, 19950701) == {"SS": 13}
    c = R.chart("NYA", T("1995-07-01"))
    jeter = next(e for e in c.entries if e.pid == "jeterde01")
    assert (jeter.kind, jeter.pos, jeter.rookie) == ("H", "SS", True)
    assert c.men("SS")[0][0].started("SS") > jeter.started("SS") > 0     # the regular has started more lately
    sea = R.chart("SEA", T("2001-07-01"))
    assert [m.pid for m in sea.unplaced] == ["clarkje02"] and R._count("clarkje02", 2001, 0, 20010701) == {}
    assert "clarkje02" not in {e.pid for e in sea.entries}
    assert not hasattr(R, "_debut_role")                                 # the old reader of the season row is gone


def test_the_rotation_in_season_is_the_men_who_are_starting(R):
    """Houston, 31 July 1998 (the morning of the Randy Johnson trade, row 19980731 T SEA -> HOU). The five
    rotation places go to the five men who each started four of the club's last twenty games; Sid
    Fernandez, on the books but without a start all season, is idle at the back of the queue. So the
    newcomer pushes out a man who was actually pitching."""
    day = T("1998-07-31")
    c = R.chart("HOU", day)
    five = [e for e, _ in c.card.rotation[:5]]
    assert all(e.started(R.STARTER) == 4 and not e.idle for e in five)
    sid = next(e for e in c.entries if e.pid == "fernasi01")
    assert sid.idle and R._count("fernasi01", 1998, 0, 19980731) == {}
    assert c.card.place("fernasi01")[1] > 5
    m = R.marginal("HOU", day, add=[R.Piece(pid="johnsra05", from_team="SEA")])
    story = m.added[0]
    assert story["slot"] == "SP1" and story["regular"]
    assert story["displaces"]["pid"] in {e.pid for e in five} and story["displaces"]["recent"] == {"P": 4}
    assert story["displaced_to"] == "spare starter 6"
    assert m.blend == pytest.approx(m.old)                 # starters count the old way (squeeze not found)


def test_out_of_season_a_man_who_did_not_play_last_season_holds_no_regular_place(R):
    """The planned deal, for every club of both leagues on a winter date: no hitter without a big-league
    game last season is in the first three strings, and such starters queue behind every other starter.
    A man ARRIVING in a move is exempt: the club is getting him to play."""
    day = T("1997-12-15")
    seen = None
    for lg in ("AL", "NL"):
        for c in R.league(lg, day).values():
            assert c.window == 0 and not c.in_season
            for card in c.cards:
                assert not any(e.absent for men in card.strings.values() for e, _ in men), c.team
                absent = [e.absent for e, _ in card.rotation]
                assert absent == sorted(absent), c.team
            for e in c.entries:
                if e.absent and e.kind == "H" and (seen is None or e.proj[0] > seen[1].proj[0]):
                    seen = (c.team, e)
    team, man = seen
    other = next(code for code in R.league(R.league_of(team, 1998), day) if code != team)
    m = R.marginal(other, day, add=[man.pid])
    assert m.added[0]["string"] is not None                # as a newcomer he is dealt a place
    assert R.chart(team, day).card.place(man.pid) is None  # on his own club's chart he has none


# ====================================================================== 5. ranks and flags
@pytest.mark.parametrize("lg,day", [("AL", "1978-12-05"), ("NL", "1988-01-20"), ("AL", "1993-04-20"),
                                    ("NL", "2002-07-25"), ("AL", "2018-07-20")])
def test_league_ranks_are_a_permutation_and_flags_are_the_quarters(R, lg, day):
    """Ranks are 1..n with no gaps. The top quarter is flagged a strength and the bottom quarter a
    weakness, or the flag is withheld with a reason; nothing else is ever flagged; units are never
    withheld."""
    charts = R.league(lg, T(day))
    n = len(charts)
    assert n >= 10
    cut = math.ceil(n * R.FLAG_SHARE)
    one = next(iter(charts.values()))
    reasons = {R.HELD_OWN_MAN, R.HELD_BORROWED, R.HELD_NO_RECORD}
    for group, keys in (("slots", list(one.slots)), ("units", list(R.UNITS))):
        for k in keys:
            got = [getattr(c, group)[k] for c in charts.values()]
            assert sorted(s.rank for s in got) == list(range(1, n + 1)), f"{k}: ranks are not 1..{n}"
            assert all(s.of == n for s in got)
            by_rank = sorted(got, key=lambda s: s.rank)
            assert [s.value for s in by_rank] == sorted((s.value for s in got), reverse=True)
            for i, s in enumerate(by_rank):
                want = "strength" if i < cut else ("weakness" if i >= n - cut else "")
                if s.held:
                    assert group == "slots" and want and s.flag == "" and s.held in reasons, (k, i, s)
                else:
                    assert s.flag == want, (k, i, s)
    for c in charts.values():
        # (the slot "RP" is the same number as the unit "bullpen", so the lists name it once)
        assert set(c.strengths) == {k for k, s in {**c.units, **c.slots}.items() if s.flag == "strength" and k != "RP"}
        assert c.held == {k: s.held for k, s in c.slots.items() if s.held}
        for k, why in c.held.items():
            men = c.men(k)
            first = men[0][0] if men else None
            if why == R.HELD_NO_RECORD:
                assert first.rookie
            elif why == R.HELD_BORROWED:
                assert first.pos != k and first.started(k) == 0 and c.slots[k].rank <= cut
            elif why == R.HELD_OWN_MAN:
                proj, own = c.alt[k]
                assert own.pos == k and own is not first and proj > c.slots[k].value and c.slots[k].rank > n - cut


def test_an_expansion_club_with_no_players_is_not_ranked(R):
    """20 October 1976: Seattle and Toronto exist for 1977 but the expansion draft is on 5 November.
    They are in the league dict, unranked, with every flag withheld as 'thin roster', and the other
    twelve clubs are ranked 1 to 12 without them. The same for the 1993 and 1998 expansions."""
    for lg, day, new, n in (("AL", "1976-10-20", {"SEA", "TOR"}, 12), ("NL", "1992-10-20", {"COL", "FLO"}, 12),
                            ("NL", "1997-10-20", {"ARI"}, 15), ("AL", "1997-10-20", {"TBA"}, 13)):
        charts = R.league(lg, T(day))
        assert new <= set(charts) and len(charts) == n + len(new)
        for code, c in charts.items():
            every = list(c.slots.values()) + list(c.units.values())
            if code in new:
                assert len(c.entries) < R.MIN_MEMBERS_RANKED
                assert all(s.rank is None and s.of is None and s.flag == "" and s.held == R.HELD_THIN for s in every)
                assert c.strengths == [] and c.weaknesses == []
            else:
                assert all(s.of == n and 1 <= s.rank <= n for s in every)
        for k in R.UNITS:
            assert sorted(c.units[k].rank for code, c in charts.items() if code not in new) == list(range(1, n + 1))
        # a move valued for one of the old clubs is ranked against the same twelve
        code = next(c for c in charts if c not in new)
        m = R.marginal(code, T(day), remove=[charts[code].card.rotation[0][0].pid])
        assert m.before.units["club"].of == n and m.after.units["club"].of == n
    # after the draft they are ranked like anybody else
    assert R.chart("TOR", T("1977-03-20")).units["club"].of == 14


# ====================================================================== 6a. the wall
def _imports(module: str) -> set:
    tree = ast.parse((PIPE / f"{module}.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level >= 1 and node.module is None:
                found.update(a.name for a in node.names)
            elif node.level >= 1:
                found.add(node.module.split(".")[0])
            elif node.module and node.module.startswith("pipeline"):
                parts = node.module.split(".")
                found.update([parts[1]] if len(parts) > 1 else [a.name for a in node.names])
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name.startswith("pipeline."):
                    found.add(a.name.split(".")[1])
    return {m for m in found if (PIPE / f"{m}.py").exists()}


def _reachable(module: str) -> dict:
    chains = {module: [module]}
    stack = [module]
    while stack:
        m = stack.pop()
        for dep in sorted(_imports(m)):
            if dep not in chains:
                chains[dep] = chains[m] + [dep]
                stack.append(dep)
    return chains


def test_roster_never_imports_the_future_or_its_own_fit():
    chains = _reachable("roster")
    leaks = {m: " -> ".join(chains[m]) for m in ("outcomes", "realized", "reveal", "roster_fit") if m in chains}
    assert not leaks, f"pipeline/roster.py can reach the outcome side: {leaks}"
    assert "roster" in _reachable("roster_fit")          # the check can see an import when there is one


# ====================================================================== 6b. the time machine
def _clear_caches():
    for name, mod in list(sys.modules.items()):
        if name.startswith("pipeline.") and mod is not None:
            for attr in list(vars(mod).values()):
                clear = getattr(attr, "cache_clear", None)
                if callable(clear):
                    clear()


POS = ["G_c", "G_1b", "G_2b", "G_3b", "G_ss", "G_lf", "G_cf", "G_rf", "G_dh"]


class Wrecked:
    """Swap the loaders for copies in which everything dated on or after a cutoff is gone."""

    def __init__(self):
        from pipeline import metric, roster, seasons, sources
        self.metric, self.roster, self.seasons, self.sources = metric, roster, seasons, sources
        _clear_caches()
        self.real = {"stints": metric.player_stints(), "transactions": sources.transactions(),
                     "people": sources.people(), "appearances": sources.appearances(),
                     "teams": sources.teams(), "games": sources.games()}
        self.bounds = dict(seasons.season_bounds())      # the REAL calendar: used only to decide what to destroy
        self.deaths = dict(roster._deaths())
        self.gamelog = roster._gamelog_path
        self.tmp = tempfile.TemporaryDirectory(prefix="fleeced_wrecked_")
        self.saved = {}

    def _patch_fn(self, mod, name, fn):
        if (mod, name) not in self.saved:
            self.saved[(mod, name)] = getattr(mod, name)
        setattr(mod, name, fn)

    def _patch(self, mod, name, value):
        self._patch_fn(mod, name, lambda value=value: value)

    def wreck(self, cutoff: pd.Timestamp, keep_stints: set = frozenset(), movers_from: dict | None = None):
        """keep_stints: {(pid, stint)} this-season stints a player in the move finished before it.
        movers_from: {pid: the club he is leaving} for the players in the moves being valued."""
        r = self.real
        movers_from = movers_from or {}
        rng = np.random.default_rng(int(cutoff.strftime("%Y%m%d")))
        y = cutoff.year
        start, end = (self.bounds[y][0], self.bounds[y][1]) if y in self.bounds else (None, None)
        # A season's totals are dated before the cutoff only if its LAST game is. Otherwise the season of the
        # cutoff year is unfinished business: its totals are destroyed, whatever roster.py believes.
        season_done = end is not None and end < cutoff
        season = y + 1 if season_done else y
        in_progress = (not season_done) and start is not None and start < cutoff
        cut = cutoff.strftime("%Y%m%d")

        # ---- people: no debut on or after the cutoff
        p = r["people"].copy()
        p.loc[p.debut >= cutoff, "debut"] = pd.NaT
        p["final_game"] = pd.NaT
        self._patch(self.sources, "people", p)
        debut_now = set(p.pid[(p.debut.dt.year == season) & (p.debut < cutoff)])   # debuted this season, before the cutoff

        # ---- the WAR file
        st = r["stints"]
        st = st[st.year <= season].copy()
        this = (st.year == season).values
        pid, stint = st.pid.values, st.stint.values
        kept = np.array([(a, int(b)) in keep_stints for a, b in zip(pid, stint)]) if in_progress else np.zeros(len(st), bool)
        mover = np.array([a in movers_from for a in pid]) if in_progress else np.zeros(len(st), bool)
        debut_row = np.array([(a in debut_now) and int(b) == 1 for a, b in zip(pid, stint)])
        junk = this & ~kept
        n = int(junk.sum())
        st.loc[junk, "war"] = rng.choice([-9.9, 9.9, 14.0], n)
        st.loc[junk, "war_bat"] = st.loc[junk, "war"]
        st.loc[junk, "war_pitch"] = 0.0
        st.loc[junk, "pa"] = rng.choice([1.0, 999.0], n)
        st.loc[junk, "ipouts"] = rng.choice([0.0, 2.0, 999.0], n)
        st.loc[junk, "g"] = 199.0
        st.loc[junk, "gs_p"] = rng.choice([0.0, 99.0], n)
        st.loc[junk, "ops_plus"] = 400.0
        st.loc[junk, "era_plus"] = 400.0
        lost_club = this & ~kept & ~mover & ~debut_row
        st.loc[lost_club, "team"] = "ZZZ"                       # which club he played for this season: unknown
        self._patch(self.metric, "player_stints", st)

        # ---- transactions: nothing dated on or after the cutoff, and nothing the chart may not yet count
        tr = r["transactions"]
        vague_month = (tr.day == 0) & (tr.month > 0) & (tr.year == cutoff.year) & (tr.month == cutoff.month)
        vague_year = (tr.month == 0) & (tr.year == cutoff.year) & (start is None or cutoff <= start)
        self._patch(self.sources, "transactions", tr[(tr.date < cut) & ~vague_month & ~vague_year].copy())

        # ---- games by position: later seasons gone, this season scrambled for everybody. The one row left
        #      alone is a mover's row with the club he is leaving (what players.py reads for him).
        ap = r["appearances"]
        ap = ap[ap.year <= season].copy()
        this = (ap.year == season).values
        keep = np.array([in_progress and movers_from.get(a) == t for a, t in zip(ap.pid, ap.team)])
        scr = this & ~keep
        m = int(scr.sum())
        for col in POS:
            ap.loc[scr, col] = rng.integers(0, 160, m)
        ap.loc[scr, "G_p"] = rng.choice([0, 70], m)
        ap.loc[scr, "G_all"] = 161
        ap.loc[scr, "GS"] = rng.choice([0, 35], m)
        self._patch(self.sources, "appearances", ap)

        # ---- club records
        t = r["teams"].copy()
        fut = t.year >= season
        k = int(fut.sum())
        for col, lo, hi in (("w", 40, 120), ("l", 40, 120), ("rank", 1, 7), ("r", 400, 1000), ("ra", 400, 1000)):
            t.loc[fut, col] = rng.integers(lo, hi, k)
        self._patch(self.sources, "teams", t)

        # ---- games: every game on or after the cutoff is DELETED (the calendar has nothing to stand on but
        #      what was played); a game begun earlier and finished later keeps its day and loses its score
        g = r["games"]
        g = g[g.date < cutoff].copy()
        late = (g.known >= cutoff).values
        q = int(late.sum())
        g.loc[late, "vis_r"] = rng.integers(0, 12, q)
        g.loc[late, "home_r"] = rng.integers(0, 12, q)
        self._patch(self.sources, "games", g)

        # ---- the raw game log the lineups are parsed from: a copy cut off at the cutoff; later years: no file
        real_path = self.gamelog
        cut_file = Path(self.tmp.name) / f"gl{y}_{cut}.txt"
        src = real_path(y)
        if src.exists():
            with open(src, encoding="latin-1") as fh, open(cut_file, "w", encoding="latin-1") as out:
                for line in fh:
                    if line[:10].strip('",') < cut:
                        out.write(line)
        missing = Path(self.tmp.name) / "no_such_file.txt"

        def path(year, y=y, cut_file=cut_file):
            return real_path(year) if year < y else (cut_file if year == y else missing)

        self._patch_fn(self.roster, "_gamelog_path", path)

        _clear_caches()
        cut_i = int(cut)
        self._patch(self.roster, "_deaths", {k: v for k, v in self.deaths.items() if v < cut_i})

    def restore(self):
        for (mod, name), fn in self.saved.items():
            setattr(mod, name, fn)
        self.saved = {}
        _clear_caches()


def _standing(s) -> tuple:
    return (round(s.value, 10), s.rank, s.of, s.flag, s.held)


def _chart_snapshot(charts: dict) -> dict:
    out = {}
    for code, c in sorted(charts.items()):
        out[code] = {
            "season": (c.season, c.in_season, round(c.frac_left, 12), c.league, c.dh, c.games_played, c.window),
            "men": sorted((e.pid, e.kind, e.pos, e.age, tuple(round(x, 10) for x in e.proj), e.elig, e.reach,
                           e.recent, e.idle, e.rookie, e.absent) for e in c.entries),
            "unplaced": [m.pid for m in c.unplaced],
            "slots": {k: _standing(s) for k, s in c.slots.items()},
            "units": {k: _standing(s) for k, s in c.units.items()},
            "deal": [{s: [e.pid for e, _ in men] for s, men in card.strings.items()} for card in c.cards],
            "queues": [([e.pid for e, _ in card.rotation], [e.pid for e, _ in card.bullpen], [e.pid for e in card.bench])
                       for card in c.cards],
            "later": [{k: round(v, 10) for k, v in card.unit.items()} for card in c.cards],
        }
    return out


def _marginal_snapshot(m) -> dict:
    return {"chart": [round(x, 10) for x in m.chart], "old": [round(x, 10) for x in m.old],
            "blend": [round(x, 10) for x in m.blend],
            "by_unit": [{k: round(v, 10) for k, v in d.items()} for d in m.by_unit],
            "blend_by_unit": [{k: round(v, 10) for k, v in d.items()} for d in m.blend_by_unit],
            "added": [(d["pid"], d["pos"], d["slot"], (d["displaces"] or {}).get("pid"), d["displaced_to"],
                       tuple(round(x, 10) for x in d["proj"])) for d in m.added],
            "removed": [(d["pid"], d["pos"], d["slot"], (d["next_up"] or {}).get("pid"), d["next_up_from"],
                         tuple(round(x, 10) for x in d["proj"])) for d in m.removed],
            "skipped": [(d["pid"], d["side"]) for d in m.skipped], "notes": list(m.notes),
            "ranks": [{k: _standing(s) for k, s in {**c.slots, **c.units}.items()} for c in (m.before, m.after)]}


def _trades_on(date: pd.Timestamp) -> list:
    """[(club, add pieces, remove pieces)] for both sides of every two-club trade dated `date`."""
    from pipeline import moves, roster
    out = []
    for tr in moves.trades():
        if tr.date != date or len(tr.teams) != 2 or "bad_date" in tr.flags:
            continue
        for side in tr.teams:
            add = [roster.Piece(pid=a.pid, from_team=a.from_team, to_team=a.to_team) for a in tr.gets(side) if a.kind == "mlb" and a.pid]
            rem = [roster.Piece(pid=a.pid, from_team=a.from_team, to_team=a.to_team) for a in tr.gives(side) if a.kind == "mlb" and a.pid]
            if add or rem:
                out.append((side, add, rem))
    return out


def _run(world: Wrecked, date: pd.Timestamp) -> tuple:
    """(charts and trade values in the real data, the same in the wrecked copy, how many of each)."""
    from pipeline import players, roster
    deals = _trades_on(date)

    # what-ifs about men who did NOT move that day: the best-projected man of three clubs in each league,
    # taken away as a bare id and as Piece(moving=False), and given as a bare id to the next club along.
    # None of them may read anything of the season in progress.
    probes = []
    for lg in ("AL", "NL"):
        clubs = sorted((code, c) for code, c in roster.league(lg, date).items() if c.entries)
        for i, (code, c) in enumerate(clubs[:3]):
            top = max(c.entries, key=lambda e: (e.proj[0], e.pid))
            probes.append((code, clubs[i + 1][0], top.pid))

    def build():
        charts = {lg: _chart_snapshot(roster.league(lg, date)) for lg in ("AL", "NL")}
        vals = [_marginal_snapshot(roster.marginal(side, date, add=add, remove=rem)) for side, add, rem in deals]
        for code, other, pid in probes:
            vals.append(_marginal_snapshot(roster.marginal(code, date, remove=[roster.Piece(pid=pid, moving=False)])))
            vals.append(_marginal_snapshot(roster.marginal(code, date, remove=[pid])))
            vals.append(_marginal_snapshot(roster.marginal(other, date, add=[pid])))
        cal = roster.season_point(date)
        return charts, vals, cal

    real = build()
    y = date.year
    in_progress = y in world.bounds and world.bounds[y][0] < date <= world.bounds[y][1]
    keep, movers_from = set(), {}
    book = players.book()
    for side, add, rem in deals:
        for p in add + rem:
            movers_from[p.pid] = p.from_team
            if in_progress:
                done, _ = book.split_at_move(p.pid, date, p.from_team, p.to_team)
                keep.update((p.pid, int(s.stint)) for s in done)
    world.wreck(date, keep, movers_from)
    try:
        wrecked = build()
    finally:
        world.restore()
    n_charts = sum(len(v) for v in real[0].values())
    return real, wrecked, n_charts, len(deals)


STRIKE = ["1994-07-21", "1981-05-20"]                  # the Boskie trade; the busiest trading day before the 1981 strike
STRIKE_FULL = ["1981-06-08", "1981-07-10", "1981-08-20", "1994-07-31", "1994-08-25", "2020-08-31"]
EDGES_FULL = ["1993-10-05", "1993-10-08", "1994-09-20", "1994-09-28", "1989-04-03", "1989-04-04"]


def _dates() -> dict:
    """Sample dates. In-season ones are the busiest trading days of their seasons (so real trades are
    valued too). The strike seasons get dates of their own: the game leaves their in-season decisions
    out, but the layer must be clean there all the same, and they are where a calendar leak shows."""
    from pipeline import moves, roster
    by_season: dict = {}
    for tr in moves.trades():
        if "bad_date" in tr.flags or len(tr.teams) != 2:
            continue
        if roster.season_point(tr.date).in_season and tr.date.year not in (1981, 1994, 2020):
            by_season.setdefault(tr.date.year, {}).setdefault(tr.date, 0)
            by_season[tr.date.year][tr.date] += 1
    busiest = {y: max(d, key=lambda k: (d[k], k)) for y, d in by_season.items()}
    mid_years = (1973, 1979, 1986, 1992, 1998, 2004, 2011, 2017) if FULL else (1976, 1997, 2016)
    off = ["1971-12-10", "1977-03-20", "1983-12-08", "1989-03-25", "1995-12-15", "2002-03-20", "2008-12-10",
           "2014-03-20", "2019-12-11"] if FULL else ["1974-12-05", "1991-03-20", "2012-12-06"]
    return {"mid": [busiest[y] for y in mid_years if y in busiest], "off": [T(d) for d in off],
            "strike": [T(d) for d in STRIKE + (STRIKE_FULL if FULL else [])],
            "edges": [T(d) for d in (EDGES_FULL if FULL else [])]}


@pytest.fixture(scope="module")
def world():
    w = Wrecked()
    yield w
    w.restore()
    w.tmp.cleanup()


def _first_difference(a: tuple, b: tuple) -> str:
    if a[2] != b[2]:
        return f"the calendar: {a[2]} became {b[2]}"
    a, b = a[0], b[0]
    for lg in a:
        for code in a[lg]:
            if code not in b[lg]:
                return f"{code}: no chart in the wrecked copy"
            for part in a[lg][code]:
                if a[lg][code][part] != b[lg][code][part]:
                    return f"{code} {part}: {str(a[lg][code][part])[:160]} became {str(b[lg][code][part])[:160]}"
    return "?"


def _identical(world, dates: list) -> tuple:
    charts = deals = 0
    for date in dates:
        real, wrecked, n, d = _run(world, date)
        assert real[2] == wrecked[2], f"{date.date()}: the calendar changed when the future was destroyed: {real[2]} became {wrecked[2]}"
        assert real[0] == wrecked[0], f"{date.date()}: a chart changed when the future was destroyed: {_first_difference(real, wrecked)}"
        assert real[1] == wrecked[1], f"{date.date()}: the value of a trade changed when the future was destroyed"
        charts, deals = charts + n, deals + d
    return charts, deals


def test_offseason_charts_survive_a_wrecked_future(world):
    """Winter and spring dates: everything from that day on is destroyed, the coming season included."""
    d = _dates()
    charts, deals = _identical(world, d["off"] + d["edges"])
    assert charts >= 70
    print(f"\n  offseason: {charts} charts and {deals} trade sides rebuilt in a wrecked future, all identical")


def test_mid_season_charts_survive_a_wrecked_future(world):
    """The busiest trading day of each sampled season: every game, every lineup, every stat line and every
    move from that morning on is destroyed, and this season's clubs are scrambled for everybody not in
    the move. Nothing of the calendar is kept: the season in progress simply stops the night before."""
    charts, deals = _identical(world, _dates()["mid"])
    assert charts >= 70 and deals >= 3
    print(f"\n  mid-season: {charts} charts and {deals} trade sides rebuilt in a wrecked future, all identical")


def test_strike_season_charts_survive_a_wrecked_future(world):
    """1981 and 1994, before the strikes. With the rest of the season deleted, a chart that knew how
    long the season would run (the fault found in review) cannot come out the same."""
    charts, deals = _identical(world, _dates()["strike"])
    assert charts >= 48 and deals >= 3
    print(f"\n  strike seasons: {charts} charts and {deals} trade sides rebuilt in a wrecked future, all identical")


def test_the_time_machine_can_see_a_projection_that_peeks(world):
    """The proof is only worth something if a real leak would trip it. Here every roster member's
    projection is made to peek at the season that has not happened yet; the check must notice."""
    from pipeline import players, projection
    real_project = projection.project

    def peeking(st, n, consts_, **kw):
        out = real_project(st, n, consts_, **kw)
        future = players.book().season_line(st.pid, st.season)
        out[0] = max(out[0] + 0.5 * future.war, 0.0)
        return out

    projection.project = peeking
    try:
        real, wrecked, _, _ = _run(world, T("1991-03-20"))
    finally:
        projection.project = real_project
        _clear_caches()
    assert real[0] != wrecked[0], "a planted leak went unnoticed: the time machine is not working"


def test_the_time_machine_can_see_a_calendar_that_peeks(world, R):
    """The fault found in review, planted again: the calendar is made to read the shape of the season in
    progress (its last day, its games per day) off the season itself. On 21 July 1994 the check must notice."""
    honest = R._outlook

    def peeking(year):
        shape = R._season_shape(year)
        return (shape[0], shape[1], shape[2]) if shape is not None else honest(year)

    R._outlook = peeking
    try:
        real, wrecked, _, _ = _run(world, T("1994-07-21"))
    finally:
        R._outlook = honest
        _clear_caches()
    assert real[2] != wrecked[2] and real[0] != wrecked[0], "a planted calendar leak went unnoticed"


def test_the_time_machine_can_see_a_lineup_count_that_peeks(world, R):
    """A lineup reader that counts a man's starts over the whole season, not just up to the date."""
    honest = R._count

    def peeking(pid, year, lo, hi):
        return honest(pid, year, lo, 99999999)

    R._count = peeking
    try:
        real, wrecked, _, _ = _run(world, T("1997-07-31"))
    finally:
        R._count = honest
        _clear_caches()
    assert real[0] != wrecked[0], "a planted lineup leak went unnoticed"
