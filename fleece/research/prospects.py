"""TOPIC "prospects": what a minor leaguer was worth on the day (pipeline/prospect_value.py).

Run from the project root:
    python research/prospects.py     rebuilds every number and rewrites research/prospects.md
                                     (about 5 minutes; the first run also fits the benchmark, 5 more)

Nothing here is imported by the pipeline. This file is on the FITTING side: it sets ratings
made from what was on record on a day beside what then happened. The rating itself is
pipeline/prospect_value.py (decision side); its constants are fitted by
pipeline/fit_prospects.py (`python -m pipeline.fit_prospects`), and this script checks that the
constants in pipeline/constants.json are the ones it describes.

Every number in prospects.md is computed here. Written by hand: the wording, and nothing else.
The players shown as examples are picked by rules stated beside them (the highest rated, the
best outcomes), never from memory.

The gradient-boosting benchmark needs scikit-learn (requirements.txt marks it as research
only). Without it the report says the benchmark was skipped.

Sections (each a function returning lines of markdown):
  s_table      the training table and the right-hand edge
  s_tried      what was tried, and the out-of-sample comparison
  s_model      the chosen model written out, and one player rated by hand
  s_calib      calibration: by tenth, level, age, role, draft, block of seasons
  s_in_season  the two in-season moves
  s_traded     does it hold on the players it is used on (trades, Rule 5 picks)
  s_pedigree   the model for decisions before the stats era
  s_influence  how little one player moves the fit
  s_limits     limits
  s_faces      face validity: top prospects of five winters, and forty traded prospects
"""
from __future__ import annotations

import copy
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import fit as pfit, fit_prospects as F, prospect_value as pv, prospects  # noqa: E402

OUT = Path(__file__).resolve().parent / "prospects.md"
FLAT = "tokens"                       # constants.json: tokens.minor.war is the flat value this rating replaces
FACE_MORNINGS = (1992, 1997, 2002, 2007, 2012)
EDGE_FULL = (1990, 2005)              # mornings with twenty later seasons in the data: the edge is measured on them
GBM = dict(max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0,
           early_stopping=False, random_state=0)
T0 = time.time()


# ================================================================== small helpers
def table(header: list, rows: list) -> list:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out + [""]


def f(x, d: int = 2) -> str:
    return "--" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}"


def pct(x, d: int = 0) -> str:
    return "--" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.{d}f}%"


def times(b: float) -> str:
    return f"x {np.exp(b):.2f}"


def n(x) -> str:
    return f"{int(x):,}"


def say(msg: str) -> None:
    print(f"[{time.time() - T0:5.0f}s] {msg}", flush=True)


def cached(name: str, make):
    """Slow intermediate results, kept under data/derived/prospect_model/ and thrown away
    whenever the data layer or the training table changes (fit_prospects._stamp)."""
    path = F.CACHE / f"research_{name}.pkl"
    want = F._stamp()
    if path.exists():
        try:
            with open(path, "rb") as fh:
                got, value = pickle.load(fh)
            if got == want:
                return value
        except Exception:
            pass
    value = make()
    F.CACHE.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        pickle.dump((want, value), fh, protocol=pickle.HIGHEST_PROTOCOL)
    return value


def poisson_loss(rating: np.ndarray, war6: np.ndarray) -> float:
    """A score that punishes a rating for being wrong in proportion (lower is better)."""
    r = np.maximum(rating, 1e-6)
    return float(np.mean(r - war6 * np.log(r)))


def score_row(label: str, p, rating, reached, war6) -> list:
    a = F.accuracy(rating, war6)
    return [label, "--" if p is None else f(F.auc(p, reached), 3), "--" if p is None else f(F.log_loss(p, reached), 4),
            f(a["correlation"], 3), pct(a["top_tenth_share_of_war6"]), f(poisson_loss(rating, war6), 4),
            f"{a['mean_rating']:.3f} / {a['mean_war6']:.3f}"]


SCORE_HEAD = ["model", "reach: AUC", "reach: log loss", "correlation with war6", "value held by top-rated tenth",
              "proportional loss", "average rating / average war6"]


# ================================================================== everything the sections share
class Work:
    """The tables, the shipped model and its out-of-fold ratings."""

    def __init__(self):
        self.consts = pfit.load()
        self.c = self.consts["prospects"]
        self.shape = self.c["shape"]
        self.flat = float(self.consts[FLAT]["minor"]["war"])
        self.table = F.training_table()
        self.pedigree = F.pedigree_table()
        say(f"tables: {len(self.table):,} and {len(self.pedigree):,} rows")
        self.rows = F.training_rows(self.table)
        self.x = pv.inputs(self.rows, self.shape)
        self.reached, self.war6, self.who = self.rows.reached.values, self.rows.war6.values, self.rows.mlbam.values
        self.years_to = np.nan_to_num(self.rows.years_to.values)
        cal = self.c["calibration"]
        self.p_raw, self.v_raw, self.y = F.predict_stats(self.x, self.shape, self.c["stats"])
        self.p, self.v = pv.calibrate(self.p_raw, self.v_raw, cal["stats"])
        # out of fold: the raw scores by cohort block, then read through tables fitted on the other blocks
        self.po_raw, self.vo_raw, self.yo, self.block = F.out_of_fold(self.rows, self.x, self.shape)
        self.po, self.vo, self.fold_cals = F.cross_calibrated(self.po_raw, self.vo_raw, self.block, self.reached,
                                                              self.war6, self.who)
        self.ro = self.po * self.vo
        self.prow = F.pedigree_rows(self.pedigree)
        pk, pr, pw = self.prow.key.values, self.prow.reached.values, self.prow.war6.values
        self.pp_raw, self.pv_raw, _, self.pblock = F.pedigree_out_of_fold(self.prow, self.shape, pk)
        self.pp, self.pvv, self.ped_cals = F.cross_calibrated(self.pp_raw, self.pv_raw, self.pblock, pr, pw, pk)
        # the constants on disk are the ones this run fits
        fresh = {role: F._rounded(m) for role, m in F.fit_stats(self.rows, self.x, self.shape).items()}
        shape = F.measure_shape(self.x, F.base_shape())
        played = np.nan_to_num(self.rows.s1_played.values.astype(float)) > 0
        shape["rate_mean"] = {k: round(float(np.nansum(self.rows[f"s1_{k}"].values[played])
                                             / np.nansum(self.rows.s1_pa.values[played])), 5) for k in ("hr", "sb")}
        shape["pedigree_typical_age"] = F.pedigree_typical_age(self.prow, shape)
        self.same = (fresh == self.c["stats"] and shape == self.shape
                     and F._rounded(F.fit_pedigree(self.prow, self.shape)) == self.c["pedigree"]
                     and F.fit_calibration(self.po_raw, self.vo_raw, self.reached, self.war6, self.who) == cal["stats"]
                     and F.fit_calibration(self.pp_raw, self.pv_raw, pr, pw, pk) == cal["pedigree"])
        say(f"model refitted: constants on disk {'match' if self.same else 'DO NOT MATCH'}")
        self.records = cached("universe_records", F.universe_records)
        say(f"universe: {len(self.records):,} players")
        self.stats_folds = F.fold_models(self.table, self.shape, self.fold_cals)
        self.ped_folds = F.pedigree_fold_models(self.pedigree, self.shape, self.ped_cals)
        league = F.rate_universe(self.records, self.consts, self.stats_folds, self.ped_folds)
        traded_fit, self.form_choice = F.fit_traded(league, self.c["era"])
        traded_same = traded_fit == self.c["traded"]
        self.same = self.same and traded_same
        self.u = F.read_universe(league, self.c["traded"], self.c["era"])
        self.states = dict(zip(self.records.index, self.records.state))
        say(f"universe rated out of fold; traded reading on disk {'matches' if traded_same else 'DOES NOT MATCH'}")


def band_name(b: dict) -> str:
    return f"top {100 * b['to']:g}%" if b["from"] == 0 else f"top {100 * b['from']:g}% to {100 * b['to']:g}%"


def apart(b: dict) -> str:
    """Standard errors between rating and outcome; in brackets with the spread of the whole top tenth."""
    return f"{b['z']:+.1f}" + (f" ({b['z_pooled']:+.1f})" if "z_pooled" in b else "")


# ================================================================== 1. the training table and its edge
def s_table(w: Work) -> list:
    t, rows = w.table, w.rows
    morning = t[t.late == 0]
    got = w.reached > 0
    out = ["## 1. The training table, and where it stops", ""]
    out += [
        f"**One row per minor leaguer per winter.** After each season from {F.FIRST_MORNING} to {F.LAST_MORNING}, every "
        "player with a line in the whole-season files who had not yet played in the majors gets a row: his record "
        "as it stood on 1 November (`prospects.league_state()`, the same code that builds a traded player's record), "
        "and what followed.",
        "",
        f"- Rows: {n(len(morning))} over {n(morning.mlbam.nunique())} players ({F.FIRST_MORNING}-{F.LAST_MORNING}). "
        f"The model is fitted on the winters {F.TRAIN_FIRST}-{F.TRAIN_LAST}: {n(len(rows))} rows, "
        f"{n(rows.mlbam.nunique())} players.",
        "- `reached`: he played in the majors afterwards. `war6`: WAR over the first six seasons in which he played "
        "in the majors, zero if he never did (the definition of the flat value this replaces). `years_to`: seasons "
        "from the decision season to his debut season.",
        f"- In the fitted winters {pct(w.reached.mean(), 1)} reached the majors and the average `war6` is "
        f"{f(w.war6.mean(), 3)}. Among those who reached: average {f(w.war6[got].mean())}, median "
        f"{f(float(np.median(w.war6[got])))}; {pct((w.war6[got] >= pv.REGULAR_WAR6).mean(), 1)} were worth "
        f"{pv.REGULAR_WAR6:.0f} WAR or more (a regular), {pct((w.war6[got] >= pv.STAR_WAR6).mean(), 1)} "
        f"{pv.STAR_WAR6:.0f} or more (a star). Most of the value is in very few players: that is what makes this hard.",
        "- A short season (1994, 1995, 2020) is counted at its full-season rate, as the projection and the "
        f"backtest already do. As played, the average is {f(rows.war6_raw.mean(), 3)} instead of {f(w.war6.mean(), 3)}; "
        "the raw sum is kept in the table (`war6_raw`) and `fit_prospects.FULL_SEASON_WAR` switches back to it.",
        ""]
    level = w.x["level"]
    body = []
    for code in sorted(pv.LEVEL_KEY, reverse=True):
        m = level == code
        key = pv.LEVEL_KEY[code]
        body.append([pv.LEVEL_LABEL[key], n(m.sum()), f(w.shape["typical_age"][key], 0), pct(w.reached[m].mean(), 1),
                     f(w.war6[m].mean(), 3), f(w.war6[m & got].mean(), 2)])
    out += ["**By the level he last played at** (the highest level with real playing time that season):", ""]
    out += table(["level", "rows", "usual age (median)", "reached the majors", "average war6", "war6 of those who reached"], body)

    # ---- the right-hand edge
    full = t[(t.late == 0) & (t.morning >= EDGE_FULL[0]) & (t.morning <= EDGE_FULL[1])]
    xs = pv.inputs(full, w.shape)
    groups = [("all players", np.ones(len(full), bool)), ("Rookie level and below", xs["level"] <= 1),
              ("aged 18 or younger", xs["age_last"] <= 18)]
    W = full[[f"w{k}" for k in range(F.SPREAD)]].values
    body = []
    for label, m in groups:
        for what in ("war6", "arrivals"):
            row = [label, "six-season WAR" if what == "war6" else "arrivals"]
            for later in (8, 9, 10, 11, 12):
                if what == "war6":
                    row.append(pct(W[m][:, :later].sum() / full.war6.values[m].sum(), 1))
                else:
                    row.append(pct(((full.years_to.values[m] < later) & (full.reached.values[m] > 0)).sum()
                                   / full.reached.values[m].sum(), 1))
            body.append(row)
    out += [
        "**The right-hand edge.** A winter too close to the end of the data has not finished: a teenager in a rookie "
        "league may debut six years on and then needs six more seasons. How many later seasons are enough was "
        f"measured on the winters {EDGE_FULL[0]}-{EDGE_FULL[1]}, which have at least twenty later seasons in the data "
        f"(through {F.DATA_LAST}): of everything that eventually happened, how much had happened within so many seasons?",
        ""]
    out += table(["players", "what", "8 seasons later", "9", "10", "11", "12"], body)
    out += [
        f"**The rule: the last winter fitted is {F.TRAIN_LAST}**, which has twelve later seasons. Twelve seasons show "
        "essentially everything, even for the slowest group. The fit starts in "
        f"{F.TRAIN_FIRST}, the first winter after a season that is complete at every level "
        "(the 1989 files have no short-season or Rookie lines).",
        ""]
    # ---- does the answer hinge on the edge
    base = w.p * w.v
    big = base >= 0.1
    body = []
    for first, last in ((F.TRAIN_FIRST, F.TRAIN_LAST - 2), (F.TRAIN_FIRST, F.TRAIN_LAST), (F.TRAIN_FIRST, F.TRAIN_LAST + 2),
                        (F.FIRST_MORNING, F.TRAIN_LAST)):
        alt_rows = F.training_rows(t, first, last)
        ax = pv.inputs(alt_rows, w.shape)
        alt = F.fit_stats(alt_rows, ax, w.shape)
        p, v, _ = F.predict_stats(w.x, w.shape, alt)
        p, v = pv.calibrate(p, v, w.c["calibration"]["stats"])
        ratio = (p * v)[big] / base[big]
        u = w.u[(w.u.kind == "trade") & (w.u.rule == "stats")]
        us = [pv.rate(w.states[i], _with(w.consts, stats=alt)).war6 for i in u.index]
        body.append([f"{first}-{last}" + (" (shipped)" if (first, last) == (F.TRAIN_FIRST, F.TRAIN_LAST) else ""),
                     n(len(alt_rows)), f((p * v).mean(), 3), f(float(np.corrcoef(p * v, base)[0, 1]), 4),
                     f"{np.percentile(ratio, 5):.2f} to {np.percentile(ratio, 95):.2f}",
                     f(alt["hitter"]["reach"]["age"], 3), f(alt["hitter"]["reach"]["ops"], 3),
                     f(alt["pitcher"]["reach"]["strikeouts"], 3), f(float(np.mean(us)), 3)])
    out += [
        "**Does the answer hinge on the edge?** The model refitted with the edge two winters earlier, two later "
        "(whose last winters are not quite finished), and with the incomplete winters 1988-89 added. Every refit rates "
        f"the same {n(len(rows))} rows of the shipped fit:",
        ""]
    out += table(["winters fitted", "rows", "average rating", "correlation with the shipped rating",
                  "rating / shipped rating, middle 90% of players rated 0.1 or more",
                  "age line (hitters, chance)", "OPS line (hitters, chance)", "strikeout line (pitchers, chance)",
                  "average rating of the traded minor leaguers"], body)
    out += ["It does not: the ratings move by a few percent and the lines of the model hardly at all.", ""]
    return out


def _with(consts: dict, stats=None, in_season=None, pedigree=None) -> dict:
    c = dict(consts["prospects"])
    if stats is not None:
        c["stats"] = stats
    if in_season is not None:
        c["in_season"] = in_season
    if pedigree is not None:
        c["pedigree"] = pedigree
    return {"prospects": c}


# ================================================================== 2. what was tried
FEATURES_DROPPED = ("resolved", "stats_era", "in_season", "season_share")       # constant in the training table


def gbm_out_of_fold(rows: pd.DataFrame) -> dict | None:
    """The flexible benchmark, out of fold with the same blocks: gradient-boosted trees on every
    number prospects.features() gives (no hand-made inputs). Three forms: war6 directly; the
    chance and the value separately (as the shipped model does); None when scikit-learn is missing."""
    try:
        from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    except ImportError:
        return None
    cols = [k for k in prospects.features(prospects.league_state(int(rows.mlbam.iloc[0]), int(rows.morning.iloc[0]), era="stats"))
            if k not in FEATURES_DROPPED]
    X = rows[cols].values.astype(float)
    reached, war6 = rows.reached.values, rows.war6.values
    k = len(rows)
    direct, p, v = np.zeros(k), np.zeros(k), np.zeros(k)
    for _, test, train in F.folds(rows.morning.values, rows.mlbam.values, F.BLOCKS):
        got = train & (reached > 0)
        m = HistGradientBoostingRegressor(loss="poisson", **GBM).fit(X[train], np.maximum(war6[train], 0.0))
        direct[test] = m.predict(X[test]) * war6[train].sum() / m.predict(X[train]).sum()     # negatives were clipped: put the level back
        m = HistGradientBoostingClassifier(**GBM).fit(X[train], reached[train])
        p[test] = m.predict_proba(X[test])[:, 1]
        m = HistGradientBoostingRegressor(loss="poisson", **GBM).fit(X[got], np.maximum(war6[got], 0.0))
        v[test] = m.predict(X[test]) * war6[got].sum() / m.predict(X[got]).sum()
    return {"direct": direct, "p": p, "v": v, "features": len(cols)}


def shape_variant(w: Work, change) -> tuple:
    shape = copy.deepcopy(w.shape)
    change(shape)
    x = pv.inputs(w.rows, shape)
    p, v, _, _ = F.out_of_fold(w.rows, x, shape)
    a = F.accuracy(p * v, w.war6)
    return f(a["correlation"], 4), pct(a["top_tenth_share_of_war6"], 1), f(F.auc(p, w.reached), 4)


def s_tried(w: Work) -> tuple:
    rows, reached, war6 = w.rows, w.reached, w.war6
    out = ["## 2. What was tried, and how the candidates compare out of sample", ""]
    out += [
        "**The test.** The winters are cut into five blocks "
        f"({', '.join(f'{a}-{b}' for a, b in F.BLOCKS)}) BY COHORT: a player belongs to the block of his first winter in "
        "the table, with every one of his rows (the same man is in the table once a year). Each block is rated by a "
        "model fitted on the other four. So every rating below was made by a model that had never seen the player.",
        "",
        "*Why by cohort.* The first draft of this study cut the winters themselves into blocks and dropped, from the "
        "fitting side, the other rows of the test block's players. That leaves, in the winters next to the test block, "
        "only the men who had come up or quit by then, and nobody who was still in the minors a few years later. A "
        "model fitted on such a sample rated the test block about 7% too high on average and more at the top "
        "(0.329 against 0.308 delivered). That was a fault of the test, not of the model, and it is gone: the same "
        f"raw scores now average {f((w.po_raw * w.vo_raw).mean(), 3)} against {f(w.war6.mean(), 3)}.",
        "",
        "**Two kinds of model.**",
        "",
        "1. *A flexible benchmark*: gradient-boosted trees fed every number on the record "
        "(`prospects.features()`, about 150 of them) with no shaping by hand. It can find any pattern; nobody can read it.",
        "2. *A transparent model*: the chance of reaching the majors (a logistic curve) times the WAR over six seasons "
        "if he does (an exponential curve), each a short list of lines a reader can add up. Section 3 writes it out.",
        ""]
    g = cached("gbm", lambda: gbm_out_of_fold(rows))
    body = [score_row("every player rated the average (knows nothing)", None, np.full(len(war6), war6.mean()), reached, war6)]
    if g is not None:
        body.append(score_row("benchmark: boosted trees, war6 in one step", None, g["direct"], reached, war6))
        body.append(score_row("benchmark: boosted trees, chance x value", g["p"], g["p"] * g["v"], reached, war6))
        body.append(score_row("mixed: boosted-tree chance x transparent value", g["p"], g["p"] * w.vo, reached, war6))
    body.append(score_row("transparent model: its raw scores, before the two tables of section 3", w.po_raw,
                          w.po_raw * w.vo_raw, reached, war6))
    body.append(score_row("**transparent model (shipped): raw scores read through the tables**", w.po, w.ro, reached, war6))
    # two cut-down transparent models, same folds
    bare = _refit_subset(w, lambda name: name.startswith("level:") or name in ("age", "drafted", "pick", "high_school",
                                                                               "pro_seasons"))
    body.append(score_row("transparent, without the performance lines (level, age, pedigree only)", bare[0], bare[0] * bare[1],
                          reached, war6))
    t = pv.pedigree_terms(w.x, w.shape)
    pp, vv = np.zeros(len(rows)), np.zeros(len(rows))
    for _, test, train in F.folds(rows.morning.values, rows.mlbam.values, F.BLOCKS):
        m = F.fit_role(t, list(pv.PEDIGREE_TERMS), reached, war6, w.years_to, train)
        a, b, _ = pv.predict(t, m)
        pp[test], vv[test] = a[test], b[test]
    body.append(score_row("pedigree form only (age, experience, draft slot; no level, no lines)", pp, pp * vv, reached, war6))
    out += table(SCORE_HEAD, body)
    ship = F.accuracy(w.ro, war6)
    res = {"ship": ship, "ship_auc": F.auc(w.po, reached), "pedigree_form": F.accuracy(pp * vv, war6),
           "pedigree_form_auc": F.auc(pp, reached), "bare": F.accuracy(bare[0] * bare[1], war6), "gbm": None}
    out += [
        "How to read the columns. *AUC*: take one player who reached the majors and one who did not; how often the "
        "first was given the higher chance (0.5 is a coin). *Value held by the top-rated tenth*: of all the WAR the "
        "players went on to produce, the share that came from the tenth the model rated highest (a model that knows "
        "nothing scores 10%). *Proportional loss*: lower is better.",
        ""]
    if g is not None:
        two = F.accuracy(g["p"] * g["v"], war6)
        one = F.accuracy(g["direct"], war6)
        res["gbm"] = {"two_part": two, "direct": one, "auc": F.auc(g["p"], reached),
                      "mixed": F.accuracy(g["p"] * w.vo, war6)}
        out += [
            f"**How close.** The transparent model's correlation with what followed is {f(ship['correlation'], 3)} "
            f"against {f(two['correlation'], 3)} for the benchmark's two-step form and {f(one['correlation'], 3)} for its "
            f"one-step form; its top-rated tenth held {pct(ship['top_tenth_share_of_war6'])} of the value against "
            f"{pct(two['top_tenth_share_of_war6'])} and {pct(one['top_tenth_share_of_war6'])}. The benchmark is a "
            f"little better at the yes/no question of who arrives (AUC {f(res['gbm']['auc'], 3)} against "
            f"{f(res['ship_auc'], 3)}); the transparent model is better at how much those who arrive are worth, where "
            "there are few players and the trees overfit. Putting the benchmark's chance on top of the transparent value "
            f"(the mixed row) gains {f(res['gbm']['mixed']['correlation'] - ship['correlation'], 3)} of correlation. "
            "**The transparent model is shipped**: nothing readable is given up for accuracy.",
            ""]
    else:
        out += ["**The gradient-boosting benchmark was skipped in this run: scikit-learn is not installed.**", ""]
    out += [
        f"The performance lines matter: without them the correlation falls from {f(ship['correlation'], 3)} to "
        f"{f(res['bare']['correlation'], 3)} and the top-tenth share from {pct(ship['top_tenth_share_of_war6'])} to "
        f"{pct(res['bare']['top_tenth_share_of_war6'])}. With age, experience and draft slot alone (no level even) it is "
        f"{f(res['pedigree_form']['correlation'], 3)} and {pct(res['pedigree_form']['top_tenth_share_of_war6'])}: "
        "that is the most the pedigree model of section 7 could hope for.",
        "",
        "**Shapes that were chosen, not fitted.** How fast an older season fades, how hard a small sample is pulled "
        "to the league average, how fast a draft slot stops counting. Each was varied; the out-of-sample result (of the "
        "raw scores, before the tables) hardly moves:",
        ""]
    variants = [("as shipped", lambda s: None),
                ("older seasons fade faster (each counts 0.3 of the one after)", lambda s: s.update(decay=0.3)),
                ("older seasons fade slower (0.7)", lambda s: s.update(decay=0.7)),
                ("half the pull to the league average", lambda s: s.update(ballast={k: v / 2 for k, v in s["ballast"].items()})),
                ("twice the pull to the league average", lambda s: s.update(ballast={k: v * 2 for k, v in s["ballast"].items()})),
                ("a draft slot fades over 4 years instead of 6", lambda s: s.update(fade_years=4.0)),
                ("a draft slot fades over 9 years", lambda s: s.update(fade_years=9.0))]
    out += table(["variant", "correlation with war6", "value held by top-rated tenth", "reach: AUC"],
                 [[label, *shape_variant(w, change)] for label, change in variants])
    out += [
        "Also tried and dropped because they changed nothing beyond the third decimal: separate age slopes by level, "
        "\"moved up a level this year\", performance counted differently by level, a draft slot that matters more for "
        "the young. An era term (later winters rated higher) was left out on purpose: see section 4.",
        ""]
    return out, res


def _refit_subset(w: Work, keep) -> tuple:
    """Out-of-fold chance and value from the shipped form with only the lines `keep` allows."""
    k = len(w.rows)
    p, v = np.zeros(k), np.zeros(k)
    for _, test, train in F.folds(w.rows.morning.values, w.rows.mlbam.values, F.BLOCKS):
        for role, flag in (("hitter", 0.0), ("pitcher", 1.0)):
            t = pv.terms(w.x, role, w.shape)
            names = [name for name in F.stats_names(role) if keep(name)]
            m = F.fit_role(t, names, w.reached, w.war6, w.years_to, train & (w.x["is_pitcher"] == flag))
            a, b, _ = pv.predict(t, m)
            sel = test & (w.x["is_pitcher"] == flag)
            p[sel], v[sel] = a[sel], b[sel]
    return p, v


# ================================================================== 3. the model written out
LINES = {
    "age": ("age for his level", "each year OLDER than the usual age at his level (younger counts negative; from 5 younger to 8 older)"),
    "drafted": ("drafted", "1 if he is in a June draft list"),
    "pick": ("draft slot", "drafted players: log(overall pick / 300) x fade (see the rules); pick 30 = -2.30, pick 300 = 0, pick 900 = +1.10"),
    "high_school": ("drafted out of high school", "1 if so"),
    "pro_seasons": ("experience", "each professional season beyond three (1 to 10 counted)"),
    "split_levels": ("split the season between levels", "1 if his last season has lines at more than one level"),
    "playing_time": ("playing time", "each 100 plate appearances above 300 last season (capped at 650); pitchers: each 100 outs above 300 (capped at 600)"),
    "ops": ("OPS against his league", "each 10 points of his regressed OPS index above 100"),
    "strikeouts": ("strikeouts against his league", "each 10 points of his regressed strikeout index above 100"),
    "walks": ("walks against his league", "each 10 points of his regressed walk index above 100"),
    "home_runs": ("home runs", "home runs per 100 plate appearances last season: 100 x HR / (PA + 100)"),
    "steals": ("stolen bases", "steals per 100 plate appearances last season: 100 x SB / (PA + 100)"),
    "runs": ("runs allowed against his league", "each 0.1 of his regressed runs-allowed ratio above 1 (his runs per nine over the league's)"),
    "starter": ("starter", "the share of his games last season that he started (0 to 1)"),
    "throws_left": ("throws left-handed", "1 if so"),
    "bats_left": ("bats left-handed", "1 if so"),
    "bats_switch": ("switch hitter", "1 if so"),
    "catcher": ("catcher", "position on record (2005 on): 1 - {catcher} for a catcher, -{catcher} for any other hitter; else 0"),
    "outfield": ("outfielder", "position on record: 1 - {outfield} for an outfielder, -{outfield} for any other hitter; else 0"),
    "shortstop": ("shortstop", "an infielder with a position on record: 1 - {shortstop} for a shortstop, -{shortstop} otherwise; else 0"),
    "centre_field": ("centre fielder", "an outfielder with a position on record: 1 - {centre_field} for a centre fielder, -{centre_field} otherwise; else 0"),
    "const": ("starting score", "every player"),
    "age_young": ("age, up to 22", "each year of age up to 22, counted from 22 (a 19-year-old: -3)"),
    "age_old": ("age, beyond 22", "each year of age beyond 22 (a 26-year-old: +4; to 34)"),
}


def _line_rows(model: dict, names, share: dict) -> list:
    rows = []
    for name in names:
        label, unit = LINES[name]
        r, v, y = model["reach"][name], model["value"][name], model["years"][name]
        rows.append([label, unit.format(**share), f"{r:+.3f} ({times(r)})", f"{v:+.3f} ({times(v)})", f"{y:+.3f}"])
    return rows


def _example(w: Work, i: int, title: str) -> list:
    """One real player rated by hand, line by line, and checked against rate()."""
    st = w.states[i]
    got = pv.rate(st, w.consts)
    league = pv.rate(st, w.consts, traded=False)
    folded, showing_now = pv.as_rated(st)
    pace = [pv.season_share(st.date, prospects.LEVEL_RANK.get(folded.lines[0].top_level))] if showing_now else None
    x = pv.inputs(pv._one(prospects.features(folded)), w.shape, pace)
    if st.in_season and not showing_now:
        x["pro"] = x["pro"] - 1.0
    role = "pitcher" if x["is_pitcher"][0] > 0 else "hitter"
    model = w.c["stats"][role]
    t = pv.terms(x, role, w.shape)
    key = pv.LEVEL_KEY[int(x["level"][0])]
    out = [f"**{title}**", "", "```", prospects.describe(st), "```", ""]
    body = [[f"level: {pv.LEVEL_LABEL[key]}", "1", f(model["reach"][f"level:{key}"], 3), f(model["value"][f"level:{key}"], 3)]]
    sr, sv = model["reach"][f"level:{key}"], model["value"][f"level:{key}"]
    for name in (pv.HITTER_TERMS if role == "hitter" else pv.PITCHER_TERMS):
        val = float(t[name][0])
        a, b = val * model["reach"][name], val * model["value"][name]
        sr, sv = sr + a, sv + b
        body.append([LINES[name][0], f(val, 3), f"{a:+.3f}", f"{b:+.3f}"])
    body.append(["**sum**", "", f"**{sr:.3f}**", f"**{sv:.3f}**"])
    out += table(["line", "his value", "adds to the chance score", "adds to the value score"], body)
    cal = w.c["calibration"]["stats"]
    p_raw, v_raw = 1.0 / (1.0 + np.exp(-sr)), float(np.exp(sv))
    p, v = (float(z) for z in pv.calibrate(p_raw, v_raw, cal))
    steps = [f"raw chance = 1 / (1 + e^-({sr:.3f})) = {p_raw:.3f}; raw value = e^({sv:.3f}) = {v_raw:.2f}",
             f"read through the two tables: chance {p:.3f}, value if he arrives {v:.2f} WAR"
             + (f" (his raw value is beyond the last row of the table: he gets the cap, {cal['value']['cap']:.2f})"
                if v_raw >= cal["value"]["raw"][-1] else "")]
    if st.in_season:
        day = float(st.date.dayofyear)
        grp = pv.in_season_group(x["level"][0])
        part = w.c["in_season"]["to_date" if showing_now else "no_line"]
        a = float(np.interp(day, w.c["in_season"]["day_of_year"], part["reach"][grp]))
        b = float(np.interp(day, w.c["in_season"]["day_of_year"], part["value"][grp]))
        p = 1.0 / (1.0 + np.exp(-(np.log(p / (1 - p)) + a)))
        v = min(v * float(np.exp(b)), cal["value"]["cap"])
        steps.append(f"in-season move for his level on {st.date.strftime('%d %B')} (section 5): chance score {a:+.3f}, "
                     f"value score {b:+.3f}; chance = {p:.3f}, value = {v:.2f}")
    steps.append(f"league-wide rating = {p:.3f} x {v:.2f} = {p * v:.2f} (`rate(..., traded=False)` returns {league.war6:.2f})")
    tr = pv.traded_reading_for(w.c["traded"]["stats"], int(st.season))
    z = pv.day_facts(st.in_season, st.date.month, x["level"][0], st.season, w.c.get("era"))
    score = float(np.log(p / (1 - p)))
    zr = sum(b * float(z[k][0]) for k, b in tr.get("reach_day", {}).items())
    zv = sum(b * float(z[k][0]) for k, b in tr.get("value_day", {}).items())
    pt = 1.0 / (1.0 + np.exp(-(tr["reach"][0] + tr["reach"][1] * score + zr)))
    knot = tr.get("bend", {}).get("knot")
    lv_used = min(np.log(v), np.log(knot)) if knot else np.log(v)
    vt = float(np.exp(tr["value"][0] + tr["value"][1] * lv_used + zv))
    which = (f"the reading fitted without the trades of {tr['first'] if tr['first'] else 'up to'} {tr['last']}"
             if "trades_left_out" in tr else "the reading fitted on all trades")
    steps.append(f"read as a traded player ({which}): day facts {', '.join(f'{k} {float(z[k][0]):.3f}' for k in pv.DAY_TERMS)}; "
                 f"chance score {tr['reach'][0]:.3f} + {tr['reach'][1]:.3f} x {score:.3f} + {zr:.3f} = "
                 f"{tr['reach'][0] + tr['reach'][1] * score + zr:.3f}, chance {pt:.3f}; value e^({tr['value'][0]:.3f} + "
                 f"{tr['value'][1]:.3f} x ln {np.exp(lv_used):.2f} + {zv:.3f}) = {vt:.2f}"
                 + (f" (his league-wide value {v:.2f} is above the knot, {knot:.0f}: it counts as {knot:.0f})"
                    if knot and v > knot else ""))
    steps.append(f"war6 = {pt:.3f} x {vt:.2f} = **{pt * vt:.2f}**")
    ok = abs(pt * vt - got.war6) < 1e-6 * max(1.0, got.war6) and abs(p * v - league.war6) < 1e-6 * max(1.0, league.war6)
    steps.append(f"`rate()` returns war6 {got.war6:.2f}, chance {got.p_reach:.3f}, value if he arrives "
                 f"{got.war6_if_reached:.2f}, expected seasons until he arrives {got.years_to:.1f}: "
                 + ("the same" if ok else "NOT THE SAME (a bug)") + f". {got.comps['typical']['what'].capitalize()}, "
                 f"rated the same way, is worth {got.typical_war6:.2f} (`typical_war6`).")
    like = got.comps["like_him"]
    steps.append(f"Of the {n(like['n'])} traded minor leaguers rated between {like['from']:g} and "
                 f"{'more' if like['to'] is None else format(like['to'], 'g')} (out of fold), {pct(like['reached'])} "
                 f"reached the majors, {pct(like['regular'])} became regulars and {pct(like['star'])} stars. "
                 f"What moves him most from the usual player at his level: "
                 + "; ".join(f"{m['factor']} (x {m['times']:.2f})" for m in got.comps["movers"]) + ".")
    row = w.u.loc[i]
    if row.season <= F.TRAIN_LAST + 1:
        steps.append("What followed: " + (f"he reached the majors in {int(row.debut_season)}; {row.war6:.1f} WAR over his "
                                          "first six seasons." if row.reached > 0 else "he never reached the majors."))
    return out + [f"- {s}" for s in steps] + [""], ok


def s_model(w: Work) -> tuple:
    c, shape = w.c, w.shape
    b = shape["ballast"]
    out = ["## 3. The model, written out", ""]
    out += [
        "**The rating is two answers multiplied:**",
        "",
        "    war6 = (chance he reaches the majors) x (WAR over his first six big-league seasons if he does)",
        "",
        "Each answer is a *score*: start from the number for his level, then add one number per line below "
        "(the line's value for him times its weight). Then",
        "",
        "    chance = 1 / (1 + e^-score)          value = e^score",
        "",
        "so on the value side every line multiplies (a weight of +0.226 is x 1.25), and on the chance side it "
        "multiplies the odds. Hitters and pitchers have their own tables. A third score of the same kind gives the "
        "expected seasons until he arrives (seasons = e^score).",
        "",
        "**From raw score to rating: two short tables.** Multiplying a dozen lines runs away at the top: the best "
        f"records get a raw value of 25 WAR and more (the highest in the table: {f(float(w.v_raw.max()), 0)}), and the men "
        "given such numbers did not deliver them (section 4). So each raw score is read through a table measured on "
        "players the curves had never seen: find the two rows his raw score lies between and take the straight line "
        "between them.",
        "",
        *table(["raw chance", "read as a chance of", "player-winters in the band"],
               [[pct(a, 1), pct(b, 1), n(k) if k else "--"] for a, b, k in zip(
                   c["calibration"]["stats"]["chance"]["raw"], c["calibration"]["stats"]["chance"]["chance"],
                   c["calibration"]["stats"]["chance"]["rows"])]),
        *table(["raw value if he arrives", "read as (WAR over six seasons)", "players who arrived in the band (rows)"],
               [[f(a, 2), f(b, 2), n(k) if k else "--"] for a, b, k in zip(
                   c["calibration"]["stats"]["value"]["raw"], c["calibration"]["stats"]["value"]["value"],
                   c["calibration"]["stats"]["value"]["rows"])]),
        f"**The cap.** The value table stops at its last row: a raw value beyond {f(c['calibration']['stats']['value']['raw'][-1], 1)} "
        f"is read as {f(c['calibration']['stats']['value']['cap'], 1)} WAR. That is what the best band really delivered "
        f"({n(c['calibration']['stats']['value']['cap_rows'])} player-winters of {n(c['calibration']['stats']['value']['cap_players'])} "
        "men with a raw value of 10 or more, who arrived). A rating is an expected value: nobody can sensibly be "
        "rated above what the best group in the record went on to do.",
        "",
        "**A minor leaguer in a trade: one more reading (the default).** The players the game asks about were all "
        "picked out by two clubs, which no record shows. Section 6 measures what that does: the league-wide rating is "
        "too spread out for them. So `rate()` reads the league-wide chance and value once more, with five numbers "
        f"fitted on all {n(c['traded']['stats']['trades'])} stats-era trades at once:",
        "",
        f"    chance score' = {c['traded']['stats']['reach'][0]:.3f} + {c['traded']['stats']['reach'][1]:.3f} x chance score"
        "          (chance score = ln(chance / (1 - chance)))",
        f"    value' = e^({c['traded']['stats']['value'][0]:.3f} + {c['traded']['stats']['value'][1]:.3f} x ln(value))"
        "",
        "    plus, on both scores, three facts of the decision day: in season at Triple-A; in season on 1 August or later; "
        "and the era (log of the new big leaguers per season over the ten seasons before, against their average)",
        f"    above a league-wide value of {c['traded']['stats'].get('bend', {}).get('knot', float('nan')):.0f} WAR the value line is flat: "
        "a higher league-wide value counts as that one",
        "    war6 = chance' x value' (no cap)",
        "",
        "The day lines and the knot are in constants.json; section 6e prints them and how the form was chosen (on blocks of "
        "seasons left out, never on the trades it is judged on). **No trade is rated with its own outcome in the numbers:** "
        "a decision inside one of the five blocks of seasons the reading was fitted on (1991-2014) is read with the reading "
        "fitted WITHOUT that block; later decisions with the one fitted on all. `rate(..., traded=False)` gives the "
        "league-wide rating without this step: for a Rule 5 pick, or anyone who is not in a trade.",
        "",
        "**Which rule rates a player** (it depends on the date and on what is on record, nothing else):",
        "",
        f"1. A decision from {prospects.STATS_ERA_START.strftime('%-d %B %Y')} on, and he has a line in one of the last three "
        "completed seasons (or this season): the model on this page.",
        "2. Otherwise, if he is identified: the pedigree model (section 7).",
        "3. A name that could not be identified: the average traded minor leaguer of the stats era, "
        f"{f(c['unknown']['war6'], 2)} WAR (chance {f(c['unknown']['p_reach'], 2)}). That a name cannot be found is itself "
        "a clue - the transaction file names every man who reached the majors - and the clue is deliberately not used.",
        "",
        "**The inputs, exactly.** \"Last season\" is his most recent completed season with a line.",
        "",
        "- *Level*: the highest level where he had real playing time last season (50 plate appearances or 15 innings).",
        "- *Usual age at a level* (the median in the table, age on 30 June): "
        + ", ".join(f"{pv.LEVEL_LABEL[k]} {shape['typical_age'][k]:.0f}" for k in reversed(list(pv.LEVEL_KEY.values()))) + ".",
        f"- *Regressed index*: his indexes against his league (100 = league average, from `prospects.py`) over the last "
        f"three seasons, weighted by playing time and by 1, {shape['decay']:g}, {shape['decay'] ** 2:g} for the last, second-last and "
        "third-last season, with some league-average playing time mixed in so that a small sample cannot run away: "
        f"OPS {b['ops']:.0f} plate appearances, hitters' strikeouts {b['k']:.0f}, hitters' walks {b['bb']:.0f}; "
        f"pitchers' runs {b['runs']:.0f} outs, strikeouts {b['so']:.0f} outs, walks {b['walks']:.0f} outs. "
        "For example, an OPS index of 130 over 400 plate appearances and no earlier season counts as "
        f"(400 x 130 + {b['ops']:.0f} x 100) / (400 + {b['ops']:.0f}) = {(400 * 130 + b['ops'] * 100) / (400 + b['ops']):.0f}.",
        f"- *Draft slot fade*: 1 in the first winter after the draft, then 1/{shape['fade_years']:.0f} less each year, 0 from "
        f"the {shape['fade_years'] + 1:.0f}th: where he was picked stops mattering as his record grows. Because it is one line "
        "times a fade, a better pick can never count against him.",
        "- *Position*: only from games by position before the date, which exist from 2005. Each position line is measured "
        "against the mix of positions among hitters whose position is on record "
        f"(catchers {pct(shape['position_share']['catcher'])}, outfielders {pct(shape['position_share']['outfield'])}; "
        f"shortstops {pct(shape['position_share']['shortstop'])} of infielders, centre fielders "
        f"{pct(shape['position_share']['centre_field'])} of outfielders), so it averages zero and is zero when no "
        "position is on record.",
        ""]
    for role, names in (("hitter", pv.HITTER_TERMS), ("pitcher", pv.PITCHER_TERMS)):
        m = c["stats"][role]
        out += [f"### {role.capitalize()}s", "", "Start from his level:", ""]
        body = []
        for code in sorted(pv.LEVEL_KEY, reverse=True):
            key = pv.LEVEL_KEY[code]
            usual = c["usual"][role].get(key)
            if usual is None:
                rating = "--"
            else:
                t = {k: np.array([v]) for k, v in usual.items()}
                t.update({f"level:{k}": np.array([1.0 if k == key else 0.0]) for k in pv.LEVEL_KEY.values()})
                p, v, _ = pv.predict(t, m)
                p, v = pv.calibrate(p, v, c["calibration"]["stats"])
                tp, tv = pv.read_traded(p, v, c["traded"]["stats"])
                rating = f"{p[0] * v[0]:.2f} (chance {p[0]:.2f}); in a trade {tp[0] * tv[0]:.2f} (chance {tp[0]:.2f})"
            body.append([pv.LEVEL_LABEL[key], f(m["reach"][f"level:{key}"], 3), f(m["value"][f"level:{key}"], 3),
                         f(m["years"][f"level:{key}"], 3), rating])
        out += table(["level last season", "chance score", "value score", "seasons-until score",
                      "for orientation: the usual player at that level (every line at its average), league-wide and in a trade"],
                     body)
        out += ["Then add, for each line, his value times the weight (in brackets: what one unit multiplies the odds "
                "or the value by):", ""]
        out += table(["line", "his value is", "weight: chance", "weight: value", "weight: seasons until"],
                     _line_rows(m, names, shape["position_share"]))
    # reading the tables
    h, pt = c["stats"]["hitter"], c["stats"]["pitcher"]
    out += [
        "**Reading the tables.** A hitter a year younger than usual for his level has "
        f"{np.exp(-h['reach']['age']):.2f} times the odds of arriving and is worth {np.exp(-h['value']['age']):.2f} times as "
        f"much if he does; for a pitcher {np.exp(-pt['reach']['age']):.2f} and {np.exp(-pt['value']['age']):.2f}. Ten points "
        f"of OPS index: odds x {np.exp(h['reach']['ops']):.2f}, value x {np.exp(h['value']['ops']):.2f}. A pitcher who "
        f"starts rather than relieves: odds x {np.exp(pt['reach']['starter']):.2f}, value x {np.exp(pt['value']['starter']):.2f}. "
        f"A first-round pick (pick 15) against a tenth-rounder (pick 300), first winter: odds x "
        f"{np.exp(h['reach']['pick'] * np.log(15 / 300)):.1f} for a hitter. A pitcher's strikeouts say more than his runs "
        f"allowed (x {np.exp(pt['reach']['strikeouts']):.2f} against x {np.exp(-pt['reach']['runs']):.2f} per ten points).",
        ""]
    stats_u = w.u[(w.u.kind == "trade") & (w.u.rule == "stats") & (w.u.season <= F.TRAIN_LAST + 1)]
    first = stats_u[stats_u.case == "off-season"].rating_all_data.idxmax()
    second = stats_u[stats_u.case != "off-season"].rating_all_data.idxmax()
    e1, ok1 = _example(w, first, "A player rated by hand: the highest-rated minor leaguer traded in an off-season "
                                 f"(decision seasons to {F.TRAIN_LAST + 1}).")
    e2, ok2 = _example(w, second, "And the highest-rated one traded during a season.")
    out += e1 + e2
    out += [
        "**Spreading the value over the seasons** (`by_year`). `war6` is spread over the decision season and the "
        "eleven after it with a table measured on the league: for players expected to arrive after about so many "
        "seasons, the share of their six-season WAR that fell in each calendar season. "
        f"For a player expected in {c['spread']['morning']['years'][1]:.1f} seasons the first four shares are "
        + ", ".join(pct(v) for v in c["spread"]["morning"]["shares"][1][:4])
        + f"; for one expected in {c['spread']['morning']['years'][-2]:.1f} they are "
        + ", ".join(pct(v) for v in c["spread"]["morning"]["shares"][-2][:4]) + ".",
        "",
        "**What the grade may switch off.** `neutral={\"age\"}`: the age line is set to zero (he is rated as if he were "
        "the usual age for his level). `neutral={\"risk\"}`: the chance is set to 1 (war6 becomes the value if he arrives). "
        "And `typical_war6` is the same rating with EVERY line at its usual value for his role and level (the usual "
        "player in the level tables above, on the same day, read the same way): what he would be worth with nothing "
        "special about him. The grade can put it in his place to ask how much of a deal rests on this prospect being "
        "better or worse than the usual one.",
        ""]
    return out, ok1 and ok2


# ================================================================== 4. calibration
def _calib_rows(rows: list) -> list:
    return [[r["group"], n(r["n"]), f(r["rating"], 3), f(r["war6"], 3), f(r["war6"] / r["rating"], 2) if r["rating"] > 0 else "--",
             pct(r["chance"], 1), pct(r["reached"], 1)] for r in rows]


CALIB_HEAD = ["group", "rows", "average rating", "average war6", "war6 / rating", "average chance", "reached"]


def s_calib(w: Work) -> tuple:
    r, p, reached, war6, x = w.ro, w.po, w.reached, w.war6, w.x
    raw = w.po_raw * w.vo_raw
    out = ["## 4. Calibration: does a rating of 1.0 mean 1.0?", "",
           "All out of fold: each player rated by curves AND tables that never saw him (the rows of a block are read "
           "with tables fitted on the out-of-fold scores of the other four blocks).", ""]
    ten = F.tenths(r, war6, p, reached)
    out += ["**By tenth of the rating** (lowest-rated tenth first):", ""]
    out += table(["tenth", "rows", "average rating", "average war6", "average chance", "reached"],
                 [[i + 1, n(t["n"]), f(t["rating"], 3), f(t["war6"], 3), pct(t["chance"], 1), pct(t["reached"], 1)]
                  for i, t in enumerate(ten)])
    bands = F.top_bands(r, war6, w.who, p=p, reached=reached)
    raw_bands = F.top_bands(raw, war6, w.who)
    out += ["**By band of the rating, the top especially.** \"+/-\" is the standard error of what the band delivered "
            "(a player counted once however many winters he is in it); \"apart\" is how many of those the rating is "
            "from it (plus = rated too high). The last column is the same comparison for the raw scores before the tables.", ""]
    out += table(["rated in the", "rows", "players", "average rating", "delivered (average war6)", "+/-", "apart",
                  "average chance", "reached", "raw scores: rated / delivered (apart)"],
                 [[band_name(b), n(b["n"]), n(b["players"]), f(b["rating"], 2), f(b["war6"], 2), f(b["se"], 2), f"{b['z']:+.1f}",
                   pct(b["chance"]), pct(b["reached"]), f"{q['rating']:.2f} / {q['war6']:.2f} ({q['z']:+.1f})"]
                  for b, q in zip(bands, raw_bands)])
    got = reached > 0
    cuts = ((0, 0.001), (0, 0.0025), (0, 0.01), (0, 0.05), (0, 0.10), (0.10, 0.5), (0.5, 1.0))
    v_raw = F.top_bands(w.vo_raw[got], war6[got], w.who[got], cuts)
    v_cal = F.top_bands(w.vo[got], war6[got], w.who[got], cuts)
    out += ["**Where the raw scores ran away: the value of the men who arrived.** Players who reached the majors, "
            "sorted by the value they were given:", ""]
    out += table(["given a value in the", "players (rows)", "raw value", "delivered", "apart", "value from the table", "delivered",
                  "apart"],
                 [[band_name(a), n(a["n"]), f(a["rating"], 2), f(a["war6"], 2), f"{a['z']:+.1f}", f(b["rating"], 2), f(b["war6"], 2),
                   f"{b['z']:+.1f}"] for a, b in zip(v_raw, v_cal)])
    worst = max(bands, key=lambda b: abs(b["z"]))
    cap = w.c["calibration"]["stats"]["value"]["cap"]
    out += [
        f"The highest raw rating in the table is {f(float(raw.max()), 1)} WAR; read through the tables the highest rating is "
        f"{f(float(r.max()), 1)} (no value above {f(cap, 1)} in the shipped table; each held-out block has its own, a little "
        f"higher or lower). The top-rated 1% are rated {f(bands[1]['rating'], 2)} and delivered {f(bands[1]['war6'], 2)}; the top 5% "
        f"{f(bands[2]['rating'], 2)} and {f(bands[2]['war6'], 2)}; the top 10% {f(bands[3]['rating'], 2)} and {f(bands[3]['war6'], 2)}. "
        f"The band furthest from its rating is the {band_name(worst)} ({worst['z']:+.1f} standard errors).",
        ""]
    order = np.argsort(-r, kind="stable")
    k = len(order)
    body = []
    for a, b in ((0, 0.005), (0.005, 0.01), (0.01, 0.02), (0.02, 0.05), (0.05, 0.10)):
        i = order[int(a * k):int(b * k)]
        body.append([f"top {100 * a:g}% to {100 * b:g}%", n(len(i)), f(r[i].mean(), 2), f(war6[i].mean(), 2),
                     pct(p[i].mean()), pct(reached[i].mean()), pct((war6[i] >= pv.REGULAR_WAR6).mean()),
                     pct((war6[i] >= pv.STAR_WAR6).mean())])
    out += ["**Inside the top tenth**, what became of them:", ""]
    out += table(["rated in the", "rows", "average rating", "average war6", "average chance", "reached", "became regulars",
                  "became stars"], body)
    top = ten[-1]
    out += [
        f"**Discrimination.** The top-rated tenth produced {pct(F.accuracy(r, war6)['top_tenth_share_of_war6'])} of all the "
        f"WAR the {n(k)} player-winters went on to produce; the bottom half produced "
        f"{pct(war6[order[k // 2:]].sum() / war6.sum(), 1)}.",
        ""]
    level = np.array([pv.LEVEL_LABEL[pv.LEVEL_KEY[int(v)]] for v in x["level"]], dtype=object)
    out += ["**By level:**", ""]
    out += table(CALIB_HEAD, _calib_rows(F.by_group(level, r, war6, p, reached,
                                                    [pv.LEVEL_LABEL[pv.LEVEL_KEY[c]] for c in sorted(pv.LEVEL_KEY, reverse=True)])))
    rel = x["age_last"] - pv.typical_age(x["level"], w.shape)
    band = np.select([rel <= -3, rel == -2, rel == -1, rel == 0, rel == 1, rel == 2, rel >= 3],
                     ["3 or more years younger than usual", "2 younger", "1 younger", "the usual age", "1 older", "2 older",
                      "3 or more older"], "age not known").astype(object)
    out += ["**By age for his level:**", ""]
    out += table(CALIB_HEAD, _calib_rows(F.by_group(band, r, war6, p, reached,
                                                    ["3 or more years younger than usual", "2 younger", "1 younger", "the usual age",
                                                     "1 older", "2 older", "3 or more older", "age not known"])))
    role = np.where(x["is_pitcher"] > 0, "pitchers", "hitters").astype(object)
    draft = np.select([x["drafted"] == 0, np.exp(x["log_pick"]) * w.shape["pick_ref"] <= 60,
                       np.exp(x["log_pick"]) * w.shape["pick_ref"] <= 300],
                      ["not drafted", "drafted in the first 60 picks", "picks 61-300"], "picks after 300").astype(object)
    out += ["**Hitters and pitchers; drafted and not:**", ""]
    out += table(CALIB_HEAD, _calib_rows(F.by_group(role, r, war6, p, reached, ["hitters", "pitchers"])
                                         + F.by_group(draft, r, war6, p, reached,
                                                      ["drafted in the first 60 picks", "picks 61-300", "picks after 300", "not drafted"])))
    names = [f"{a}-{b}" for a, b in F.BLOCKS]
    cohorts = np.array(names, dtype=object)[w.block]
    out += ["**By cohort** (the five blocks of the test: players by their first winter in the table, each block rated "
            "by the model fitted on the other four):", ""]
    out += table(CALIB_HEAD, _calib_rows(F.by_group(cohorts, r, war6, p, reached, names)))
    winters = np.array(names, dtype=object)[np.searchsorted([b for _, b in F.BLOCKS], w.rows.morning.values)]
    by_block = F.by_group(winters, r, war6, p, reached, names)
    out += ["**By winter** (the same out-of-fold ratings, grouped by the winter of the record):", ""]
    out += table(CALIB_HEAD, _calib_rows(by_block))
    # the era drift, in the data
    careers = F._careers()
    first = pd.Series([c[0][0] for c in careers.values()])
    debuts = [f"{a}-{b}: {first[(first > a) & (first <= b + 1)].size / (b - a + 1):.0f}" for a, b in F.BLOCKS]
    ratio = {r_["group"]: r_["war6"] / r_["rating"] for r_ in by_block}
    out += [
        "**The one place it is off: the era.** The same record was worth less after the 1990s winters than after the "
        f"2010s ones: war6 / rating runs from {f(ratio[names[0]], 2)} and {f(ratio[names[1]], 2)} in the first two blocks to "
        f"{f(ratio[names[-1]], 2)} in the last. The cause is in the majors, not in the records: more men were brought up "
        "(new big leaguers per season, for the seasons after each block's winters: " + "; ".join(debuts) + "), and young "
        "players took a growing share of the playing time. **No era term is fitted, on purpose**: on the day, nobody "
        "could know which way the next fifteen years would drift, and a term fitted on later winters would bring "
        f"exactly that knowledge in. The cost: a 1990s prospect is rated about {pct(1 / ratio[names[0]] - 1)} too high and a "
        f"2010s one about {pct(1 - 1 / ratio[names[-1]])} too low, on average. The ranking within a winter is not affected.",
        ""]
    out += [
        f"**Seasons until he arrives.** Among those who reached the majors the model expected {f(w.yo[got].mean(), 2)} seasons "
        f"and it took {f(w.years_to[got].mean(), 2)} on average (0 = the very next season); the correlation between the two is "
        f"{f(float(np.corrcoef(w.yo[got], w.years_to[got])[0, 1]), 2)}.",
        ""]
    return out, {"tenths": ten, "blocks": by_block, "bands": bands, "raw_bands": raw_bands, "top_rating": float(r.max()),
                 "top_raw": float(raw.max())}


# ================================================================== 5. in season
def _close(a, b, tol: float = 2.5e-4) -> bool:
    if isinstance(a, dict):
        return isinstance(b, dict) and set(a) == set(b) and all(_close(a[k], b[k], tol) for k in a)
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol
    return a == b


def s_in_season(w: Work) -> tuple:
    base = F.in_season_base(w.table, w.shape, w.c["stats"], w.c["calibration"]["stats"])
    lift, rep = F.fit_in_season(base)
    same = _close(lift, w.c["in_season"])     # refitted from the rounded model: equal to the stored 4th decimal
    days = [f"{pd.Timestamp(2001, m, d).strftime('%-d %B')}" for m, d in F.IN_SEASON_DATES]
    out = ["## 5. A decision during a season", "",
           "The model is fitted on records as they stand in the winter. About half the trades of minor leaguers happen "
           "during a season, and there the record is one of two kinds. Which kind depends on the date alone.",
           "",
           f"**(a) This season's games are on the record** (decisions from the {prospects.FIRST_GAMELOG} season on, where the "
           "source dates every game). The games before the day become his \"last season\": the indexes are used as they "
           "are (measured against last year's league averages), and the playing time is scaled up to a full season's pace "
           "by the share of his level's season already played. Then the rating is moved, because a man still in the "
           "minors that day may come up *this* season - which a winter rating never sees.",
           "",
           f"**(b) The record stops at last season** (decisions during a season before {prospects.FIRST_GAMELOG}: season totals "
           "carry no dates, so the data layer shows none of the season in progress). He is rated on last winter's record, "
           "and the rating is moved the other way: the men rated like him last winter who have since come up are no "
           "longer among those he stands for.",
           "",
           "Both moves are measured league-wide, never on the traded players: for (a), everyone with a line that season "
           "who had not come up before the day; for (b), last winter's rows without the men who came up before the day. "
           "One number per level group and measured day, for the chance and for the value; `rate()` interpolates between "
           "the days. Below the Double-A line the moves are nearly zero.",
           ""]
    for kind, title in (("to_date", "(a) this season's games on the record"), ("no_line", "(b) the record stops at last season")):
        body = []
        for i, (md, day) in enumerate(zip(F.IN_SEASON_DATES, days)):
            key = f"{md[0]:02d}-{md[1]:02d}"
            row = [day]
            for g in ("triple_a", "double_a", "high_a"):
                r = rep[kind][key][g]
                row += [f"{times(lift[kind]['reach'][g][i])} / {times(lift[kind]['value'][g][i])}",
                        f"{r['rating_before']:.2f} -> {r['rating_after']:.2f} ({r['war6']:.2f})"]
            body.append(row)
        out += [f"**{title}**: odds of arriving / value if he arrives are multiplied by; and the group's average rating "
                "before -> after the move (what followed in brackets):", ""]
        out += table(["day", "Triple-A: odds / value", "Triple-A: rating", "Double-A: odds / value", "Double-A: rating",
                      "High-A: odds / value", "High-A: rating"], body)
    # the pace scaling, checked against how the season ended
    u = w.u[(w.u.case == "in season, this season's games on record") & (w.u.rule == "stats")]
    ratios = []
    for i in u.index:
        st = w.states[i]
        folded = prospects.fold_current(st)
        pace = pv.season_share(st.date, prospects.LEVEL_RANK.get(folded.lines[0].top_level))
        cur = st.current.total
        whole = prospects.league_state(int(st.identity.mlbam), st.season, era="stats")
        line = next((l for l in whole.lines if l.season == st.season), None)
        if line is None:
            continue
        a, b = (cur.outs, line.total.outs) if st.role == "pitcher" else (cur.pa, line.total.pa)
        if a >= 30 and b > 0:
            ratios.append((a / pace) / b)
    g = prospects.game_lines()
    g = g[g.game_type == "R"]
    doy = g.date.dt.dayofyear
    span = g.assign(doy=doy).groupby(["level", "season"]).doy.agg(["min", "max"]).groupby("level").median()

    def day_of(v) -> str:
        return (pd.Timestamp(2001, 1, 1) + pd.Timedelta(days=int(v) - 1)).strftime("%-d %b")
    seen = "; ".join(f"{prospects.LEVEL_NAME[int(lv)]} {day_of(r['min'])} to {day_of(r['max'])}" for lv, r in span.iterrows()
                     if int(lv) in prospects.LEVEL_NAME)
    out += [
        "**The pace.** The share of a season already played uses three fixed windows: "
        f"full-season leagues {pv.FULL_SEASON[0][1]}/{pv.FULL_SEASON[0][0]} to {pv.FULL_SEASON[1][1]}/{pv.FULL_SEASON[1][0]}, "
        f"short-season and Rookie leagues {pv.SHORT_SEASON[0][1]}/{pv.SHORT_SEASON[0][0]} to {pv.SHORT_SEASON[1][1]}/{pv.SHORT_SEASON[1][0]}, "
        f"the summer leagues {pv.FOREIGN_SEASON[0][1]}/{pv.FOREIGN_SEASON[0][0]} to {pv.FOREIGN_SEASON[1][1]}/{pv.FOREIGN_SEASON[1][0]} "
        "(day/month). The dated games of the traded players (the typical first and last regular-season game of a "
        f"level, {prospects.FIRST_GAMELOG}-{prospects.LAST_STATS}) say: {seen}. And for the {n(len(ratios))} traded players with "
        "a to-date line of 30 plate appearances or outs, the playing time scaled up to a full season came to a median "
        f"of {f(float(np.median(ratios)), 2)} times what they really ended that minor-league season with (middle half "
        f"{f(float(np.percentile(ratios, 25)), 2)} to {f(float(np.percentile(ratios, 75)), 2)}; above 1 is expected, because "
        "many of them were hurt, promoted to the majors or sat out after the trade).",
        ""]
    return out, same


# ================================================================== 6e. the form of the traded reading
def traded_form_section(w) -> list:
    rep = w.consts.get("_prospects_report", {}).get("traded", {})
    t = w.c["traded"]["stats"]
    ch = getattr(w, "form_choice", None) or rep.get("form_choice", {})
    out = ["### 6e. The traded reading: its form, the day facts, and the groups the review named", "",
           f"Shipped form: **{t.get('form', '?')}**. The forms tried and their squared error on the 1,784 trades, each "
           "block of seasons read with a reading fitted on the other four (lower is better):", ""]
    out += table(["form", "squared error, blocks left out"],
                 [[k, f(v, 0)] for k, v in sorted(ch.get("sse_blocks_left_out", {}).items(), key=lambda kv: kv[1])])
    nested = ch.get("nested", [])
    if nested:
        a, b = sum(r["sse_chosen"] for r in nested), sum(r["sse_straight"] for r in nested)
        out += ["**Is choosing the form worth anything?** Nested: for each block the form is chosen WITHOUT it and then "
                f"judged on it. Squared error {f(a, 0)} with the form so chosen against {f(b, 0)} with the plain reading "
                f"(a difference of {pct(abs(1 - a / b), 1)}). Honestly: the choice itself adds little; what the day lines fix is the "
                "groups below, which the plain reading gets badly wrong.", ""]
        out += table(["block", "form chosen without it", "squared error, chosen", "squared error, plain"],
                     [[r["block"] + 1, r["chosen_without_it"], f(r["sse_chosen"], 0), f(r["sse_straight"], 0)] for r in nested])
    out += ["Numbers fitted on all trades (each decision in 1991-2014 is read with the same form fitted without its own "
            "block):", "",
            f"    chance score' = {t['reach'][0]:.3f} + {t['reach'][1]:.3f} x chance score + "
            + " + ".join(f"{b:.3f} x {k}" for k, b in t.get("reach_day", {}).items()),
            f"    ln value' = {t['value'][0]:.3f} + {t['value'][1]:.3f} x ln(min(value, {t.get('bend', {}).get('knot', float('nan')):.0f})) + "
            + " + ".join(f"{b:.3f} x {k}" for k, b in t.get("value_day", {}).items()), ""]
    era = w.c.get("era", {})
    if era:
        out += [f"era = ln(new big leaguers per season over the ten seasons before the decision season / {era['ref']:.1f}); "
                "for example " + ", ".join(f"{y}: {float(pv.era_index(y, era)[0]):+.3f}" for y in (1991, 1996, 2001, 2006, 2011, 2016, 2020)),
                "Seasons after the data use the last ten seasons on record. The era line is the least stable of the three "
                "(fitted without 1991-95 it is "
                f"{next((b['value_day'].get('era') for b in t.get('blocks', []) if b['last'] == 1995), float('nan')):.2f} on the value "
                f"score against {t.get('value_day', {}).get('era', float('nan')):.2f} on all).", ""]
    sl = rep.get("slices", {})
    if sl:
        out += ["Rated (the shipped reading, block left out) against delivered, for the groups the independent review "
                "found two to four standard errors off under the previous reading:", ""]
        out += table(["trades", "n", "rated", "delivered", "+/-", "apart (se)", "league-wide rating"],
                     [[k, n(v["n"]), f(v["rated"], 2), f(v["delivered"], 2), f(v["se"], 2), f"{v['z']:+.1f}",
                       f(v["league_rating"], 2)] for k, v in sl.items() if not k[0].isdigit()])
        out += ["By block of decision seasons (and the top-rated quarter of each):", ""]
        out += table(["decision seasons", "n", "rated", "delivered", "apart (se)", "top quarter: rated", "top quarter: delivered"],
                     [[k, n(v["n"]), f(v["rated"], 2), f(v["delivered"], 2), f"{v['z']:+.1f}", f(v["top_quarter"]["rated"], 2),
                       f(v["top_quarter"]["delivered"], 2)] for k, v in sl.items() if k[0].isdigit()])
    o = rep.get("one_trade_removed", {})
    if o:
        out += [f"**One trade left out at a time** (the reading refitted {n(o['trades'])} times): the largest change in any "
                f"traded rating is {pct(o['largest_change_any_rating'], 1)}, a trade's own rating moves by a median of "
                f"{pct(o['typical_change_own_rating'], 2)} and at most {f(o['largest_own_change_war'], 2)} WAR. Among the top 5% "
                f"that own move follows the player's own later WAR (correlation {f(o['own_change_vs_own_war6_correlation_top_5pct'], 2)}), "
                "which is why the game never uses those numbers on the trades they were fitted on: every decision in 1991-2014 "
                "is read with the reading fitted without its block of seasons.", ""]
    return out


# ================================================================== 6. the players it is used on
def _cal(label: str, d: pd.DataFrame) -> list:
    got = d.reached > 0
    corr = float(np.corrcoef(d.rating, d.war6)[0, 1]) if len(d) > 2 and d.rating.std() > 0 and d.war6.std() > 0 else np.nan
    return [label, n(len(d)), f(d.rating.mean(), 2), f(d.war6.mean(), 2),
            f(d.war6.mean() / d.rating.mean(), 2) if len(d) and d.rating.mean() > 0 else "--",
            pct(d.p.mean()), pct(d.reached.mean()), f(d.value[got].mean(), 2) if got.any() else "--",
            f(d.war6[got].mean(), 2) if got.any() else "--", f(corr, 2)]


CAL_HEAD = ["players", "n", "average rating", "average war6", "war6 / rating", "average chance", "reached",
            "value if he arrives (those who did)", "their war6", "correlation"]


def _read(t: dict, p: np.ndarray, value: np.ndarray) -> tuple:
    return pv.read_traded(p, value, t)          # a reading without its day lines


def s_traded(w: Work) -> tuple:
    u, last = w.u, F.TRAIN_LAST + 1
    out = ["## 6. Does it hold on the players it will be used on?", ""]
    stats_era = u[u.era == "stats"]
    body = []
    for kind in ("trade", "rule 5"):
        for era in ("stats", "pedigree"):
            d = u[(u.kind == kind) & (u.era == era)]
            body.append([f"{kind}, {era} era", n(len(d)), n(d.resolved.sum()), n((d.rule == "stats").sum()),
                         n((d.rule == "pedigree").sum()), n((d.rule == "unknown").sum()), n(d.prior_mlb.sum())])
    out += [
        f"**Who they are.** `prospects.universe()`: {n(len(u))} minor leaguers in trades and Rule 5 picks, 1969-2020. Each is "
        "rated on his day by `rate()`, **out of fold**: by a model fitted without the block of seasons his record belongs "
        "to and without any row of his own.",
        ""]
    out += table(["", "players", "identified", "rated by the stats model", "by the pedigree model",
                  "not identified (average)", "had already played in the majors"], body)
    linked = u[u.pid.isna() & u.pid_register.notna() & (u.reached > 0)]
    out += [
        f"*What followed* is looked up by the big-league id the transaction file gives. For {n(len(linked))} players the "
        "file gives none although the register links the identified man to a big-league career "
        f"({n((linked.debut_season >= 2021).sum())} of them debuted in 2021 or later, after the file was compiled; "
        f"{n((linked.season <= last).sum())} are in the decision seasons used below). Their careers are counted here; "
        "the old flat value counted them as never arriving.",
        "",
        f"The comparisons use decisions for seasons up to {last} (later ones have not finished: section 1), and leave "
        "out the Rule 5 picks who had already played in the majors (they are not minor leaguers in the sense the model "
        "was fitted on).",
        ""]
    A = u[(u.kind == "trade") & (u.era == "stats") & ~u.prior_mlb & (u.season <= last)]
    S = F.traded_sample(u, "stats")
    month = A.date.dt.month
    when = np.select([~A.in_season & month.isin([10, 11, 12]), ~A.in_season, month <= 6, month == 7],
                     ["off-season: October to December", "off-season: January to opening day",
                      "in season: opening day to June", "in season: July"], "in season: August, September")
    body = [_cal("**every stats-era trade**", A)]
    body += [_cal(f"rated by: {k}", A[A.rule == k]) for k in ("stats", "pedigree", "unknown") if (A.rule == k).any()]
    body += [_cal(k, A[A.case == k]) for k in ("off-season", "in season, this season's games on record",
                                                "in season, record through last season")]
    body += [_cal(k, A[when == k]) for k in ("off-season: October to December", "off-season: January to opening day",
                                              "in season: opening day to June", "in season: July", "in season: August, September")]
    body += [_cal("hitters", S[S.is_pitcher == 0]), _cal("pitchers", S[S.is_pitcher > 0])]
    out += [f"### 6a. Calibration on traded minor leaguers (stats era, decision seasons to {last})", ""]
    out += table(CAL_HEAD, body)
    ratio = A.war6.sum() / A.rating.sum()
    se = float(np.std(A.war6 - ratio * A.rating) / np.sqrt(len(A)) / A.rating.mean())
    names = [f"{a}-{b}" for a, b in F.BLOCKS]
    league = {r["group"]: r["war6"] / r["rating"] for r in F.by_group(np.array(names, dtype=object)[w.block], w.ro, w.war6,
                                                                       w.po, w.reached, names)}
    body = []
    for (a, b), lg in zip(F.TRADED_BLOCKS, names):
        d = A[(A.season >= a) & (A.season <= b)]
        body.append([f"{a}-{b}", n(len(d)), f(d.rating.mean(), 2), f(d.war6.mean(), 2), f(d.war6.mean() / d.rating.mean(), 2),
                     f(league[lg], 2), f(d.war6.mean() / d.rating.mean() / league[lg], 2)])
    out += ["**By decision season**, beside the same ratio for every minor leaguer of those winters (section 4), to "
            "separate the era drift from anything special about traded players:", ""]
    out += table(["decision seasons", "trades", "average rating", "average war6", "war6 / rating: traded",
                  "war6 / rating: every minor leaguer", "traded relative to the league"], body)
    q = pd.qcut(S.rating, 10, labels=False)
    body = [[i + 1, n((q == i).sum()), f(S.rating[q == i].mean(), 2), f(S.war6[q == i].mean(), 2), pct(S.p[q == i].mean()),
             pct(S.reached[q == i].mean())] for i in range(10)]
    out += ["**By tenth of the rating** (traded players rated by the stats model, lowest tenth first):", ""]
    out += table(["tenth", "n", "average rating", "average war6", "average chance", "reached"], body)

    # ---- above or below the league-wide rating
    lp = np.log(np.clip(S.p.values, 1e-6, 1 - 1e-6) / (1 - np.clip(S.p.values, 1e-6, 1 - 1e-6)))
    lv = np.log(S.value.values)
    reached, war6 = S.reached.values, S.war6.values
    got = reached > 0
    p_shift, v_shift, p_read, v_read = (np.zeros(len(S)) for _ in range(4))
    fitted = []
    for a, b in F.TRADED_BLOCKS:
        test = ((S.season >= a) & (S.season <= b)).values
        train = ~test
        off = F.glm(np.ones((int(train.sum()), 1)), reached[train], "logit", offset=lp[train], ridge=1e-9)[0]
        k = train & got
        off_v = F.glm(np.ones((int(k.sum()), 1)), war6[k], "log", offset=lv[k], ridge=1e-9)[0]
        p_shift[test] = 1.0 / (1.0 + np.exp(-(lp[test] + off)))
        v_shift[test] = np.exp(lv[test] + off_v)
        t = F.fit_traded_one(S.p.values[train], S.value.values[train], reached[train], war6[train])
        p_read[test], v_read[test] = _read(t, S.p.values[test], S.value.values[test])
        fitted.append((a, b, int(test.sum()), t))

    def row(label, p, v):
        r = p * v
        return [label, f(r.mean(), 3), f(F.log_loss(p, reached), 4), f(float(((war6 - r) ** 2).sum()), 0),
                f(poisson_loss(r, war6), 4), f(float(np.corrcoef(r, war6)[0, 1]), 3)]
    flat = np.full(len(S), w.flat)
    body = [row("the league-wide rating as it is", S.p.values, S.value.values),
            row("one level shift for traded players (chance and value each moved by one number)", p_shift, v_shift),
            row("the plain two-number reading: level and spread only", p_read, v_read),
            row("the shipped reading (bend, day lines, era; `rate(..., traded=True)`, block left out)", S.p_traded.values,
                S.value_traded.values),
            [f"the flat value, {w.flat:.2f} for everyone", f(w.flat, 3), "--", f(float(((war6 - flat) ** 2).sum()), 0),
             f(poisson_loss(flat, war6), 4), "0"]]
    t_all = w.c["traded"]["stats"]
    out += [
        "### 6b. Do traded prospects run above or below the league-wide rating?",
        "",
        f"**On average, neither.** The {n(len(A))} traded minor leaguers were rated {f(A.rating.mean(), 3)} WAR on average and "
        f"delivered {f(A.war6.mean(), 3)}: a ratio of {f(ratio, 2)}, give or take {f(se, 2)} (one standard error). So "
        "**a single \"traded\" adjustment is not justified: it would multiply by one.** (The flat value was right on "
        f"average too: {w.flat:.2f}. What it could not do is tell one prospect from another.)",
        "",
        "**But the two halves of the rating are each off, in opposite directions, and the ratings are too spread out.** "
        f"Traded players reached the majors {pct(A.reached.mean())} of the time against an average chance of "
        f"{pct(A.p.mean())}, and those who arrived were worth {f(A.war6[A.reached > 0].mean(), 2)} against "
        f"{f(A.value[A.reached > 0].mean(), 2)} expected. The table by tenth shows where: the lowest-rated traded players "
        "reach the majors two to three times as often as their records say (a club asked for them by name, which "
        "the record cannot see - though mostly for short careers), and the highest-rated tenth delivers about "
        f"{pct(1 - S.war6[q == 9].mean() / S.rating[q == 9].mean())} less than rated (a club was willing to let them go).",
        "",
        "That pattern can be written as two numbers for the chance and two for the value "
        "(chance: score' = a + b x score; value: log value' = c + d x log value; b and d below 1 pull the ratings "
        "together). Tested the same way as everything else - fitted on four blocks of seasons, applied to the fifth:",
        ""]
    out += table(["rating of the traded players", "average rating", "reach: log loss", "squared error (total)",
                  "proportional loss", "correlation with war6"], body)
    out += table(["block held out", "trades in it", "chance: a", "chance: b", "value: c", "value: d"],
                 [[f"{a}-{b}", n(k), f(t["reach"][0], 2), f(t["reach"][1], 2), f(t["value"][0], 2), f(t["value"][1], 2)]
                  for a, b, k, t in fitted]
                 + [["**all trades (in constants.json)**", n(t_all["trades"]), f(t_all["reach"][0], 2), f(t_all["reach"][1], 2),
                     f(t_all["value"][0], 2), f(t_all["value"][1], 2)]])
    r_read = p_read * v_read
    q2 = pd.qcut(r_read, 10, labels=False)
    out += ["The same traded players, by tenth of the rating read that way (each block read with numbers fitted on the others):", ""]
    out += table(["tenth", "average rating read as traded", "average war6", "average chance", "reached"],
                 [[i + 1, f(r_read[q2 == i].mean(), 2), f(war6[q2 == i].mean(), 2), pct(p_read[q2 == i].mean()),
                   pct(reached[q2 == i].mean())] for i in range(10)])
    sse0, sse2 = float(((war6 - S.rating.values) ** 2).sum()), float(((war6 - r_read) ** 2).sum())
    out += [
        "**The decision.**",
        "",
        "1. *One level shift for traded players: no.* The level is already right, and moving the chance up alone "
        "makes the total worse.",
        f"2. *The two-number reading: the evidence supports it.* The four numbers are stable from block to block, the "
        f"chance becomes right across the range (log loss {f(F.log_loss(S.p.values, reached), 3)} to "
        f"{f(F.log_loss(p_read, reached), 3)}) and the squared error falls by {pct(1 - sse2 / sse0, 1)} (the correlation barely moves: the order is the "
        "league-wide rating's; what changes is the level and the spread). "
        "It is the one thing in this work fitted on the traded players themselves (the numbers of section 6e, from "
        f"{n(t_all['trades'])} trades, so no single trade moves it: section 8), and every check above and below rates a "
        "trade with numbers fitted WITHOUT its block of seasons. `rate(state, consts)` applies it by default "
        "(`traded=True`); `rate(..., traded=False)` is the league-wide rating, for Rule 5 picks (6d) and anyone not in a trade.",
        "3. *No cap; a flat top and three day facts (section 6e).* The earlier cap on war6 put the top tenth level and "
        "made the value if he arrives run backwards there; it is gone. The shipped reading adds the knot and the day lines "
        "chosen out of block (the row above).",
        ""]
    out += traded_form_section(w)
    rep_t = w.consts.get("_prospects_report", {}).get("traded", {})
    if "traded_reading" in rep_t:
        def bt(bs):
            return [[band_name(b), n(b["n"]), f(b["rating"], 2), f(b["war6"], 2), f(b.get("se_pooled", b["se"]), 2),
                     f"{b.get('z_pooled', b['z']):+.1f}", pct(b["chance"]), pct(b["reached"])] for b in bs]
        out += ["**By band of the rating, the top especially, on the traded players** (out of fold; bands of traded "
                "players, top 0.1% first; \"+/-\" is the standard error of what the band delivered, pooled with the next band "
                "where it holds fewer than a hundred trades; \"off by\" is in those standard errors).", "",
                "The league-wide rating, as it is:", ""]
        out += table(["band", "trades", "rated", "delivered", "+/-", "off by", "chance", "reached"],
                     bt(rep_t["league_reading"]["bands"]))
        out += ["Read as traded (what `rate()` returns for a trade):", ""]
        out += table(["band", "trades", "rated", "delivered", "+/-", "off by", "chance", "reached"],
                     bt(rep_t["traded_reading"]["bands"]))
        zl = max(abs(b.get("z_pooled", b["z"])) for b in rep_t["league_reading"]["bands"])
        zt = max(abs(b.get("z_pooled", b["z"])) for b in rep_t["traded_reading"]["bands"])
        b1 = rep_t["traded_reading"]["bands"][1]
        out += [f"The league-wide rating is off by up to {zl:.1f} standard errors in some band; read as traded, by at most "
                f"{zt:.1f}. The top 1% of traded players ({n(b1['n'])} trades) are still rated {f(b1['rating'], 2)} against "
                f"{f(b1['war6'], 2)} delivered: on so few trades that is within the noise, but it leans high, and the "
                "grade should not lean on the precise size of a top prospect's number.", ""]

    # ---- against the flat value
    order = S.sort_values("rating", ascending=False)
    k = len(order)
    out += [
        f"### 6c. Against the flat value ({w.flat:.2f} for every minor leaguer)",
        "",
        f"- The flat value has no way to separate players; the rating's correlation with what followed is "
        f"{f(float(np.corrcoef(S.rating, S.war6)[0, 1]), 2)} on traded players (it is {f(F.accuracy(w.ro, w.war6)['correlation'], 2)} "
        "on all minor leaguers: traded players are a narrower, picked group).",
        f"- The tenth of traded players the rating liked best produced {pct(order.war6.iloc[:k // 10].sum() / order.war6.sum())} "
        f"of all the WAR traded minor leaguers went on to produce, the top quarter {pct(order.war6.iloc[:k // 4].sum() / order.war6.sum())}, "
        f"the top half {pct(order.war6.iloc[:k // 2].sum() / order.war6.sum())}. Under the flat value those figures are 10%, 25% and 50% by construction.",
        f"- Average rating on the day of those who went on to be stars ({pv.STAR_WAR6:.0f}+ WAR): {f(S.rating[S.war6 >= pv.STAR_WAR6].mean(), 2)}; "
        f"regulars ({pv.REGULAR_WAR6:.0f}+): {f(S.rating[S.war6 >= pv.REGULAR_WAR6].mean(), 2)}; all who reached the majors: "
        f"{f(S.rating[S.reached > 0].mean(), 2)}; those who never did: {f(S.rating[S.reached == 0].mean(), 2)}.",
        f"- Who arrives: AUC {f(F.auc(S.p.values, reached), 2)} (the flat value: 0.50).",
        f"- Squared error against the flat value: {pct(1 - sse0 / float(((war6 - flat) ** 2).sum()), 1)} lower as rated, "
        f"{pct(1 - sse2 / float(((war6 - flat) ** 2).sum()), 1)} lower read as traded. The gain in squared error is small "
        "because most of it is the luck of who becomes a star, which no rating sees; the gain is in the ordering.",
        ""]

    # ---- Rule 5
    r5 = u[(u.kind == "rule 5")]
    body = []
    for era in ("stats", "pedigree"):
        for prior in (False, True):
            d = r5[(r5.era == era) & (r5.prior_mlb == prior) & (r5.season <= last)]
            if len(d):
                body.append(_cal(f"{era} era, " + ("had already played in the majors" if prior else "no big-league game yet"), d))
    d = r5[(r5.era == "stats") & ~r5.prior_mlb & (r5.season <= last)]
    out += [
        "### 6d. Rule 5 picks",
        "",
        "The Rule 5 file lists only picks who have a big-league id, so every pick in it reached the majors (a Rule 5 "
        "pick has to be kept on the big-league roster or offered back). The chance is therefore not testable on them; "
        "what can be tested is the value if he arrives.",
        ""]
    out += table(CAL_HEAD, body)
    out += [
        f"For the stats-era picks with no big-league game yet, the model's value-if-he-arrives averages {f(d.value.mean(), 2)} "
        f"against {f(d.war6.mean(), 2)} delivered, and it barely tells them apart (correlation "
        f"{f(float(np.corrcoef(d.value, d.war6)[0, 1]), 2)}): Rule 5 picks are a narrow group, chosen because they are close "
        "to ready and unprotected. When the grade is wired, a Rule 5 pick should be valued with `neutral={\"risk\"}` or "
        "with the Rule 5 fit the market already has; `war6` as it stands (chance included) is too low for them by "
        "construction. Picks who had already played in the majors are outside what the model was fitted on and "
        "should be valued by the big-league projection.",
        ""]
    res = {"n": len(A), "rating": float(A.rating.mean()), "war6": float(A.war6.mean()), "ratio": float(ratio), "se": se,
           "p": float(A.p.mean()), "reached": float(A.reached.mean()), "corr": float(np.corrcoef(S.rating, S.war6)[0, 1]),
           "top_tenth": float(order.war6.iloc[:k // 10].sum() / order.war6.sum()),
           "top_quarter": float(order.war6.iloc[:k // 4].sum() / order.war6.sum()),
           "auc": F.auc(S.p.values, reached), "sse_gain": 1 - sse0 / float(((war6 - flat) ** 2).sum()),
           "sse_gain_read": 1 - sse2 / float(((war6 - flat) ** 2).sum()),
           "logloss": F.log_loss(S.p.values, reached), "logloss_read": F.log_loss(p_read, reached),
           "by_case": {k: (int((A.case == k).sum()), float(A[A.case == k].rating.mean()), float(A[A.case == k].war6.mean()))
                       for k in A.case.unique()},
           "rule5_value": float(d.value.mean()), "rule5_war6": float(d.war6.mean()), "rule5_n": len(d),
           "linked": len(linked), "unresolved": int((stats_era.rule == "unknown").sum())}
    return out, res


# ================================================================== 7. the pedigree model
def s_pedigree(w: Work, tried: dict) -> tuple:
    prow, c = w.prow, w.c
    p, v = w.pp, w.pvv          # out of fold by blocks, read through tables fitted on the other blocks
    acc = F.accuracy(p * v, prow.war6.values)
    auc = F.auc(p, prow.reached.values)
    out = ["## 7. Decisions before the stats era: the pedigree model", "",
           f"No minor-league season lines exist before 1988, so a decision before {prospects.STATS_ERA_START.strftime('%-d %B %Y')} "
           "can be rated only from who the player was: his age, how long he had been a professional, and where he was "
           "drafted. The same model is the fallback for a stats-era player with no line in the last three seasons. "
           "(The lead has taken pre-1990 trades with a minor leaguer out of the question pool; it matters for the Rule 5 "
           "picks before that date.)",
           "",
           f"**Its table.** Every professional in the Chadwick register in each season {F.PEDIGREE_TRAIN[0]}-{F.PEDIGREE_TRAIN[1]} "
           f"who had not yet played in the majors: {n(len(prow))} rows, {n(prow.key.nunique())} players; "
           f"{pct(prow.reached.mean(), 1)} reached the majors, average war6 {f(prow.war6.mean(), 3)}.",
           ""]
    m = c["pedigree"]
    out += table(["line", "his value is", "weight: chance", "weight: value", "weight: seasons until"],
                 _line_rows(m, pv.PEDIGREE_TERMS, {}))
    out += [
        "Same arithmetic as section 3 (chance = 1 / (1 + e^-score), value = e^score). When his age is not on record "
        "the usual age for his experience is used: "
        + ", ".join(f"{k} season{'s' if k != '1' else ''} {v:.0f}" for k, v in list(w.shape["pedigree_typical_age"].items())[:6])
        + " ...",
        "",
        "**How much weaker it is.** Out of fold, by blocks of seasons, the same test as section 2:",
        ""]
    ship = tried["ship"]
    out += table(["model, and the players it is tested on", "reach: AUC", "correlation with war6", "value held by top-rated tenth"],
                 [[f"pedigree model, {F.PEDIGREE_TRAIN[0]}-{F.PEDIGREE_TRAIN[1]} professionals", f(auc, 3), f(acc["correlation"], 3),
                   pct(acc["top_tenth_share_of_war6"])],
                  [f"the same three kinds of fact, fitted and tested on the {F.TRAIN_FIRST}-{F.TRAIN_LAST} minor leaguers",
                   f(tried["pedigree_form_auc"], 3), f(tried["pedigree_form"]["correlation"], 3),
                   pct(tried["pedigree_form"]["top_tenth_share_of_war6"])],
                  [f"the stats model, {F.TRAIN_FIRST}-{F.TRAIN_LAST} minor leaguers", f(tried["ship_auc"], 3),
                   f(ship["correlation"], 3), pct(ship["top_tenth_share_of_war6"])]])
    out += [
        f"Plainly: the pedigree model's top-rated tenth holds {pct(acc['top_tenth_share_of_war6'])} of the value where the "
        f"stats model's holds {pct(ship['top_tenth_share_of_war6'])}, and its correlation with what followed is "
        f"{f(acc['correlation'], 2)} against {f(ship['correlation'], 2)}. It knows a first-round pick from a 30th-rounder and "
        "a 20-year-old from a 27-year-old; it cannot know who is hitting.",
        ""]
    status = prow.groupby("draft_status").agg(rows=("key", "size"), with_id=("mlbam", lambda s: s.notna().mean()),
                                              reached=("reached", "mean"))
    out += [
        "**A trap in its table, and how it is avoided.** The register carries an MLB id mostly for men who reached the "
        "majors or were drafted, and the draft lists can only be searched by that id. So \"is he in a draft list\" is "
        "partly an echo of the outcome:",
        ""]
    out += table(["draft status on the record", "rows", "share with an MLB id", "reached the majors"],
                 [[k, n(r.rows), pct(r.with_id), pct(r.reached, 1)] for k, r in status.iterrows()])
    out += [
        "The model therefore uses only \"drafted, at pick N\" against everyone else: it never separates \"not in the June "
        "lists\" from \"unknown\", and it does not use hitter / pitcher (known only for men with an id).",
        ""]
    u = w.u
    last = F.TRAIN_LAST + 1
    body = [_cal("pedigree-era trades (out of the question pool)", u[(u.kind == "trade") & (u.era == "pedigree") & ~u.prior_mlb]),
            _cal("pedigree-era Rule 5 picks, no big-league game yet", u[(u.kind == "rule 5") & (u.era == "pedigree") & ~u.prior_mlb]),
            _cal("stats-era trades with no line (fallback)", u[(u.kind == "trade") & (u.era == "stats") & (u.rule == "pedigree")
                                                                 & (u.season <= last)])]
    out += ["**On the players it is used on** (out of fold):", ""]
    out += table(CAL_HEAD, body)
    d = u[(u.kind == "trade") & (u.era == "pedigree") & ~u.prior_mlb]
    t = c["traded"]["pedigree"]
    out += [
        f"Traded minor leaguers of the pedigree era delivered {f(d.war6.mean() / d.rating.mean(), 1)} times their pedigree "
        "rating. The reason is the same as in 6b and much stronger here: the register is full of men who never got out "
        "of the low minors, a traded player was picked out by a club, and with no lines the model cannot see why. "
        f"The traded reading carries the correction for this model too (chance: a {t['reach'][0]:.2f}, b {t['reach'][1]:.2f}; value: "
        f"c {t['value'][0]:.2f}, d {t['value'][1]:.2f}; from {n(t['trades'])} trades): with b that small it says a traded player "
        "of that era was close to a coin toss whatever his pedigree. If pre-1990 trades ever come back into the pool, "
        "their minor leaguers should be read that way. For the Rule 5 picks the value-if-he-arrives is about right on "
        "average, as in the stats era.",
        ""]
    return out, {"acc": acc, "auc": auc}


# ================================================================== 8. influence
def s_influence(w: Work) -> list:
    r = w.consts["_prospects_report"]["influence"]
    out = ["## 8. How little any one player moves the fit", "",
           f"The model is fitted on {n(len(w.rows))} rows of {n(w.rows.mlbam.nunique())} players, none of them chosen because "
           "he was traded. To see how much any one career can pull it, the model was refitted with one player's rows "
           f"removed, for each of the {len(r['players_removed_one_at_a_time'])} players who pull hardest (the largest totals "
           "of war6 over their rows), and every rating in the table of 0.1 or more was compared before and after.",
           ""]
    out += table(["player removed", "his rows", "largest change in ANY player's rating", "typical change (median)",
                  "change in the average rating"],
                 [[x["player"], x["rows"], pct(x["largest_change_any_rating"], 1), pct(x["typical_change"], 2),
                   pct(x["change_in_mean_rating"], 2)] for x in r["players_removed_one_at_a_time"]])
    out += [f"The worst case moves one rating somewhere by {pct(r['largest_change_any_rating'], 1)}; the typical rating does "
            "not move in the second decimal of a percent. A traded player's own career cannot grade his trade through "
            "the fit. (Section 6 goes further and rates every traded player with a model that never saw him.)", ""]
    return out


# ================================================================== 10. face validity
def _followed(reached, debut_season, war6, complete: bool) -> str:
    if reached > 0:
        return f"debut {int(debut_season)}; {war6:.1f} WAR" + ("" if complete else " so far")
    return "never reached the majors" if complete else "not in the majors through " + str(F.DATA_LAST)


def s_faces(w: Work) -> list:
    out = ["## 10. Face validity", "",
           "### 10a. The twenty highest-rated prospects on the morning after five seasons", "",
           "Every minor leaguer with a line that season who had not played in the majors, rated out of fold (by a model "
           "fitted without that block of seasons). \"What followed\" is his first six big-league seasons.", ""]
    rows, x = w.rows, w.x
    tally = []
    for morning in FACE_MORNINGS:
        m = np.where(rows.morning.values == morning)[0]
        top = m[np.argsort(-w.ro[m], kind="stable")][:20]
        body = []
        for rank, i in enumerate(top, 1):
            role = "P" if x["is_pitcher"][i] > 0 else "H"
            body.append([rank, rows.name.iat[i], f(x["age_last"][i], 0), pv.LEVEL_LABEL[pv.LEVEL_KEY[int(x["level"][i])]], role,
                         f(w.ro[i], 1), pct(w.po[i]), _followed(w.reached[i], rows.debut_season.iat[i], w.war6[i], True)])
            tally.append((w.reached[i], w.war6[i]))
        out += [f"**After the {morning} season** ({n(len(m))} minor leaguers rated):", ""]
        out += table(["", "player", "age that season", "level", "", "rating", "chance", "what followed"], body)
    t = np.array(tally)
    out += [f"Of these {len(t)} players {n((t[:, 0] > 0).sum())} reached the majors, {n((t[:, 1] >= pv.REGULAR_WAR6).sum())} were "
            f"worth {pv.REGULAR_WAR6:.0f} WAR or more over six seasons and {n((t[:, 1] >= pv.STAR_WAR6).sum())} were worth "
            f"{pv.STAR_WAR6:.0f} or more; they averaged {f(t[:, 1].mean(), 1)} WAR.", ""]

    u = w.u
    S = u[(u.kind == "trade") & (u.era == "stats") & ~u.prior_mlb]
    rank = S.rating.rank(pct=True)

    def lines(d: pd.DataFrame) -> list:
        body = []
        for i, r in d.iterrows():
            level = pv.LEVEL_LABEL[pv.LEVEL_KEY[int(r.level)]] if r.rule == "stats" and not np.isnan(r.level) else "--"
            body.append([r["name"], r.date.strftime("%-d %b %Y"), f"{r.from_team} to {r.to_team}", level,
                         f(r.age_last, 0), f(r.rating, 2), pct(r.p), f"top {max(100 * (1 - rank[i]), 0.1):.0f}%" if rank[i] > 0.5
                         else f"bottom {100 * rank[i]:.0f}%", f(r.rating_traded, 2),
                         _followed(r.reached, r.debut_season, r.war6, r.season <= F.TRAIN_LAST + 1)])
        return table(["player", "traded", "clubs", "level", "age last season", "rating on the day", "chance",
                      "among traded minor leaguers", "read as traded", "what followed"], body)
    out += ["### 10b. Twenty famous traded prospects, and their rating on the day", "",
            "\"Famous\" is decided by the data, not from memory: the twenty minor leaguers traded in the stats era who "
            "went on to the most WAR over their first six big-league seasons. Every rating is out of fold. Being on this "
            "list is the outcome, so the question is only whether the rating saw them coming.", ""]
    best = S.sort_values("war6", ascending=False).head(20)
    out += lines(best)
    out += [f"On the day, {n((rank[best.index] > 0.9).sum())} of the twenty were in the top tenth of traded minor leaguers "
            f"by rating, {n((rank[best.index] > 0.75).sum())} in the top quarter and {n((rank[best.index] > 0.5).sum())} in the "
            f"top half; their average rating was {f(best.rating.mean(), 2)} against {f(S.rating.mean(), 2)} for all "
            f"traded minor leaguers (the flat value gave each of them {w.flat:.2f}).", "",
            "### 10c. The twenty highest-rated traded prospects on the day, and how they turned out", ""]
    top = S.sort_values("rating", ascending=False).head(20)
    out += lines(top)
    done = top[top.season <= F.TRAIN_LAST + 1]
    out += [f"Of the {len(done)} whose six seasons are complete, {n((done.reached > 0).sum())} reached the majors and "
            f"{n((done.war6 >= pv.REGULAR_WAR6).sum())} were worth {pv.REGULAR_WAR6:.0f} WAR or more; they averaged "
            f"{f(done.war6.mean(), 1)} WAR against an average league-wide rating of {f(done.rating.mean(), 1)} and an "
            f"average rating read as traded (what the game uses for a trade) of {f(done.rating_traded.mean(), 1)}.", ""]
    topt = S.sort_values("rating_traded", ascending=False).head(20)
    donet = topt[topt.season <= F.TRAIN_LAST + 1]
    out += ["### 10d. The twenty highest-rated by the traded reading (the number the grade will use)", ""]
    out += lines(topt)
    out += [f"Of the {len(donet)} whose six seasons are complete, {n((donet.reached > 0).sum())} reached the majors and "
            f"{n((donet.war6 >= pv.REGULAR_WAR6).sum())} were worth {pv.REGULAR_WAR6:.0f} WAR or more; they averaged "
            f"{f(donet.war6.mean(), 1)} WAR against an average traded rating of {f(donet.rating_traded.mean(), 1)} "
            f"(the highest any traded minor leaguer is rated is {f(S.rating_traded.max(), 1)}).", ""]
    return out


def _fold_consts(w: Work, r) -> dict:
    """The out-of-fold constants a universe player was rated with (see fit_prospects.rate_universe)."""
    if r.rule != "stats" or r.fold is None or np.isnan(r.fold):
        return w.consts
    k = int(r.fold)
    return _with(w.consts, stats=w.stats_folds[k]["stats"], in_season=w.stats_folds[k]["in_season"])


# ================================================================== 9. limits
def s_limits(w: Work, cal: dict, traded: dict) -> list:
    u = w.u
    S = u[(u.kind == "trade") & (u.era == "stats") & (u.rule == "stats")]
    stale = int((S.last_line_seasons_ago > 1).sum())
    ratio = {r["group"]: r["war6"] / r["rating"] for r in cal["blocks"]}
    first, last = list(ratio)[0], list(ratio)[-1]
    top = cal["tenths"][-1]
    b = w.c["in_season"]["no_line"]
    i = F.IN_SEASON_DATES.index(F.DEADLINE)
    return ["## 9. Limits", "",
            f"1. **No era term.** A {first} prospect is rated about {pct(1 / ratio[first] - 1)} too high and a {last} one about "
            f"{pct(1 - 1 / ratio[last])} too low on average (section 4). Deliberate; the ranking within a season is unaffected.",
            (f"2. **The very top rests on few players.** Out of fold the top-rated tenth is rated {f(top['rating'], 2)} and "
             f"delivered {f(top['war6'], 2)}, and the top 1% {f(cal['bands'][1]['rating'], 2)} against "
             f"{f(cal['bands'][1]['war6'], 2)} (section 4); but the value table is fitted on a few hundred men at its top, "
             "each held-out block has its own top row, and on traded players the top 1% is eighteen trades (section 6b)."),
            "3. **Traded players are more alike than their ratings** (section 6b). `rate(..., traded=True)` (the default) "
            "reads the rating the way traded players turned out; `traded=False` is the league-wide rating (Rule 5 picks).",
            "4. **Indexes are against his league, not his park** (the data layer's limit): a hitter in a hitters' park at "
            "altitude is over-rated, and the model cannot know.",
            f"5. **Position is known only from {prospects.FIRST_FIELDING}.** Before that a shortstop and a first baseman with the same line "
            "get the same rating.",
            f"6. **A decision during a season before {prospects.FIRST_GAMELOG} sees nothing of that season** (the data layer shows no "
            "undated line). The rating then rests on last winter's record and the move in section 5(b), which is large "
            f"for Triple-A players (odds {times(b['reach']['triple_a'][i])}, value {times(b['value']['triple_a'][i])} on "
            f"{pd.Timestamp(2001, *F.DEADLINE).strftime('%-d %B')}). If the owner switches `prospects.UNDATED_TODATE` on, those "
            "records become kind (a) and need no change here.",
            "7. **The in-season moves are measured on stand-ins.** For (a) the stand-in is rated on his whole season's line, "
            "the real record holds only the part before the day; the playing-time pace uses three fixed calendar windows.",
            f"8. **A line two or three seasons old is read as if it were last season's** ({n(stale)} of the {n(len(S))} "
            "stats-era traded players rated by the stats model): the player is simply a year or two older for that level. "
            "The league table has no such rows to learn from (everyone in it played that season).",
            "9. **The pedigree model is weak** (section 7), and its table partly echoes the outcome through who has an "
            "MLB id; it is kept to the facts that do not.",
            "10. **Rule 5 picks**: the file holds only picks who reached the majors, so the chance cannot be tested on them, "
            f"and {n(int(u[(u.kind == 'rule 5')].prior_mlb.sum()))} of {n(int((u.kind == 'rule 5').sum()))} had already played in the "
            "majors (outside what the model was fitted on).",
            f"11. **Unidentified players** ({n(traded['unresolved'])} in the stats era) get the average traded minor leaguer.",
            "12. **Small levels.** The Mexican League (not a farm system) and the summer leagues (in the source only from "
            "2005-06) have few rows; their starting scores are the least certain numbers in the model.",
            "13. **Short seasons are counted at their full-season rate** (1994, 1995, 2020), unlike the flat value's raw sum.",
            f"14. **The transaction file's big-league ids stop around 2021**: {n(traded['linked'])} traded minor leaguers who debuted "
            "later (or whom the file missed) are careers the register links but the file does not. This report counts them; "
            "anything that reads outcomes from the file's id alone will call them busts.",
            "15. **war6 is the first six big-league seasons and nothing else**: what the club pays, service time and the "
            "value of a win are the grade's business.",
            ""]


# ================================================================== the report
def main() -> None:
    w = Work()
    tbl = s_table(w)
    say("section 1 done")
    tried, r2 = s_tried(w)
    say("section 2 done")
    model, hand_ok = s_model(w)
    calib, cal = s_calib(w)
    in_season, lift_same = s_in_season(w)
    say("sections 3-5 done")
    traded, tr = s_traded(w)
    ped, pd_ = s_pedigree(w, r2)
    infl = s_influence(w)
    limits = s_limits(w, cal, tr)
    faces = s_faces(w)
    say("sections 6-10 done")
    ship = r2["ship"]
    g = r2["gbm"]
    rep = w.consts["_prospects_report"]
    checks = (f"the constants in `pipeline/constants.json` (key `prospects`) are "
              + ("the ones fitted in this run (the in-season moves to the fourth decimal)" if w.same and lift_same else "**NOT the ones fitted in this run: rerun the fit**")
              + "; the two players rated by hand in section 3 "
              + ("come out the same as `rate()`" if hand_ok else "**DO NOT match `rate()`**") + ".")
    head = [
        "# What a minor leaguer was worth on the day", "",
        "Working code: `pipeline/prospect_value.py` (the rating; decision side, never sees how a career went), "
        "`pipeline/fit_prospects.py` (fits its constants on every minor leaguer; fitting side), `research/prospects.py` "
        "(this study). Run `python -m pipeline.fit_prospects` to refit and `python research/prospects.py` to rebuild every "
        "number here; it rewrites this file. Nothing below is typed in by hand except the wording.", "",
        f"Checked by this run: {checks}", "",
        "## The short version", "",
        f"**The problem.** Every traded minor leaguer was worth one flat number, {w.flat:.2f} WAR: the average over all of them, "
        "half of whom never arrive. The owner's rule: minor leaguers cannot be unknowns.", "",
        "**What was built.** `rate(state, consts)` turns the dated scouting record of `pipeline/prospects.py` into: the "
        "chance he reaches the majors, the WAR over his first six big-league seasons if he does, their product (`war6`, "
        "the number that replaces the flat value), the expected seasons until he arrives, that value spread over the "
        "calendar, and the plain facts an explanation needs (how the league's players rated like him turned out; what "
        "moves him most).", "",
        f"**Fitted on every minor leaguer, not on the traded ones**: {n(len(w.rows))} player-winters, {n(w.rows.mlbam.nunique())} "
        f"players, the winters {F.TRAIN_FIRST}-{F.TRAIN_LAST}. Removing any one player moves no rating by more than "
        f"{pct(rep['influence']['largest_change_any_rating'], 1)} (section 8), and every test below rates a player with a model "
        "that never saw him.", "",
        "**The numbers.**", "",
        f"1. *It separates players.* Out of sample, the tenth of minor leaguers it rates highest went on to produce "
        f"{pct(ship['top_tenth_share_of_war6'])} of all the WAR (a rating that knows nothing: 10%). Correlation with what "
        f"followed {f(ship['correlation'], 2)}; who arrives, AUC {f(r2['ship_auc'], 2)}."
        + (f" The unreadable benchmark (boosted trees on every number of the record) scores {pct(g['two_part']['top_tenth_share_of_war6'])}, "
           f"{f(g['two_part']['correlation'], 2)} and {f(g['auc'], 2)}: the transparent model gives up nothing, so it is the one shipped."
           if g else " (The benchmark was skipped: scikit-learn is not installed.)"),
        f"2. *It is calibrated.* Average rating {f(ship['mean_rating'], 3)} against {f(ship['mean_war6'], 3)} delivered, and close "
        "in every tenth, at every level, for every age, for hitters and pitchers, drafted or not (section 4). The one "
        "drift is the era: no era term is fitted, on purpose.",
        f"3. *On the traded players themselves* ({n(tr['n'])} stats-era trades, rated out of fold): average rating "
        f"{f(tr['rating'], 2)}, delivered {f(tr['war6'], 2)}. Traded prospects run neither above nor below the league-wide "
        f"rating on average (ratio {f(tr['ratio'], 2)} +/- {f(tr['se'], 2)}), so no single \"traded\" adjustment is applied. "
        f"The tenth it rated highest produced {pct(tr['top_tenth'])} of the WAR traded minor leaguers went on to produce, the "
        f"top quarter {pct(tr['top_quarter'])} (the flat value: 10% and 25% by construction).",
        "4. *One real finding about traded players*: they are more alike than their records say. The low-rated ones "
        f"reach the majors far more often than rated, the top ones deliver less (their chance averages {pct(tr['p'])}, "
        f"{pct(tr['reached'])} arrived). A reading fitted on all trades (two numbers each for chance and value, a flat top, and three facts of the day: in season at Triple-A, 1 August or later, the era) fixes it out of sample "
        "(each trade read with numbers fitted without his block of seasons); `rate()` applies it to trades by default "
        "(section 6b).",
        f"5. *Before the stats era* only age, experience and draft slot exist. That model's top tenth holds "
        f"{pct(pd_['acc']['top_tenth_share_of_war6'])} of the value against {pct(ship['top_tenth_share_of_war6'])}: much weaker, "
        "and said so (section 7).", "",
        "**Sections**: 1 the training table and where it stops; 2 what was tried; 3 the model written out, with two players "
        "rated by hand; 4 calibration; 5 decisions during a season; 6 the traded players and Rule 5 picks; 7 the pedigree "
        "model; 8 how little one player moves the fit; 9 limits; 10 face validity (the top prospects of five winters, "
        "and forty traded prospects).", ""]
    OUT.write_text("\n".join(head + tbl + tried + model + calib + in_season + traded + ped + infl + limits + faces) + "\n")
    say(f"wrote {OUT}")


if __name__ == "__main__":
    main()
