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

   What is deliberately left intact, because it was public knowledge on the day (these
   are the documented exceptions, also listed in CLAUDE.md):
       * the season calendar and postseason format (schedule, number of playoff places);
       * the terms of the deal itself: who was traded; a free agent's contract length and
         dollars (rebuilt from his later salary lines); the date a veteran's contract ran out
         (his next grant of free agency in the record);
       * a not-yet-debuted player's position;
       * constants fitted on league-wide history (aging curve, price of a win, ...).

By default a sample of dates is tested (about a minute). Set FLEECED_LEAK_FULL=1 to run
every season and every in-season trading day in the question pool (about half an hour).
"""
import ast
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "pipeline"
FULL = os.environ.get("FLEECED_LEAK_FULL") == "1"

FUTURE_SIDE = {"outcomes", "realized", "reveal"}           # modules that are allowed to know what happened
DECISION_SIDE = ["grade", "cards", "context", "control", "projection", "players", "market", "service",
                 "standings", "seasons", "moves", "explain"]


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
            for attr in vars(mod).values():
                clear = getattr(attr, "cache_clear", None)
                if callable(clear):
                    clear()


class World:
    """Swap the raw-data loaders for wrecked copies, and put everything back afterwards."""

    def __init__(self):
        from pipeline import metric, seasons, sources, standings
        self.sources, self.metric, self.seasons, self.standings = sources, metric, seasons, standings
        _clear_caches()
        self.real = {
            "games": sources.games(), "teams": sources.teams(), "people": sources.people(),
            "awards": sources.awards(), "allstars": sources.allstars(), "salaries": sources.salaries(),
            "transactions": sources.transactions(), "stints": metric.player_stints(),
        }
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

    def wreck(self, cutoff: pd.Timestamp, season: int, in_season: bool, keep_stints: set):
        """Destroy everything dated on or after `cutoff`. `season` is the season the decisions are
        about. `keep_stints` = {(pid, stint number)}: this-season stints a traded player finished
        BEFORE the move (with the club he is leaving, and any club before that)."""
        rng = np.random.default_rng(int(cutoff.strftime("%Y%m%d")))
        r = self.real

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
        self._patch(self.sources, "transactions", tr[(tr.date <= cut) | tr.type.isin(["Fg", "R"])].copy())

        _clear_caches()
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
    return {"verdict": int(g.verdict), "key": list(g.key), "chips": list(g.chips), "net": float(g.net),
            "scale": float(g.scale), "deltas": {k: float(v) for k, v in g.deltas.items()},
            "odds": float(g.club.odds_now), "mult": [float(x) for x in g.club.mult]}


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


def _run_group(world, decisions, cutoff, season, in_season, consts):
    """Grade each decision with today's code in the real data, then again in the wrecked copy."""
    before = []
    for d in decisions:
        g = _regrade(d, consts)
        before.append((_snapshot(g), _as_question(d, g, consts)))
    keep = set()
    if in_season:
        from pipeline import players
        book = players.book()
        for d in decisions:
            for a in d.source.assets:
                if a.pid:
                    done, _clean = book.split_at_move(a.pid, d.date, a.from_team, a.to_team)
                    keep.update((a.pid, int(s.stint)) for s in done)
    world.wreck(cutoff, season, in_season, keep)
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


def test_offseason_grades_survive_a_wrecked_future(pool_by_group):
    """Signings, Rule 5 picks and winter trades: wreck everything from Opening Day on."""
    from pipeline import fit, seasons
    off, _ = pool_by_group
    consts = fit.load()
    world = World()
    bounds = seasons.season_bounds()
    tested, failures = 0, []
    for season in _pick(off, 8):
        opening = bounds[season][0] if season in bounds else pd.Timestamp(year=season, month=4, day=1)
        decisions = off[season]
        failures += _run_group(world, decisions, opening, season, False, consts)
        tested += len(decisions)
    assert tested >= 100
    assert not failures, f"{len(failures)} of {tested} grades changed when the future was destroyed: {failures[:10]}"
    print(f"\n  offseason: {tested} decisions regraded in a wrecked future, all identical")


def test_in_season_grades_survive_a_wrecked_future(pool_by_group):
    """In-season trades: wreck every game from that morning on and every stat line after the trade."""
    from pipeline import fit
    _, ins = pool_by_group
    consts = fit.load()
    world = World()
    tested, failures = 0, []
    for day in _pick(ins, 12):
        decisions = ins[day]
        failures += _run_group(world, decisions, day, day.year, True, consts)
        tested += len(decisions)
    assert tested >= 12
    assert not failures, f"{len(failures)} of {tested} grades changed when the future was destroyed: {failures[:10]}"
    print(f"\n  in season: {tested} trades regraded in a wrecked future, all identical")


def test_the_time_machine_can_see_a_leak(pool_by_group):
    """The proof is only worth something if a real leak would trip it. Here the grader is handed a
    projection that peeks at next season's WAR; the check must notice."""
    from pipeline import fit, players, projection
    off, _ = pool_by_group
    consts = fit.load()
    season = _pick(off, 8)[4]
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
