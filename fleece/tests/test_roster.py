"""The club depth chart (pipeline/roster.py): membership rules, the arithmetic of a change,
league ranks, and proof that a chart never sees its own future.

Four groups of checks.

1. WHO A CLUB HAD. Hand-checkable cases read from the transaction file, the WAR file and
   Lahman's People table. Each test says which rows it rests on, so it can be checked by eye.

2. WHAT A CHANGE IS WORTH. Adding and removing the same man is worth nothing; the same star
   is worth less where the club is strong than where it is weak; the numbers add up; the
   blend follows the fitted shares; a player to be named later is never looked up.

3. RANKS. Every position and unit is ranked 1..n across the league with no gaps or ties, and
   the strength / weakness flags are the top and bottom quarter.

4. THE WALL AND THE TIME MACHINE. roster.py may not import the outcome side or its own
   fitting module. Then, for a sample of dates in winter, spring and mid-season across the
   decades, a second copy of the data is built in which everything dated on or after the
   date is deleted or scrambled, and every club's chart in both leagues, the value of
   the real trades made that day, and a handful of what-ifs about men who did not move
   (each club's best player taken away) must come out IDENTICAL, league ranks included.

   What the wrecked copy destroys (stricter than tests/test_no_leak.py, which this follows):
     * WAR-file rows of later seasons are deleted; rows of the season in progress get
       nonsense numbers AND a nonsense club;
     * every transaction dated on or after the date is deleted (all types), and so is every
       transaction whose day or month is unknown and which the chart may not yet count;
     * debuts and deaths on or after the date are erased;
     * games-by-position rows of this season and later are deleted or scrambled;
     * later scores, standings and club records are scrambled.
   What is left intact, and why (the documented exceptions):
     * the season calendar and which league a club plays in (rules public beforehand);
     * for a man who debuted this season before the date: which club he debuted with and
       that club's games-by-position row for him (roster._debut_role: what position a man
       plays was known to everybody on the day; his projection does not use it);
     * for the players IN the move being valued, exactly what grade.py already reads:
       this season's clubs in order, the stints finished before the move, and the old
       club's games-by-position row (players.py; proved separately in test_no_leak.py).

Everything but the time machine runs in about ten seconds; the time machine takes about a
minute and a half (it rebuilds the whole data world seven times). Set FLEECED_LEAK_FULL=1
for more dates.
"""
import ast
import os
import sys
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


# ====================================================================== 2. what a change is worth
SAMPLE = [("NYA", "1978-12-05"), ("LAN", "1988-01-20"), ("ATL", "1996-03-15"), ("SEA", "2001-12-12"),
          ("SLN", "2011-02-10"), ("KCA", "1985-06-20"), ("SFN", "2002-07-25"), ("BOS", "2018-07-20")]


@pytest.mark.parametrize("team,day", SAMPLE)
def test_units_add_up_and_slots_are_the_first_string(R, team, day):
    c = R.chart(team, T(day))
    card = c.card
    assert card.unit["club"] == pytest.approx(card.unit["lineup"] + card.unit["rotation"] + card.unit["bullpen"])
    field = [s for s in c.slot_names() if not s.startswith("SP") and s != "RP"]
    assert card.unit["lineup"] == pytest.approx(sum(card.slot[s] for s in field) + card.unit["bench"])
    for s in field:
        men = c.men(s)
        assert card.slot[s] == pytest.approx(men[0][1] if men else 0.0)
    # nobody is dealt to two places, and every man with a place is a member
    placed = [e.pid for s in field for e, _ in c.men(s)] + [e.pid for e in card.bench]
    assert len(placed) == len(set(placed)) == sum(1 for e in c.entries if e.kind == "H")
    assert [e.proj[0] for e, _ in card.rotation] == sorted((e.proj[0] for e, _ in card.rotation), reverse=True)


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
    chart moves him there and the two additions come to the same thing (the 1988 Dodgers: a first baseman
    sends Pedro Guerrero to third, where he had played). So: never worth MORE at the strong position, and
    strictly less in most of the sample."""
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
    """St. Louis, February 2011 (chart: Albert Pujols first string at first base, third base the weakest
    position). A five-win first baseman who can play nowhere else has no place to start, a five-win third
    baseman does; the old way gives both the same five wins."""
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
        assert (b.rank, b.of, b.flag) == (s.rank, s.of, s.flag), k
    assert m.after.units["rotation"].rank >= m.before.units["rotation"].rank
    assert m.after.units["rotation"].value < m.before.units["rotation"].value
    assert all(s.rank is not None and 1 <= s.rank <= s.of for s in m.after.slots.values())


def test_a_what_if_in_season_reads_completed_seasons_only(R):
    """A man who did not really move that day (Piece(moving=False)) is valued exactly as the chart has him."""
    day = T("1997-07-10")
    c = R.chart("SEA", day)
    top = max(c.entries, key=lambda e: e.proj[0])
    m = R.marginal("SEA", day, remove=[R.Piece(pid=top.pid, moving=False)])
    assert m.removed[0]["proj"][:3] == pytest.approx(list(top.proj[:3]))
    assert m.old[0] == pytest.approx(-top.proj[0])
    assert m.before.units["club"].value == pytest.approx(c.units["club"].value)


def test_the_blend_follows_the_fitted_shares(R):
    """share = squeeze x fade, unit by unit. With the squeeze switched off for a unit the blend is the old
    way there; switched on, this season's blend is the chart."""
    import copy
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
            want = sum(m.share[h][u] * m.by_unit[h][u] + (1 - m.share[h][u]) * m.old_by_unit[h][u]
                       for u in ("lineup", "rotation", "bullpen"))
            assert m.blend[h] == pytest.approx(want)
        if sq["rotation"] == 0.0 and sq["lineup"] == 1.0:
            only_ace = R.marginal("LAN", day, remove=[ace.pid], consts=consts)
            assert only_ace.blend == pytest.approx(only_ace.old)          # a starter counts the old way
            only_bat = R.marginal("LAN", day, remove=[bat.pid], consts=consts)
            assert only_bat.blend[0] == pytest.approx(only_bat.chart[0])  # a hitter through the chart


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


def test_the_blend_sits_between_the_chart_and_the_old_way(R):
    date = T("2001-12-12")
    c = R.chart("SEA", date)
    slot = max(R.FIELD, key=lambda s: c.card.slot[s])
    m = R.marginal("SEA", date, add=[R.Piece(proj=[4.0, 4.0, 4.0], kind="H", pos=slot)])
    for h in range(3):
        lo, hi = sorted((m.chart[h], m.old[h]))
        assert lo - 1e-9 <= m.blend[h] <= hi + 1e-9
        assert 0.0 <= m.fade[h]["lineup"] <= 1.0
    assert m.fade[0]["lineup"] == 1.0 and m.fade[1]["lineup"] <= 1.0 and m.fade[2]["lineup"] <= m.fade[1]["lineup"]
    assert m.fit == pytest.approx([b - o for b, o in zip(m.blend, m.old)])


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


# ====================================================================== 3. ranks and flags
@pytest.mark.parametrize("lg,day", [("AL", "1978-12-05"), ("NL", "1988-01-20"), ("AL", "1993-04-20"),
                                    ("NL", "2002-07-25"), ("AL", "2018-07-20")])
def test_league_ranks_are_a_permutation_and_flags_are_the_quarters(R, lg, day):
    import math
    charts = R.league(lg, T(day))
    n = len(charts)
    assert n >= 10
    cut = math.ceil(n * R.FLAG_SHARE)
    one = next(iter(charts.values()))
    for group, keys in (("slots", list(one.slots)), ("units", list(R.UNITS))):
        for k in keys:
            got = [getattr(c, group)[k] for c in charts.values()]
            assert sorted(s.rank for s in got) == list(range(1, n + 1)), f"{k}: ranks are not 1..{n}"
            assert all(s.of == n for s in got)
            by_rank = sorted(got, key=lambda s: s.rank)
            assert [s.value for s in by_rank] == sorted((s.value for s in got), reverse=True)
            assert [s.flag for s in by_rank] == ["strength"] * cut + [""] * (n - 2 * cut) + ["weakness"] * cut
    c = one
    # (the slot "RP" is the same number as the unit "bullpen", so the lists name it once)
    assert set(c.strengths) == {k for k, s in {**c.units, **c.slots}.items() if s.flag == "strength" and k != "RP"}


# ====================================================================== 4a. the wall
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


# ====================================================================== 4b. the time machine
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
        self.bounds = seasons.season_bounds()
        self.deaths = dict(roster._deaths())
        self.saved = {}

    def _patch(self, mod, name, value):
        if (mod, name) not in self.saved:
            self.saved[(mod, name)] = getattr(mod, name)
        setattr(mod, name, lambda value=value: value)

    def wreck(self, cutoff: pd.Timestamp, keep_stints: set = frozenset(), movers: set = frozenset()):
        """keep_stints: {(pid, stint)} this-season stints a player in the move finished before it.
        movers: ids of the players in the moves being valued."""
        r = self.real
        rng = np.random.default_rng(int(cutoff.strftime("%Y%m%d")))
        y = cutoff.year
        start, end = (self.bounds[y][0], self.bounds[y][1]) if y in self.bounds else (None, None)
        in_season = start is not None and start <= cutoff <= end
        season = y if (start is None or cutoff <= end) else y + 1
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
        kept = np.array([(a, int(b)) in keep_stints for a, b in zip(pid, stint)]) if in_season else np.zeros(len(st), bool)
        mover = np.array([a in movers for a in pid]) if in_season else np.zeros(len(st), bool)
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

        # ---- games by position: later seasons gone, this season scrambled
        ap = r["appearances"]
        ap = ap[ap.year <= season].copy()
        this = (ap.year == season).values
        debut_club = {a: t for a, t, b, yy in zip(st.pid, st.team, st.stint, st.year)
                      if yy == season and int(b) == 1 and a in debut_now}
        keep = np.array([(a in movers and in_season) or debut_club.get(a) == t for a, t in zip(ap.pid, ap.team)])
        scr = this & ~keep
        m = int(scr.sum())
        for col in POS:
            ap.loc[scr, col] = rng.integers(0, 160, m)
        ap.loc[scr, "G_p"] = rng.choice([0, 70], m)
        ap.loc[scr, "G_all"] = 161
        ap.loc[scr, "GS"] = rng.choice([0, 35], m)
        self._patch(self.sources, "appearances", ap)

        # ---- club records and scores
        t = r["teams"].copy()
        fut = t.year >= season
        k = int(fut.sum())
        for col, lo, hi in (("w", 40, 120), ("l", 40, 120), ("rank", 1, 7), ("r", 400, 1000), ("ra", 400, 1000)):
            t.loc[fut, col] = rng.integers(lo, hi, k)
        self._patch(self.sources, "teams", t)
        g = r["games"].copy()
        later = (g.date >= cutoff) | (g.known >= cutoff)
        q = int(later.sum())
        vis = rng.integers(0, 12, q)
        g.loc[later, "vis_r"] = vis
        g.loc[later, "home_r"] = (vis + rng.integers(1, 9, q)) % 13
        self._patch(self.sources, "games", g)

        _clear_caches()
        self._patch(self.seasons, "season_bounds", self.bounds)           # the calendar is public beforehand
        cut_i = int(cut)
        self._patch(self.roster, "_deaths", {k: v for k, v in self.deaths.items() if v < cut_i})

    def restore(self):
        for (mod, name), fn in self.saved.items():
            setattr(mod, name, fn)
        self.saved = {}
        _clear_caches()


def _chart_snapshot(charts: dict) -> dict:
    out = {}
    for code, c in sorted(charts.items()):
        out[code] = {
            "season": (c.season, c.in_season, round(c.frac_left, 12), c.league, c.dh),
            "men": sorted((e.pid, e.kind, e.pos, e.age, tuple(round(x, 10) for x in e.proj), e.elig, e.reach)
                          for e in c.entries),
            "slots": {k: (round(s.value, 10), s.rank, s.of, s.flag) for k, s in c.slots.items()},
            "units": {k: (round(s.value, 10), s.rank, s.of, s.flag) for k, s in c.units.items()},
            "deal": [{s: [e.pid for e, _ in men] for s, men in card.strings.items()} for card in c.cards],
            "later": [{k: round(v, 10) for k, v in card.unit.items()} for card in c.cards],
        }
    return out


def _marginal_snapshot(m) -> dict:
    return {"chart": [round(x, 10) for x in m.chart], "old": [round(x, 10) for x in m.old],
            "blend": [round(x, 10) for x in m.blend], "by_unit": [{k: round(v, 10) for k, v in d.items()} for d in m.by_unit],
            "added": [(d["pid"], d["slot"], (d["displaces"] or {}).get("pid"), d["displaced_to"],
                       tuple(round(x, 10) for x in d["proj"])) for d in m.added],
            "removed": [(d["pid"], d["slot"], (d["next_up"] or {}).get("pid"), d["next_up_from"],
                         tuple(round(x, 10) for x in d["proj"])) for d in m.removed],
            "skipped": [(d["pid"], d["side"]) for d in m.skipped],
            "ranks": [{k: (round(s.value, 10), s.rank, s.of, s.flag) for k, s in {**c.slots, **c.units}.items()}
                      for c in (m.before, m.after)]}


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
    from pipeline import players, roster, seasons
    sp = seasons.locate(date)
    deals = _trades_on(date)

    # what-ifs about men who did NOT move that day: the best-projected man of three clubs in each league,
    # taken away (roster.Piece(moving=False): he must be read from completed seasons only)
    probes = []
    for lg in ("AL", "NL"):
        for code, c in sorted(roster.league(lg, date).items())[:3]:
            if c.entries:
                top = max(c.entries, key=lambda e: (e.proj[0], e.pid))
                probes.append((code, top.pid))

    def build():
        charts = {lg: _chart_snapshot(roster.league(lg, date)) for lg in ("AL", "NL")}
        vals = [_marginal_snapshot(roster.marginal(side, date, add=add, remove=rem)) for side, add, rem in deals]
        vals += [_marginal_snapshot(roster.marginal(code, date, remove=[roster.Piece(pid=pid, moving=False)]))
                 for code, pid in probes]
        return charts, vals

    real = build()
    keep, movers = set(), set()
    book = players.book()
    for side, add, rem in deals:
        for p in add + rem:
            movers.add(p.pid)
            if sp.in_season:
                done, _ = book.split_at_move(p.pid, date, p.from_team, p.to_team)
                keep.update((p.pid, int(s.stint)) for s in done)
    world.wreck(date, keep, movers)
    try:
        wrecked = build()
    finally:
        world.restore()
    n_charts = sum(len(v) for v in real[0].values())
    return real, wrecked, n_charts, len(deals)


def _dates() -> dict:
    """Sample dates. In-season ones are the busiest trading days of their seasons (so real trades
    are valued too); 1981, 1994 and 2020 are not used in season, as in the game."""
    from pipeline import moves, seasons
    by_season: dict = {}
    for tr in moves.trades():
        if "bad_date" in tr.flags or len(tr.teams) != 2:
            continue
        if seasons.locate(tr.date).in_season and tr.date.year not in (1981, 1994, 2020):
            by_season.setdefault(tr.date.year, {}).setdefault(tr.date, 0)
            by_season[tr.date.year][tr.date] += 1
    busiest = {y: max(d, key=lambda k: (d[k], k)) for y, d in by_season.items()}
    mid_years = (1973, 1979, 1986, 1992, 1998, 2004, 2011, 2017) if FULL else (1976, 1997, 2016)
    off = ["1971-12-10", "1977-03-20", "1983-12-08", "1989-03-25", "1995-12-15", "2002-03-20", "2008-12-10",
           "2014-03-20", "2019-12-11"] if FULL else ["1974-12-05", "1991-03-20", "2012-12-06"]
    return {"mid": [busiest[y] for y in mid_years if y in busiest], "off": [T(d) for d in off]}


@pytest.fixture(scope="module")
def world():
    return Wrecked()


def _first_difference(a: dict, b: dict) -> str:
    for lg in a:
        for code in a[lg]:
            if code not in b[lg]:
                return f"{code}: no chart in the wrecked copy"
            for part in a[lg][code]:
                if a[lg][code][part] != b[lg][code][part]:
                    return f"{code} {part}: {str(a[lg][code][part])[:160]} became {str(b[lg][code][part])[:160]}"
    return "?"


def test_offseason_charts_survive_a_wrecked_future(world):
    """Winter and spring dates: everything from that day on is destroyed, the coming season included."""
    charts = deals = 0
    for date in _dates()["off"]:
        real, wrecked, n, d = _run(world, date)
        assert real[0] == wrecked[0], f"{date.date()}: a chart changed when the future was destroyed: {_first_difference(real[0], wrecked[0])}"
        assert real[1] == wrecked[1], f"{date.date()}: the value of a trade changed when the future was destroyed"
        charts, deals = charts + n, deals + d
    assert charts >= 70
    print(f"\n  offseason: {charts} charts and {deals} trade sides rebuilt in a wrecked future, all identical")


def test_mid_season_charts_survive_a_wrecked_future(world):
    """The busiest trading day of each sampled season: every game, every stat line and every move from
    that morning on is destroyed, and this season's clubs are scrambled for everybody not in the move."""
    charts = deals = 0
    for date in _dates()["mid"]:
        real, wrecked, n, d = _run(world, date)
        assert real[0] == wrecked[0], f"{date.date()}: a chart changed when the future was destroyed: {_first_difference(real[0], wrecked[0])}"
        assert real[1] == wrecked[1], f"{date.date()}: the value of a trade changed when the future was destroyed"
        charts, deals = charts + n, deals + d
    assert charts >= 70 and deals >= 3
    print(f"\n  mid-season: {charts} charts and {deals} trade sides rebuilt in a wrecked future, all identical")


def test_the_time_machine_can_see_a_leak(world):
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
