"""Proof that the process grade never sees a move's own future.

Two independent checks.

1. THE WALL (static). The modules that build the grade and the cards shown before the
   answer may not import, directly or through any chain of imports, the two modules that
   know how things turned out (outcomes.py, realized.py) or the reveal builder.

2. THE TIME MACHINE (dynamic). Pick a date. Build a second copy of the data in which
   everything that happened after that date is destroyed:
       * every player's stats for later seasons are deleted; stats for the rest of the
         current season are overwritten with nonsense;
       * every game result from that date on is replaced with a random score;
       * final standings, awards and All-Star games after the date are scrambled or removed;
       * later salaries are multiplied by nonsense; later transactions are deleted.
   Then grade the decisions made on that date again, inside the wrecked copy. The verdict,
   the key factor, every number behind them, and the card the player sees must come out
   IDENTICAL to the real build. If any part of the grade looked at the future, it would
   read nonsense and the answer would change.

   Grade v2 adds three decision-side layers, and the wrecked world reaches all of them:
       * the depth charts (pipeline/roster.py): the daily game logs its starting lineups are read from
         are cut at that morning, games by position for the season in progress are scrambled (except a
         mover's row with the club he is leaving, which players.py reads), later seasons are deleted, and
         nobody has died after the date;
       * the minor-league records (pipeline/prospects.py): the time machine of tests/test_prospects.py
         (wrecked_tables) destroys every later season, every season total of the season in progress, every
         dated game on or after the day (and PLANTS games that never happened), later draft lists, later
         club lists, and the register's later facts;
       * the rating (pipeline/prospect_value.py) reads only those records and the fitted constants.
   The transaction file, season rows of minor leaguers and draft lists are history and stay as dated; the
   Identity of each minor leaguer is settled when the pool is built and handed in (it may use later
   seasons; nothing in a grade or card reads it but prospects.record()).
   A control proves the machine bites on the new layers: the same decisions regraded in a world wrecked
   thirty days BEFORE them must NOT come out identical, and the differences must reach the depth chart and
   the minor-league records.

   What is deliberately left intact, because it was public knowledge on the day (these
   are the documented exceptions, also listed in CLAUDE.md):
       * the season calendar and postseason format (schedule, number of playoff places);
       * the terms of the deal itself: who was traded; a free agent's contract length and
         dollars (rebuilt from his later salary lines); the date a veteran's contract ran out
         (his next grant of free agency in the record);
       * a not-yet-debuted player's position;
       * constants fitted on league-wide history (aging curve, price of a win, ...).

By default a sample of dates is tested (about a minute). Every decision day in the question pool
(1,076 of them, about 12 seconds each, so hours on one core) is run by research/no_leak_full.py, which
cuts the job into pieces that can run side by side and be picked up again. FLEECED_LEAK_FULL=1 makes
this file do the same in one go; it does not finish inside a two-hour limit.
"""
import ast
import json
import os
import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "pipeline"
FULL = os.environ.get("FLEECED_LEAK_FULL") == "1"

FUTURE_SIDE = {"outcomes", "realized", "reveal"}           # modules that are allowed to know what happened
DECISION_SIDE = ["grade", "cards", "context", "control", "projection", "players", "market", "service",
                 "standings", "seasons", "moves", "explain", "roster", "prospects", "prospect_value"]


# ------------------------------------------------------------------ 1. the wall
def _imports(module: str) -> set:
    """Names of pipeline modules imported anywhere in pipeline/<module>.py (top level or inside a function)."""
    tree = ast.parse((PIPE / f"{module}.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level >= 1 and node.module is None:          # from . import a, b
                found.update(a.name for a in node.names)
            elif node.level >= 1:                                  # from .a import x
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
    """module -> the chain of imports that reaches it, starting from `module`."""
    chains = {module: [module]}
    stack = [module]
    while stack:
        m = stack.pop()
        for dep in sorted(_imports(m)):
            if dep not in chains:
                chains[dep] = chains[m] + [dep]
                stack.append(dep)
    return chains


@pytest.mark.parametrize("module", DECISION_SIDE)
def test_decision_side_never_imports_the_future(module):
    chains = _reachable(module)
    leaks = {m: " -> ".join(chains[m]) for m in FUTURE_SIDE if m in chains}
    assert not leaks, f"pipeline/{module}.py can reach the outcome side: {leaks}"


def test_the_wall_check_itself_works():
    """The check must be able to see a leak: the reveal builder DOES import outcomes."""
    assert "outcomes" in _reachable("reveal")
    assert "realized" in _reachable("pool")


# ------------------------------------------------------------------ 2. the time machine
def _clear_caches():
    for name, mod in list(sys.modules.items()):
        if name.startswith("pipeline.") and mod is not None:
            for attr in list(vars(mod).values()):
                if isinstance(attr, types.ModuleType):
                    continue        # a module another imports (grade.roster): it is visited on its own
                clear = getattr(attr, "cache_clear", None)
                if callable(clear):
                    clear()


class World:
    """Swap the raw-data loaders for wrecked copies, and put everything back afterwards."""

    def __init__(self):
        import tempfile
        from pipeline import metric, prospects, roster, seasons, sources, standings
        self.sources, self.metric, self.seasons, self.standings = sources, metric, seasons, standings
        self.roster, self.prospects = roster, prospects
        _clear_caches()
        self.real = {
            "games": sources.games(), "teams": sources.teams(), "people": sources.people(),
            "awards": sources.awards(), "allstars": sources.allstars(), "salaries": sources.salaries(),
            "transactions": sources.transactions(), "stints": metric.player_stints(),
            "appearances": sources.appearances(),
        }
        self.deaths = dict(roster._deaths())
        self.gamelog = roster._gamelog_path
        self.links = prospects.draft_links()
        self.tmp = tempfile.TemporaryDirectory(prefix="fleeced_noleak_")
        # rules known before the season starts: the calendar and the postseason format
        self.rules = {"season_bounds": seasons.season_bounds()}
        for fn in ("formats", "schedule_lengths", "season_formats"):
            if hasattr(standings, fn):
                self.rules[fn] = getattr(standings, fn)()
        self.saved = {}

    def _patch(self, mod, name, value):
        if (mod, name) not in self.saved:
            self.saved[(mod, name)] = getattr(mod, name)
        setattr(mod, name, lambda value=value: value)

    def wreck(self, cutoff: pd.Timestamp, season: int, in_season: bool, keep_stints: set, movers_from: dict | None = None,
              contract_pids: set | None = None):
        """Destroy everything dated on or after `cutoff`. `season` is the season the decisions are
        about. `keep_stints` = {(pid, stint number)}: this-season stints a traded player finished
        BEFORE the move (with the club he is leaving, and any club before that). movers_from = {pid: the
        club he is leaving} for the big leaguers in the moves (their row of games by position with that club
        is what players.py reads; every other row of the season in progress is scrambled). contract_pids: the
        men in the moves; when given, a later grant of free agency or release is kept for them only (it is how
        the end of a contract already signed on the day is read) and every other later transaction is gone."""
        import sys as _sys
        from pathlib import Path as _Path
        _sys.path.insert(0, str(ROOT / "tests"))
        from test_prospects import wrecked_tables          # the prospect layer's own time machine
        rng = np.random.default_rng(int(cutoff.strftime("%Y%m%d")))
        r = self.real
        movers_from = movers_from or {}
        # the minor-league tables: built from the REAL tables before anything is patched
        p_tables = wrecked_tables(cutoff, {}, self.links)

        st = r["stints"]
        st = st[st.year <= season].copy()                        # later seasons: gone
        this = st.year == season
        if in_season:
            keep = pd.Series([(p, int(n)) in keep_stints for p, n in zip(st.pid, st.stint)], index=st.index)
            junk = this & ~keep
        else:
            junk = this                                          # the season has not started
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
        self._patch(self.metric, "player_stints", st)

        g = r["games"].copy()
        later = g.date >= cutoff
        if "known" in g.columns:
            # a suspended game is filed under the day it began; its result was not known until it
            # was finished, so a game finished on or after the cutoff is the future too
            later = later | (g.known >= cutoff)
        m = int(later.sum())
        vis = rng.integers(0, 12, m)
        g.loc[later, "vis_r"] = vis
        g.loc[later, "home_r"] = (vis + rng.integers(1, 9, m)) % 13     # never a tie, winner is random
        if "forfeit" in g.columns:
            g.loc[later, "forfeit"] = rng.choice(["", "V", "H"], m)     # later forfeits are nonsense too
        self._patch(self.sources, "games", g)

        t = r["teams"].copy()
        fut = t.year >= season
        k = int(fut.sum())
        t.loc[fut, "w"] = rng.integers(40, 120, k)
        t.loc[fut, "l"] = rng.integers(40, 120, k)
        t.loc[fut, "rank"] = rng.integers(1, 7, k)
        t.loc[fut, "r"] = rng.integers(400, 1000, k)
        t.loc[fut, "ra"] = rng.integers(400, 1000, k)
        self._patch(self.sources, "teams", t)

        p = r["people"].copy()
        p.loc[p.debut >= cutoff, "debut"] = pd.NaT               # nobody has debuted in the future
        p["final_game"] = pd.NaT
        self._patch(self.sources, "people", p)

        aw = r["awards"]
        self._patch(self.sources, "awards", aw[aw.year < season].copy())
        asg = r["allstars"]
        gid = asg.gameID.astype(str)
        asg_date = pd.to_datetime(gid.str[3:11], format="%Y%m%d", errors="coerce")
        known = (asg_date < cutoff) | (asg_date.isna() & (asg.year < season))
        self._patch(self.sources, "allstars", asg[known].copy())

        s = r["salaries"].copy()
        s.loc[s.year > season, "salary"] = s.loc[s.year > season, "salary"] * 37.0 + 1.0
        self._patch(self.sources, "salaries", s)

        tr = r["transactions"]
        cut = cutoff.strftime("%Y%m%d")
        # kept on purpose: a later grant of free agency or release is how the END of a contract that was
        # already signed on the day is read (documented exception)
        ends = tr.type.isin(["Fg", "R"])
        if contract_pids is not None:
            ends = ends & tr.pid.isin(list(contract_pids))
        self._patch(self.sources, "transactions", tr[(tr.date <= cut) | ends].copy())

        # games by position: later seasons gone, the season in progress scrambled for everybody but a mover's
        # row with the club he is leaving (what players.py reads for him in season)
        # Documented exception (players._career_role, and prospects' "primary position"): whether a man who has
        # not yet debuted is a pitcher or a hitter is a fixed trait a scout knew on the day, read from his whole
        # career. His rows are left alone; nobody who has not debuted can stand on a depth chart.
        ap = r["appearances"]
        deb = r["people"].set_index("pid").debut
        unborn = set(deb[deb.isna() | (deb >= cutoff)].index)
        not_yet = ap.pid.isin(unborn).values
        ap = ap[(ap.year <= season).values | not_yet].copy()
        not_yet = ap.pid.isin(unborn).values
        this = (ap.year == season).values & ~not_yet
        keep = np.array([in_season and movers_from.get(a) == t for a, t in zip(ap.pid, ap.team)])
        scr = this & ~keep
        m2 = int(scr.sum())
        for col in ["G_c", "G_1b", "G_2b", "G_3b", "G_ss", "G_lf", "G_cf", "G_rf", "G_dh"]:
            ap.loc[scr, col] = rng.integers(0, 160, m2)
        ap.loc[scr, "G_p"] = rng.choice([0, 70], m2)
        ap.loc[scr, "G_all"] = 161
        ap.loc[scr, "GS"] = rng.choice([0, 35], m2)
        self._patch(self.sources, "appearances", ap)

        # the daily game logs the depth charts read starting lineups from: cut at the cutoff; later years: none
        y = cutoff.year
        cut_s = cutoff.strftime("%Y%m%d")
        real_path = self.gamelog
        cut_file = _Path(self.tmp.name) / f"gl{y}_{cut_s}.txt"
        src = real_path(y)
        if src.exists() and not cut_file.exists():
            with open(src, encoding="latin-1") as fh, open(cut_file, "w", encoding="latin-1") as out:
                for line in fh:
                    if line[:10].strip('",') < cut_s:
                        out.write(line)
        missing = _Path(self.tmp.name) / "no_such_file.txt"

        def path(year, y=y, cut_file=cut_file):
            return real_path(year) if year < y else (cut_file if year == y else missing)
        if (self.roster, "_gamelog_path") not in self.saved:
            self.saved[(self.roster, "_gamelog_path")] = self.roster._gamelog_path
        self.roster._gamelog_path = path

        # the minor-league tables
        for name, value in p_tables.items():
            self._patch(self.prospects, name, value)

        _clear_caches()
        self._patch(self.roster, "_deaths", {k: v for k, v in self.deaths.items() if v < int(cut_s)})
        # rules known beforehand are restored AFTER the caches are cleared
        self._patch(self.seasons, "season_bounds", self.rules["season_bounds"])
        for fn, value in self.rules.items():
            if fn != "season_bounds":
                self._patch(self.standings, fn, value)

    def restore(self):
        for (mod, name), fn in self.saved.items():
            setattr(mod, name, fn)
        self.saved = {}
        _clear_caches()


def _snapshot(g) -> dict:
    need = g.need or {}
    prospects_ = []
    for v in g.gets + g.gives:
        if getattr(v, "rating", None) is not None:
            prospects_.append([float(v.rating.war6), float(v.rating.p_reach)] + [float(x) for x in v.rating.by_year])
    return {"verdict": int(g.verdict), "key": list(g.key), "chips": list(g.chips), "net": float(g.net),
            "scale": float(g.scale), "deltas": {k: float(v) for k, v in g.deltas.items()},
            "odds": float(g.club.odds_now), "mult": [float(x) for x in g.club.mult],
            "what_if": dict(getattr(g, "what_if", {}) or {}), "fit": float(getattr(g, "fit", 0.0)),
            "hinges": list(getattr(g, "hinges", []) or []),
            "typical": float(getattr(g, "fit_typical", 0.0)),
            "chart": json.dumps({k: need.get(k) for k in ("fit", "typical", "added", "removed", "before", "after",
                                                          "withheld", "fit_chart", "same_day_hitters")},
                                sort_keys=True, default=str),
            "prospects": prospects_}


def _same(a: dict, b: dict) -> str | None:
    if (a["verdict"], a["key"], a["chips"]) != (b["verdict"], b["key"], b["chips"]):
        return f"verdict/key/chips {a['verdict']} {a['key']} {a['chips']} became {b['verdict']} {b['key']} {b['chips']}"
    for k in ("net", "scale", "odds"):
        if abs(a[k] - b[k]) > 1e-9:
            return f"{k} {a[k]!r} became {b[k]!r}"
    for k in a["deltas"]:
        if abs(a["deltas"][k] - b["deltas"][k]) > 1e-9:
            return f"factor {k}: {a['deltas'][k]!r} became {b['deltas'][k]!r}"
    if not np.allclose(a["mult"], b["mult"], atol=1e-9):
        return "win multipliers changed"
    if a.get("hinges") != b.get("hinges"):
        return f"hinges {a.get('hinges')} became {b.get('hinges')}"
    if a["what_if"] != b["what_if"]:
        return f"what-if verdicts {a['what_if']} became {b['what_if']}"
    for k in ("fit", "typical"):
        if abs(a[k] - b[k]) > 1e-9:
            return f"{k} {a[k]!r} became {b[k]!r}"
    if a["chart"] != b["chart"]:
        return "the depth-chart story changed"
    if len(a["prospects"]) != len(b["prospects"]) or not all(
            np.allclose(x, y, atol=1e-12) for x, y in zip(a["prospects"], b["prospects"])):
        return "a minor leaguer's rating changed"
    return None


def _regrade(d, consts, wrecked: bool = False):
    from pipeline import grade
    if d.kind == "trade":
        return grade.grade_trade(d.source, d.team, consts)
    if d.kind == "fa":
        return grade.grade_fa(d.source, consts)
    pick = dict(d.source)
    if wrecked:
        pick["returned"] = not pick.get("returned")    # whether he was offered back is an outcome: flip it
        pick["returned_on"] = None
    return grade.grade_rule5(pick, consts)


@pytest.fixture(scope="module")
def pool_by_group():
    from pipeline import pool, seasons
    if not pool.OUT.exists():
        pytest.skip("the question pool has not been built (python -m pipeline.pool)")
    off, ins = {}, {}
    for d in pool.load():
        if not d.ok:
            continue
        sp = seasons.locate(d.date)
        if d.grade.club.in_season:
            ins.setdefault(d.date, []).append(d)
        else:
            off.setdefault(sp.season, []).append(d)
    return off, ins


def _pick(groups: dict, n: int) -> list:
    """All groups in full mode; otherwise the n biggest spread across the years."""
    keys = sorted(groups)
    if FULL or len(keys) <= n:
        return keys
    idx = np.linspace(0, len(keys) - 1, n * 3).round().astype(int)
    cand = sorted({keys[i] for i in idx}, key=lambda k: -len(groups[k]))[:n]
    return sorted(cand)


def _as_question(d, g, consts) -> str:
    from pipeline import cards
    return json.dumps(cards.question(type(d)(d.id, d.kind, d.date, d.team, g, None, True, [], d.source), consts),
                      sort_keys=True)


def _move_pids(decisions) -> set:
    out = set()
    for d in decisions:
        if d.kind == "trade":
            out.update(a.pid for a in d.source.assets if a.pid)
        elif d.source is not None and d.source.get("pid"):
            out.add(d.source["pid"])
    return out


def _run_group(world, decisions, cutoff, season, in_season, consts, contract_pids=None):
    """Grade each decision with today's code in the real data, then again in the wrecked copy."""
    before = []
    for d in decisions:
        g = _regrade(d, consts)
        before.append((_snapshot(g), _as_question(d, g, consts)))
    keep, movers = set(), {}
    if in_season:
        from pipeline import players
        book = players.book()
        for d in decisions:
            for a in d.source.assets:
                if a.pid and a.kind == "mlb":
                    done, _clean = book.split_at_move(a.pid, d.date, a.from_team, a.to_team)
                    keep.update((a.pid, int(s.stint)) for s in done)
                    movers[a.pid] = a.from_team
    world.wreck(cutoff, season, in_season, keep, movers, contract_pids)
    failures = []
    try:
        for d, (snap, card) in zip(decisions, before):
            g2 = _regrade(d, consts, wrecked=True)
            why = _same(snap, _snapshot(g2))
            if why:
                failures.append(f"{d.id} ({d.date.date()}): {why}")
            elif _as_question(d, g2, consts) != card:
                failures.append(f"{d.id} ({d.date.date()}): the card shown before the answer changed")
    finally:
        world.restore()
    return failures


OFF_DATES = 2        # decision days per sampled winter (the busiest); FLEECED_LEAK_FULL=1 takes every day


def test_offseason_grades_survive_a_wrecked_future(pool_by_group):
    """Signings, Rule 5 picks and winter trades: wreck everything from the DECISION DAY on (review of grade
    v2: cutting at Opening Day left the winter's later transactions real), and keep a later grant of free agency
    or release only for the men in the moves of that day."""
    from pipeline import fit
    off, _ = pool_by_group
    consts = fit.load()
    world = World()
    tested, failures, days = 0, [], 0
    for season in _pick(off, 4):
        by_day = {}
        for d in off[season]:
            by_day.setdefault(d.date, []).append(d)
        chosen = sorted(by_day) if FULL else sorted(sorted(by_day, key=lambda k: (-len(by_day[k]), k))[:OFF_DATES])
        for day in chosen:
            decisions = by_day[day]
            failures += _run_group(world, decisions, day, season, False, consts, _move_pids(decisions))
            tested += len(decisions)
            days += 1
    assert days >= 4 * min(OFF_DATES, 2) and tested >= 25
    assert not failures, f"{len(failures)} of {tested} grades changed when the future was destroyed: {failures[:10]}"
    print(f"\n  offseason: {tested} decisions regraded in a wrecked future, all identical")


def test_in_season_grades_survive_a_wrecked_future(pool_by_group):
    """In-season trades: wreck every game from that morning on and every stat line after the trade."""
    from pipeline import fit
    _, ins = pool_by_group
    consts = fit.load()
    world = World()
    tested, failures = 0, []
    for day in _pick(ins, 5):
        decisions = ins[day]
        failures += _run_group(world, decisions, day, day.year, True, consts)
        tested += len(decisions)
    assert tested >= 10          # five deadline-sized days (FLEECED_LEAK_FULL=1 runs every day)
    assert not failures, f"{len(failures)} of {tested} grades changed when the future was destroyed: {failures[:10]}"
    print(f"\n  in season: {tested} trades regraded in a wrecked future, all identical")


def test_the_time_machine_can_see_a_leak(pool_by_group):
    """The proof is only worth something if a real leak would trip it. Here the grader is handed a
    projection that peeks at next season's WAR; the check must notice."""
    from pipeline import fit, players, projection
    off, _ = pool_by_group
    consts = fit.load()
    season = _pick(off, 4)[2]
    decisions = [d for d in off[season] if d.kind == "fa"][:25]
    assert decisions
    real_project = projection.project

    def peeking(st, n, consts_, **kw):
        out = real_project(st, n, consts_, **kw)
        future = players.book().season_line(st.pid, st.season)          # the season that has not happened yet
        out[0] = out[0] + 0.5 * future.war
        return out

    world = World()
    projection.project = peeking
    try:
        from pipeline import seasons
        opening = seasons.season_bounds()[season][0]
        failures = _run_group(world, decisions, opening, season, False, consts)
    finally:
        projection.project = real_project
        world.restore()
    assert len(failures) >= len(decisions) * 0.8, "a planted leak went unnoticed: the time machine is not working"


def test_the_time_machine_bites_on_the_new_layers(pool_by_group):
    """The control. The same in-season decisions, regraded in a world wrecked THIRTY DAYS BEFORE them (so data
    they really used is destroyed), must not come out identical, and the differences must reach the two new
    layers: the club's depth chart (its lineups come from the cut game logs) and the minor leaguers' records
    (their games to date come from the wrecked minor-league tables). If this passed vacuously, the two tests
    above would prove nothing about those layers."""
    from pipeline import fit
    _, ins = pool_by_group
    consts = fit.load()
    days = [d for d in sorted(ins) if d.year >= 2005 and any(
        any(v.kind == "minor" and v.basis == "rating" for v in x.grade.gets + x.grade.gives) for x in ins[d])]
    days = days[:: max(1, len(days) // 2)][:2]
    assert days
    world = World()
    decisions = [x for d in days for x in ins[d]]
    changed, chart_changed, rating_changed, rated = 0, 0, 0, 0
    for day in days:
        group = ins[day]
        before = [_snapshot(_regrade(d, consts)) for d in group]
        keep, movers = set(), {}
        from pipeline import players
        book = players.book()
        for d in group:
            for a in d.source.assets:
                if a.pid and a.kind == "mlb":
                    done, _clean = book.split_at_move(a.pid, d.date, a.from_team, a.to_team)
                    keep.update((a.pid, int(s.stint)) for s in done)
                    movers[a.pid] = a.from_team
        world.wreck(day - pd.Timedelta(days=30), day.year, True, keep, movers)
        try:
            for d, a in zip(group, before):
                try:
                    b = _snapshot(_regrade(d, consts))
                except ValueError:
                    # data the grade really used is gone (a man who debuted in the last 30 days now has no
                    # big-league record): the wreck bit as hard as it can
                    changed += 1
                    chart_changed += 1
                    continue
                changed += _same(a, b) is not None
                chart_changed += a["chart"] != b["chart"]
                if a["prospects"]:
                    rated += 1
                    rating_changed += not (len(a["prospects"]) == len(b["prospects"]) and all(
                        np.allclose(x, y, atol=1e-12) for x, y in zip(a["prospects"], b["prospects"])))
        finally:
            world.restore()
    print(f"\n  control: {changed} of {len(decisions)} grades changed; depth chart changed in {chart_changed}; "
          f"a minor leaguer's rating changed in {rating_changed} of {rated}")
    assert changed >= 0.8 * len(decisions)
    assert chart_changed >= 0.5 * len(decisions)
    assert rated and rating_changed >= 1
