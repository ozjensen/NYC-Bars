"""What a minor leaguer was worth on the day: the rating that replaces the flat "0.95 wins".

DECISION SIDE. This module reads a dated record (pipeline/prospects.py) and the fitted
constants, and nothing else: it never imports the modules that know how careers turned out.
The constants are fitted by pipeline/fit_prospects.py on EVERY minor leaguer (not on the
traded ones) and live in constants.json under "prospects".

    rate(state, consts, neutral=frozenset(), traded=True) -> ProspectValue

How a player is rated (the fitted numbers are written out in research/prospects.md)
-----------------------------------------------------------------------------------
Two questions, answered separately and multiplied:

    war6 = chance he reaches the majors  x  WAR over his first six big-league seasons if he does

Each is a score added up from the record, one line per fact, so a reader can do it by hand:

  * his level last season (the highest level where he really played), and how old he was for it
  * what he did there against his own league, the last three seasons weighted 1, 1/2, 1/4 and
    pulled toward the league average when the playing time is small (hitters: OPS, strikeouts,
    walks, home runs, steals; pitchers: runs allowed, strikeouts, walks)
  * how much he played, and for a pitcher how often he started
  * where he was drafted (it counts for less every year since the draft), high school or not
  * seasons as a professional; whether he split the season between levels
  * which hand he bats and throws with; and, where games by position are on record (2005 on),
    catcher / infield / outfield, shortstop and centre field

The chance uses a logistic curve, the value an exponential one, so every line multiplies:
"a year younger than usual for the level is worth x 1.6" is a statement the report can make.

Those two curves are RAW SCORES, and two more steps turn them into the rating:

  the tables   Multiplying a dozen lines runs away at the top (the raw value of the best
               records reaches 25 WAR and more; the men it was given to delivered 16). So each
               raw score is read through a short fitted table, raw chance -> chance and raw
               value -> value, measured on players the curves had never seen, straight lines
               between the rows. The value table ENDS at what its best band really delivered:
               nobody is rated above that (consts["prospects"]["calibration"]).
  traded       The players the game asks about were all picked out by two clubs, which the
               record cannot see. Measured on every such trade at once, the league-wide rating
               is too spread out for them: the low-rated ones reach the majors far more often
               than their records say, and the very best deliver no more than the best tenth
               does. traded=True (the default: the game's minor leaguers are in trades) reads
               the rating that way: two numbers for the chance, two for the value, and a cap
               on the rating itself, war6 (consts["prospects"]["traded"]). traded=False is the league-wide rating: use it
               for a Rule 5 pick, and for anyone who is not in a trade.

Three cases beside the main one:

  in season   Two kinds of record, by the date alone (prospects.FIRST_GAMELOG).
              With this season's games on record (2005 on): the record is folded the way
              prospects.fold_current() says (this season to date becomes "last season", its
              playing time scaled up to a full season's pace) and rated; then the rating is
              moved by a fitted amount for his level and the day of the year, because a man
              still in the minors that day may yet come up THIS season, which an end-of-season
              rating never sees.
              Without them (before 2005, or no games yet): he is rated on his record through
              last season, and the rating is moved the other way by a fitted amount: the men
              rated like him last winter who have already come up are no longer among those
              he stands for.
  no lines    Decisions before the stats era, and anyone with no line in the last three
              seasons: the "pedigree" model, from age, seasons as a professional and draft
              slot only. Much weaker; the report says how much.
  unknown     A name that could not be identified: the average traded minor leaguer.

What the grade may switch off (neutral):
  "age"    rate him as if he were the usual age for his level (pedigree: for his experience)
  "risk"   rate him as if he were certain to arrive: war6 becomes war6_if_reached
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass

import numpy as np

from . import prospects

# ------------------------------------------------------------------ design choices (one place)
LEVEL_KEY = {-1: "mexican", 0: "foreign_rookie", 1: "rookie", 2: "short_a", 3: "single_a", 4: "high_a",
             5: "double_a", 6: "triple_a"}
LEVEL_LABEL = {"mexican": "Mexican League", "foreign_rookie": "Foreign rookie (summer leagues)", "rookie": "Rookie",
               "short_a": "Short-season A", "single_a": "Single-A", "high_a": "High-A", "double_a": "Double-A",
               "triple_a": "Triple-A"}
SHAPE = {
    "decay": 0.5,            # a season further back counts half as much
    "ballast": {             # playing time of league-average performance mixed in (regression to the mean)
        "ops": 300.0, "k": 100.0, "bb": 150.0,           # plate appearances
        "runs": 450.0, "so": 150.0, "walks": 200.0,      # outs (150, 50 and 67 innings)
    },
    "rate_ballast": 100.0,   # plate appearances added before a home-run or stolen-base rate is taken
    "pick_ref": 300.0,       # draft slots are measured as log(pick / 300)
    "fade_years": 6.0,       # a draft slot counts in full the first winter and not at all after seven
    "age_clip": [-5.0, 8.0],     # years younger / older than usual for the level that are counted
    "pro_clip": [1.0, 10.0], "pro_ref": 3.0,
    "pt_ref": 300.0, "pt_cap": {"hitter": 650.0, "pitcher": 600.0},      # PA; outs
    "run_ratio_cap": 9.99,
    "pedigree_age_knot": 22.0, "pedigree_age_clip": [16.0, 34.0], "pedigree_pro_clip": [1.0, 12.0],
}
"""Shapes that are chosen, not fitted (checked in research/prospects.md: the fit barely moves
when they are varied). fit_prospects writes them into constants.json so rate() reads one place."""

FULL_SEASON = ((4, 6), (9, 4))        # Triple-A to Single-A play from about 6 April to 4 September
SHORT_SEASON = ((6, 19), (9, 3))      # short-season A and Rookie leagues: about 19 June to 3 September
FOREIGN_SEASON = ((6, 2), (8, 25))    # the Dominican and Venezuelan summer leagues: about 2 June to 25 August
MIN_PACE = 0.15
"""How much of a minor-league season lies behind a man on a day. Used for one thing: to scale
the playing time of a this-season-to-date line up to a full season's pace. The three windows
are the typical first and last regular-season game at each level in the dated games of
2005-2019 (research/prospects.md prints the measurement beside them)."""

REGULAR_WAR6 = 6.0
STAR_WAR6 = 15.0
"""What "became a regular" and "became a star" mean in `comps`: at least 6 (a win a season) and
at least 15 (two and a half a season) WAR over his first six big-league seasons."""

SPREAD = 12                            # by_year covers the decision season and the eleven after it
NEUTRALS = ("age", "risk")
PEDIGREE_INPUTS = ("age", "season_age", "is_pitcher", "bats_left", "bats_switch", "throws_left", "drafted",
                   "draft_pick", "draft_round", "draft_years_ago", "draft_age", "school_hs", "school_jc",
                   "school_4yr", "times_drafted", "pro_seasons")
"""The columns of prospects.features() that fit_prospects keeps in its pedigree table."""

HITTER_TERMS = ("age", "drafted", "pick", "high_school", "pro_seasons", "split_levels", "playing_time",
                "ops", "strikeouts", "walks", "home_runs", "steals", "catcher", "outfield", "bats_left",
                "bats_switch", "shortstop", "centre_field")
PITCHER_TERMS = ("age", "drafted", "pick", "high_school", "pro_seasons", "split_levels", "playing_time",
                 "runs", "strikeouts", "walks", "starter", "throws_left")
PEDIGREE_TERMS = ("const", "age_young", "age_old", "pro_seasons", "drafted", "pick", "high_school")
GROUPS = {
    "age for his level": ("age",),
    "performance": ("ops", "strikeouts", "walks", "home_runs", "steals", "runs"),
    "draft pedigree": ("drafted", "pick", "high_school"),
    "playing time and role": ("playing_time", "starter", "split_levels"),
    "position": ("catcher", "outfield", "shortstop", "centre_field"),
    "experience": ("pro_seasons",),
}
"""The facts a rating is made of, grouped the way a scout would talk about them. `comps`
names the two or three groups that move this player furthest from the usual player at his level."""
PEDIGREE_GROUPS = {"age": ("age_young", "age_old"), "draft pedigree": ("drafted", "pick", "high_school"),
                   "experience": ("pro_seasons",)}


@dataclass(frozen=True)
class ProspectValue:
    war6: float               # expected WAR over his first six big-league seasons (zero if he never arrives)
    p_reach: float            # chance he reaches the majors
    war6_if_reached: float    # war6 = p_reach x war6_if_reached
    years_to: float           # expected seasons from the decision season to his debut season (0 = that season)
    by_year: tuple            # war6 spread over the decision season and the eleven after it (adds up to war6)
    model: str                # "stats" | "pedigree"
    comps: dict               # the plain facts an explanation needs (see rate())
    typical_war6: float = 0.0  # the same rating for the usual player of his kind (his role and level; pedigree
    #                            model: the usual professional): what he would be worth with nothing special about him


# ================================================================== from a record to model inputs
def _arr(f, key: str) -> np.ndarray:
    return np.atleast_1d(np.asarray(f[key], dtype=float))


def _nz(x: np.ndarray, value: float = 0.0) -> np.ndarray:
    return np.where(np.isnan(x), value, x)


def season_share(date, level_rank) -> float:
    """Roughly how much of a minor-league season was behind a man on `date` (see FULL_SEASON).
    level_rank: prospects.LEVEL_RANK of his level (None for the Mexican League)."""
    window = FULL_SEASON
    if level_rank is not None and level_rank <= 2:
        window = FOREIGN_SEASON if level_rank == 0 else SHORT_SEASON
    (m0, d0), (m1, d1) = window
    start = date.replace(month=m0, day=d0)
    end = date.replace(month=m1, day=d1)
    return float(min(max((date - start).days / max((end - start).days, 1), MIN_PACE), 1.0))


def inputs(f, shape: dict, pace=None) -> dict:
    """Model inputs from prospects.features() values. `f` maps each feature name to a number
    or to an array (one entry per player), so the fit and a single rating run the same code.
    `pace`: for a this-season-to-date line, the share of a season it covers (see season_share).

    Returns arrays: has_line, level (-1 Mexican League, 0..6 the ladder), is_pitcher, age_last
    (his age on 30 June of the last completed season), last_ago, and every quantity the terms
    in terms() are built from."""
    n = len(_arr(f, "season_age"))
    pace = np.ones(n) if pace is None else np.atleast_1d(np.asarray(pace, dtype=float))
    played = [_nz(_arr(f, f"s{k}_played")) > 0 for k in (1, 2, 3)]
    out = {}
    # ---- his most recent season with a line, its level, and the season before that
    level = np.full(n, np.nan)
    ago = np.full(n, np.nan)
    for k in (2, 1, 0):
        level = np.where(played[k], _nz(_arr(f, f"s{k + 1}_top_rank"), -1.0), level)
        ago = np.where(played[k], k + 1.0, ago)
    out["has_line"] = ~np.isnan(level)
    out["level"], out["last_ago"] = level, ago

    def recent(stat: str, scale_to_date: bool = False) -> np.ndarray:
        x = np.zeros(n)
        for k in (2, 1, 0):
            v = _nz(_arr(f, f"s{k + 1}_{stat}"))
            if scale_to_date:
                v = np.where(_nz(_arr(f, f"s{k + 1}_to_date")) > 0, v / np.maximum(pace, MIN_PACE), v)
            x = np.where(played[k], v, x)
        return x

    # ---- performance against his league: the last three seasons, weighted and regressed
    weight = [shape["decay"] ** k for k in range(3)]

    def blend(stat: str, time: str, ballast: float, inverse: bool = False) -> np.ndarray:
        num, den = np.zeros(n), np.zeros(n)
        for k in range(3):
            x, t = _arr(f, f"s{k + 1}_{stat}"), _nz(_arr(f, f"s{k + 1}_{time}"))
            ok = played[k] & ~np.isnan(x) & (t > 0)
            if inverse:      # a run-prevention index (100 = average, more is better) -> runs relative to the league
                x = 100.0 / np.maximum(_nz(x, 100.0), 100.0 / shape["run_ratio_cap"])
            else:
                x = _nz(x, 100.0) / 100.0
            num += np.where(ok, weight[k] * t * x, 0.0)
            den += np.where(ok, weight[k] * t, 0.0)
        return (num + ballast) / (den + ballast)

    b = shape["ballast"]
    out["ops"] = blend("ops_index", "pa", b["ops"])
    out["k"] = blend("k_index", "pa", b["k"])
    out["bb"] = blend("bb_index", "pa", b["bb"])
    out["runs"] = blend("ra_index", "outs", b["runs"], inverse=True)
    out["so"] = blend("pk_index", "outs", b["so"])
    out["walks"] = blend("pbb_index", "outs", b["walks"])
    def rate_of(stat: str) -> np.ndarray:
        """Home runs or steals per 100 PA over the last three seasons (weighted 1, 1/2, 1/4 like the
        indexes), with rate_ballast plate appearances at the usual rate mixed in: a short line
        (a to-date line in April) is pulled to the usual rate, not to zero."""
        num, den = np.zeros(n), np.zeros(n)
        for k in range(3):
            c, t = _nz(_arr(f, f"s{k + 1}_{stat}")), _nz(_arr(f, f"s{k + 1}_pa"))
            ok = played[k] & (t > 0)
            num += np.where(ok, weight[k] * c, 0.0)
            den += np.where(ok, weight[k] * t, 0.0)
        rb, usual = shape["rate_ballast"], shape.get("rate_mean", {}).get(stat, 0.0)
        return 100.0 * (num + rb * usual) / (den + rb)

    out["hr_rate"], out["sb_rate"] = rate_of("hr"), rate_of("sb")
    out["pa"] = np.minimum(recent("pa", True), shape["pt_cap"]["hitter"])
    out["outs"] = np.minimum(recent("outs", True), shape["pt_cap"]["pitcher"])
    games = recent("pg")
    out["start_share"] = np.where(games > 0, recent("gs") / np.maximum(games, 1.0), 0.0)
    out["split_levels"] = (recent("levels") > 1).astype(float)
    out["is_pitcher"] = _arr(f, "is_pitcher")
    out.update(_pedigree_part(f, shape))
    # ---- position and hands
    out["catcher"], out["outfield"], infield = _nz(_arr(f, "grp_c")), _nz(_arr(f, "grp_of")), _nz(_arr(f, "grp_if"))
    exact = _nz(_arr(f, "pos_exact"))
    out["exact"], out["exact_if"], out["exact_of"] = exact, exact * infield, exact * out["outfield"]
    out["is_ss"], out["is_cf"] = _nz(_arr(f, "pos_ss")), _nz(_arr(f, "pos_cf"))
    out["bats_left"], out["bats_switch"] = _nz(_arr(f, "bats_left")), _nz(_arr(f, "bats_switch"))
    out["throws_left"] = _nz(_arr(f, "throws_left"))
    return out


def _pedigree_part(f, shape: dict) -> dict:
    """Age and draft pedigree: the inputs both models share."""
    out = {}
    age_last = _arr(f, "season_age") - 1.0
    out["age_last"] = np.where(np.isnan(age_last), np.floor(_arr(f, "age")), age_last)
    pick = _arr(f, "draft_pick")
    out["drafted"] = (~np.isnan(pick)).astype(float)
    out["log_pick"] = np.log(np.clip(_nz(pick, shape["pick_ref"]), 1.0, 1500.0) / shape["pick_ref"])
    years = _nz(_arr(f, "draft_years_ago"), 1.0)
    out["fade"] = np.clip(1.0 - (years - 1.0) / shape["fade_years"], 0.0, 1.0)
    out["high_school"] = _nz(_arr(f, "school_hs"))
    out["pro"] = _arr(f, "pro_seasons")
    return out


def pedigree_inputs(f, shape: dict) -> dict:
    """The inputs of the pedigree model alone (for a table that holds no season lines)."""
    return _pedigree_part(f, shape)


def typical_age(level: np.ndarray, shape: dict) -> np.ndarray:
    table = shape["typical_age"]
    return np.array([table.get(LEVEL_KEY.get(int(x)), np.nan) if not np.isnan(x) else np.nan for x in level])


def terms(x: dict, role: str, shape: dict) -> dict:
    """The lines of the stats model for hitters or pitchers: name -> value per player. The
    level lines are 0/1; every other line is zero for "the usual", in the units the report
    gives (a year of age, 10 index points, 100 plate appearances, ...)."""
    level = x["level"]
    t = {f"level:{key}": (level == code).astype(float) for code, key in LEVEL_KEY.items()}
    lo, hi = shape["age_clip"]
    t["age"] = np.clip(_nz(x["age_last"] - typical_age(level, shape)), lo, hi)
    t["drafted"] = x["drafted"]
    t["pick"] = x["drafted"] * x["log_pick"] * x["fade"]
    t["high_school"] = x["high_school"]
    lo, hi = shape["pro_clip"]
    t["pro_seasons"] = np.clip(_nz(x["pro"], shape["pro_ref"]), lo, hi) - shape["pro_ref"]
    t["split_levels"] = x["split_levels"]
    if role == "hitter":
        t["playing_time"] = (x["pa"] - shape["pt_ref"]) / 100.0
        t["ops"] = (x["ops"] - 1.0) * 10.0
        t["strikeouts"] = (x["k"] - 1.0) * 10.0
        t["walks"] = (x["bb"] - 1.0) * 10.0
        t["home_runs"] = x["hr_rate"]
        t["steals"] = x["sb_rate"]
        t["bats_left"], t["bats_switch"] = x["bats_left"], x["bats_switch"]
        # Position is on record only from games by position (2005 on). Each line is measured
        # against the mix of positions among the hitters whose position IS known, so it is zero
        # on average for them and zero for everyone else: it cannot stand in for the era.
        share = shape["position_share"]
        t["catcher"] = x["exact"] * (x["catcher"] - share["catcher"])
        t["outfield"] = x["exact"] * (x["outfield"] - share["outfield"])
        t["shortstop"] = x["exact_if"] * (x["is_ss"] - share["shortstop"])
        t["centre_field"] = x["exact_of"] * (x["is_cf"] - share["centre_field"])
    else:
        t["playing_time"] = (x["outs"] - shape["pt_ref"]) / 100.0
        t["runs"] = (x["runs"] - 1.0) * 10.0
        t["strikeouts"] = (x["so"] - 1.0) * 10.0
        t["walks"] = (x["walks"] - 1.0) * 10.0
        t["starter"] = x["start_share"]
        t["throws_left"] = x["throws_left"]
    return t


def pedigree_terms(x: dict, shape: dict) -> dict:
    """The lines of the pedigree model (age, experience, draft slot)."""
    lo, hi = shape["pedigree_age_clip"]
    knot = shape["pedigree_age_knot"]
    pro_lo, pro_hi = shape["pedigree_pro_clip"]
    pro = np.clip(_nz(x["pro"], shape["pro_ref"]), pro_lo, pro_hi)
    usual = np.array([shape["pedigree_typical_age"][str(int(p))] for p in pro])
    age = np.clip(np.where(np.isnan(x["age_last"]), usual, x["age_last"]), lo, hi)
    return {"const": np.ones(len(age)), "age_young": np.minimum(age, knot) - knot, "age_old": np.maximum(age, knot) - knot,
            "pro_seasons": pro - shape["pro_ref"], "drafted": x["drafted"], "pick": x["drafted"] * x["log_pick"] * x["fade"],
            "high_school": x["high_school"]}


def score(t: dict, coef: dict) -> np.ndarray:
    """Add a model up: the sum of coefficient x value over its lines."""
    total = 0.0
    for name, b in coef.items():
        total = total + b * t[name]
    return total


def _logistic(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))


def _exp(z):
    return np.exp(np.clip(z, -30.0, 30.0))


def predict(t: dict, model: dict) -> tuple:
    """(chance he reaches the majors, WAR over six seasons if he does, seasons until he does)
    from the lines of one model {"reach": {...}, "value": {...}, "years": {...}}."""
    return _logistic(score(t, model["reach"])), _exp(score(t, model["value"])), _exp(score(t, model["years"]))


def calibrate(p, value, cal: dict) -> tuple:
    """The two raw scores read through the fitted tables (one of consts["prospects"]["calibration"]):
    raw chance -> chance and raw value -> value, straight lines between the rows. The chance table
    runs from 0 to 1. The value table starts at 0 and STOPS at its last row: a raw value beyond
    it is read as that row, which is what the best band of players really delivered (the cap)."""
    ch, va = cal["chance"], cal["value"]
    return (np.interp(np.asarray(p, dtype=float), ch["raw"], ch["chance"]),
            np.interp(np.asarray(value, dtype=float), va["raw"], va["value"]))


DAY_TERMS = ("triple_a_in_season", "august_on", "era")
"""Facts of the decision day the traded reading uses beside the league-wide rating:
  triple_a_in_season  1 when the decision falls during a season and his level is Triple-A
  august_on           1 when the decision falls during a season, on 1 August or later
  era                 log of the new big leaguers per season over the ten seasons before the
                      decision season, against their average over the fitted seasons
                      (consts["prospects"]["era"]): how wide the door to the majors was, known
                      on the day."""


def era_index(season, table: dict | None) -> np.ndarray:
    """The `era` day fact for decision seasons (see DAY_TERMS). Seasons past the table use its
    last ten seasons; before it, its first ten."""
    season = np.atleast_1d(np.asarray(season, dtype=float))
    if not table:
        return np.zeros(len(season))
    first, debuts, trail = int(table["first"]), np.asarray(table["debuts"], dtype=float), int(table["trail"])
    out = np.empty(len(season))
    for i, s in enumerate(season):
        hi = int(np.clip(s - first, trail, len(debuts)))        # seasons before s: indexes [hi - trail, hi)
        out[i] = math.log(debuts[hi - trail:hi].mean() / table["ref"])
    if table.get("clip"):              # no extrapolation past the seasons the reading was fitted on
        out = np.clip(out, *table["clip"])
    return out


def day_facts(in_season, month, level, season, era_table: dict | None) -> dict:
    """The DAY_TERMS for arrays of decisions (level: prospects.LEVEL_RANK of his rated level,
    NaN when unknown)."""
    ins = np.atleast_1d(np.asarray(in_season, dtype=bool))
    level = np.atleast_1d(np.asarray(level, dtype=float))
    return {"triple_a_in_season": (ins & (np.nan_to_num(level, nan=-9.0) == 6)).astype(float),
            "august_on": (ins & (np.atleast_1d(np.asarray(month)) >= 8)).astype(float),
            "era": era_index(season, era_table)}


def read_traded(p, value, t: dict, z: dict | None = None) -> tuple:
    """A league-wide (chance, value) read as a TRADED minor leaguer's, with the numbers of one
    model in consts["prospects"]["traded"]:
        chance   score' = a + b x score + the day lines     (score = log of the odds; b below 1
                                                             pulls the chances together)
        value    log value' = c + d x log value + h x (log value - log knot, where above 0)
                              + the day lines
    The day lines ("reach_day", "value_day": coefficient per DAY_TERMS name) read `z`
    (day_facts); without z they count as zero. h bends the value line above the knot: the
    best league-wide values deliver less than a straight line says, but more is still more
    (d + h is never below 0, so the order of the value is kept and war6 = chance x value).
    Older constants carry a "cap" on chance' x value' instead; it is honoured when present."""
    p = np.clip(np.asarray(p, dtype=float), 1e-9, 1.0 - 1e-9)
    value = np.maximum(np.asarray(value, dtype=float), 1e-9)
    z = z or {}
    zr = sum((b * np.asarray(z.get(k, 0.0), dtype=float) for k, b in t.get("reach_day", {}).items()), 0.0)
    zv = sum((b * np.asarray(z.get(k, 0.0), dtype=float) for k, b in t.get("value_day", {}).items()), 0.0)
    p2 = _logistic(t["reach"][0] + t["reach"][1] * np.log(p / (1.0 - p)) + zr)
    lv = np.log(value)
    bend = t.get("bend") or {}
    above = np.maximum(lv - math.log(bend["knot"]), 0.0) * bend["slope"] if bend else 0.0
    v2 = _exp(t["value"][0] + t["value"][1] * lv + above + zv)
    if t.get("cap") is not None:
        v2 = np.minimum(v2, t["cap"] / p2)
    return p2, v2


def traded_reading_for(t: dict, season: int) -> dict:
    """The traded reading for a decision season: when the reading carries "blocks" (the same
    form fitted WITHOUT each block of decision seasons it was measured on), a decision inside a
    block gets that block's reading, so no trade's own outcome is part of the numbers that rate
    it; any other season gets the reading fitted on all."""
    for b in t.get("blocks", ()):
        if b["first"] <= season <= b["last"]:
            return b
    return t


def lift_in_season(p, value, years, level, table: dict, day_of_year: float, to_date: bool) -> tuple:
    """An end-of-season rating turned into an in-season one (see the module notes).

    table       consts["prospects"]["in_season"]: for each kind of record ("to_date": this
                season's line is on the record; "no_line": the record stops at last season) and
                each level group, the fitted move on the measured days of the year
    to_date     which kind this record is
    The chance and the value move by the amount for his level on that day (interpolated
    between the measured days); for a to-date record the seasons until he arrives are first
    counted from THIS season instead of the next."""
    part = table["to_date" if to_date else "no_line"]
    at = table["day_of_year"]
    key = [in_season_group(v) for v in np.atleast_1d(level)]

    def on_day(name: str) -> np.ndarray:
        return np.array([np.interp(day_of_year, at, part[name][k]) for k in key])

    p = np.clip(p, 1e-9, 1.0 - 1e-9)
    return (_logistic(np.log(p / (1.0 - p)) + on_day("reach")), value * np.exp(on_day("value")),
            (years + (1.0 if to_date else 0.0)) * np.exp(on_day("years")))


IN_SEASON_GROUP_NAMES = ("triple_a", "double_a", "high_a", "single_a_and_below")
IN_SEASON_GROUP_LABEL = {"triple_a": "Triple-A", "double_a": "Double-A", "high_a": "High-A",
                         "single_a_and_below": "Single-A or below"}


def in_season_group(level) -> str:
    if np.isnan(level) or level < 4:
        return "single_a_and_below"
    return LEVEL_KEY[int(level)]


def spread(war6: float, years: float, table: dict) -> tuple:
    """war6 spread over the decision season and the seasons after it, from the fitted table:
    for players expected to arrive after about so many seasons, the share of their six-season
    WAR that fell in each calendar season. Rows are interpolated on `years`."""
    at = np.asarray(table["years"], dtype=float)
    shares = np.asarray(table["shares"], dtype=float)
    k = int(np.clip(np.searchsorted(at, years) - 1, 0, len(at) - 2))
    w = float(np.clip((years - at[k]) / (at[k + 1] - at[k]), 0.0, 1.0))
    row = (1.0 - w) * shares[k] + w * shares[k + 1]
    return tuple(float(war6 * s) for s in row / row.sum())      # the stored shares are rounded: make them add up


def band(war6: float, table: dict) -> dict:
    """The fitted "players rated like him" row for a rating (see fit_prospects.fit_comps)."""
    k = int(np.clip(np.searchsorted(np.asarray(table["edges"]), war6, side="right") - 1, 0, len(table["rows"]) - 1))
    return table["rows"][k]


# ================================================================== the rating
NOT_PLAYED = "has not played yet"
PEDIGREE_WHY = {
    NOT_PLAYED: "he has not played a professional game yet",
    "first season under way": "his first professional season is under way and its games are not on record",
}


def as_rated(state: prospects.ProspectState) -> tuple:
    """(the record the rating reads, True when this season to date is part of it).

    A stats-era record that shows this season's games is folded the way prospects.fold_current()
    says, with one exception the data layer asks for: when the to-date line is marked partial
    (he also has games before the day for another club, so the line is only part of his
    season) it is left out and he is rated on his record through last season."""
    if state.era != "stats" or getattr(state, "todate_partial", False):
        return state, False
    cur = getattr(state, "current", None)
    if cur is not None and cur.total.pa < prospects.REAL_PA and cur.total.outs < prospects.REAL_OUTS:
        # Too little of this season yet (the data layer's own floor for real playing time: 50
        # plate appearances or 45 outs). Folding a handful of games in would make them "last
        # season", halve the weight of the real last season and add a year to his age for the
        # level; he is rated on his record through last season instead.
        return state, False
    folded = prospects.fold_current(state)
    return folded, folded is not state


def _one(f: dict) -> dict:
    return {k: np.array([v], dtype=float) for k, v in f.items()}


def _as_usual(t: dict, names, usual: dict) -> dict:
    alt = dict(t)
    for n in names:
        alt[n] = np.array([usual.get(n, 0.0)])
    return alt


def _movers(t: dict, finish, usual: dict, groups: dict, known) -> list:
    """How far each group of facts moves his rating from the usual player's (at his level):
    the rating as it is, over the rating with that group set to the usual values."""
    def war(tt):
        p, v, _ = finish(tt)
        return float(p[0] * v[0])
    base = war(t)
    out = []
    for label, names in groups.items():
        names = [n for n in names if n in t and n in known]
        if not names:
            continue
        ref = war(_as_usual(t, names, usual))
        times = base / ref if ref > 0 else 1.0
        out.append({"factor": label, "times": round(times, 2), "direction": "up" if times >= 1 else "down"})
    out.sort(key=lambda m: -abs(math.log(max(m["times"], 1e-6))))
    return out


def _result(p, value, years, model, comps, spread_table, neutral, typical=None) -> ProspectValue:
    p, value, years = float(min(max(p, 0.0), 1.0)), float(max(value, 0.0)), float(max(years, 0.0))
    if "risk" in neutral:
        p = 1.0
    war6 = p * value
    if typical is None:                       # nothing to compare him with: he is his own usual player
        usual = war6
    else:
        tp, tv = float(min(max(typical[0], 0.0), 1.0)), float(max(typical[1], 0.0))
        usual = (1.0 if "risk" in neutral else tp) * tv
        comps["typical"].update(war6=usual, p_reach=1.0 if "risk" in neutral else tp, war6_if_reached=tv)
    return ProspectValue(war6=war6, p_reach=p, war6_if_reached=value, years_to=years,
                         by_year=spread(war6, years, spread_table), model=model, comps=comps, typical_war6=usual)


TODATE_RAMP = (50.0, 250.0)
"""A this-season-to-date line enters the rating gradually: below 50 plate appearances (or the
same in outs: 45 outs = 50) it is left out; from there to 250 the rating moves in a straight
line (on the scale of the odds and of log value) from "record through last season" to "this
season to date folded in". A design choice, not fitted: it keeps a few games from swinging a
rating that the end-of-season model would read as a whole season."""


def todate_weight(state) -> float:
    """How much of the "this season to date" rating a record gets (see TODATE_RAMP)."""
    cur = getattr(state, "current", None)
    if state.era != "stats" or not state.resolved or cur is None or cur.games == 0 or getattr(state, "todate_partial", False):
        return 0.0
    pt = max(float(cur.total.pa), float(cur.total.outs) * prospects.REAL_PA / prospects.REAL_OUTS)
    lo, hi = TODATE_RAMP
    return float(min(max((pt - lo) / (hi - lo), 0.0), 1.0)) if pt >= lo else 0.0


def _blend(a: ProspectValue, b: ProspectValue, w: float, neutral) -> ProspectValue:
    """w of the to-date rating `a`, 1 - w of the through-last-season rating `b`."""
    def mix_p(x, y):
        if x >= 1.0 or y >= 1.0:
            return 1.0 if x >= 1.0 and y >= 1.0 else w * x + (1 - w) * y
        x, y = min(max(x, 1e-9), 1 - 1e-9), min(max(y, 1e-9), 1 - 1e-9)
        return float(_logistic(w * math.log(x / (1 - x)) + (1 - w) * math.log(y / (1 - y))))

    def mix_v(x, y):
        return float(math.exp(w * math.log(max(x, 1e-12)) + (1 - w) * math.log(max(y, 1e-12))))
    p = 1.0 if "risk" in neutral else mix_p(a.p_reach, b.p_reach)
    value = mix_v(a.war6_if_reached, b.war6_if_reached)
    war6 = p * value
    by = np.array(a.by_year) * w + np.array(b.by_year) * (1 - w)
    by = by * (war6 / by.sum()) if by.sum() > 0 else by
    comps = dict(a.comps)
    comps["basis"] = (f"{a.comps['basis']}, weighted {w:.0%} against his record through last season "
                      "(this season's line is still short)")
    comps["todate_weight"] = round(w, 3)
    ta, tb = a.comps.get("typical"), b.comps.get("typical")
    typical = mix_v(a.typical_war6, b.typical_war6)
    if ta and tb and "p_reach" in ta and "p_reach" in tb:
        tp = 1.0 if "risk" in neutral else mix_p(ta["p_reach"], tb["p_reach"])
        tv = mix_v(ta["war6_if_reached"], tb["war6_if_reached"])
        typical = tp * tv
        comps["typical"] = dict(ta, war6=typical, p_reach=tp, war6_if_reached=tv)
    return ProspectValue(war6=war6, p_reach=p, war6_if_reached=value, years_to=w * a.years_to + (1 - w) * b.years_to,
                         by_year=tuple(float(v) for v in by), model=a.model, comps=comps, typical_war6=typical)


def rate(state: prospects.ProspectState, consts: dict, neutral: frozenset = frozenset(),
         traded: bool = True) -> ProspectValue:
    """What this minor leaguer was worth on the morning of state.date, from his record alone.
    See _rate_one() for the arguments and the result; a short this-season-to-date line is
    phased in (TODATE_RAMP)."""
    w = todate_weight(state)
    if 0.0 < w < 1.0:
        a = _rate_one(state, consts, neutral, traded)
        b = _rate_one(dataclasses.replace(state, current=None), consts, neutral, traded)
        if a.model == b.model:
            return _blend(a, b, w, frozenset(neutral))
        return a
    return _rate_one(state, consts, neutral, traded)


def _rate_one(state: prospects.ProspectState, consts: dict, neutral: frozenset = frozenset(),
              traded: bool = True) -> ProspectValue:
    """What this minor leaguer was worth on the morning of state.date, from his record alone.

    consts    the whole constants dict (fit.load()); this reads consts["prospects"]
    neutral   any of "age" (as if he were the usual age for his level; pedigree model: for his
              experience) and "risk" (as if he were certain to arrive)
    traded    True (default): he is a minor leaguer in a trade, and the rating is read the way
              traded players have turned out (see the module notes). False: the league-wide
              rating, for a Rule 5 pick or anyone not in a trade.

    typical_war6 is the same rating for the usual player of his kind: every line of the model
    at its usual value for his role and level (pedigree model: for a professional), the same
    day of the year, the same reading, the same switches. It is what the grade can put in his
    place to ask "what if there were nothing special about this prospect".

    comps holds the plain facts for an explanation:
      rule         "stats" | "pedigree" | "unknown" (the average traded minor leaguer)
      basis        which rule rated him, in words
      reading      "traded" | "league"
      level, role  his level last season and hitter / pitcher (stats model)
      like_him     of the players rated like him (traded minor leaguers for the traded reading,
                   every minor leaguer for the league one): n, the range of ratings, and the
                   shares who reached the majors, became regulars (>= 6 WAR over the first six
                   seasons) and became stars (>= 15)
      movers       the groups of facts that move his rating furthest from the usual player's at
                   his level, largest first: factor, times (x 1.8 = up, x 0.6 = down), direction
      typical      the usual player of his kind: what, war6, p_reach, war6_if_reached
      in_season    True when the decision fell during a season (the in-season move was applied)
    """
    c = consts["prospects"]
    shape = c["shape"]
    neutral = frozenset(neutral)
    reading = "traded" if traded else "league"
    if not state.resolved:
        u = c["unknown"]
        comps = {"rule": "unknown", "basis": "not identified: the average traded minor leaguer", "reading": "traded",
                 "like_him": None, "movers": [], "typical": None, "in_season": False}
        return _result(u["p_reach"], u["war6_if_reached"], u["years_to"], "pedigree", comps, c["spread"]["morning"],
                       neutral)

    folded, is_folded = as_rated(state)
    kind = getattr(state, "record_kind", "")
    pace = None
    if is_folded:
        top = folded.lines[0].top_level
        pace = [season_share(state.date, prospects.LEVEL_RANK.get(top))]
    x = inputs(_one(prospects.features(folded)), shape, pace)
    if state.in_season and not is_folded and not np.isnan(x["pro"][0]):
        x["pro"] = x["pro"] - 1.0          # the season in progress is not yet a season behind him
    if kind == NOT_PLAYED and not x["pro"][0] >= 1.0:
        x["pro"] = np.ones(1)              # a complete record: his first professional season is still ahead

    if state.era == "stats" and x["has_line"][0] and not np.isnan(x["is_pitcher"][0]):
        rule, role = "stats", "pitcher" if x["is_pitcher"][0] > 0 else "hitter"
        model, cal = c["stats"][role], c["calibration"]["stats"]
        t = terms(x, role, shape)
        key = LEVEL_KEY[int(x["level"][0])]
        usual, groups = c["usual"][role].get(key, {}), GROUPS
        lines = [n for n in model["reach"] if not n.startswith("level:")]
        in_season, day = bool(state.in_season), float(state.date.dayofyear)
        table = c["spread"]["in_season"] if in_season and is_folded else c["spread"]["morning"]
        basis = "his minor-league record"
        if is_folded:
            basis += ", this season to date included"
        elif in_season:
            basis += " through last season (no dated games of this season on record)"
        what = f"the usual {role} at {LEVEL_LABEL[key]}"
    else:
        rule, role, key = "pedigree", None, None
        model, cal = c["pedigree"], c["calibration"]["pedigree"]
        t = pedigree_terms(x, shape)
        usual, groups = c["usual"]["pedigree"], PEDIGREE_GROUPS
        lines = [n for n in model["reach"] if n != "const"]
        in_season, day, table = False, 0.0, c["spread"]["morning"]
        why = "before minor-league season lines exist" if state.era != "stats" else PEDIGREE_WHY.get(
            kind, "no season line in the last three seasons")
        basis = f"age, experience and draft slot only ({why})"
        what = "the usual professional without a big-league game"
    if "age" in neutral:
        if rule == "stats":
            t["age"] = np.zeros(1)
        else:
            ua = shape["pedigree_typical_age"][str(int(t["pro_seasons"][0] + shape["pro_ref"]))]
            knot = shape["pedigree_age_knot"]
            t["age_young"], t["age_old"] = np.array([min(ua, knot) - knot]), np.array([max(ua, knot) - knot])

    def finish(tt: dict) -> tuple:
        """Lines of the model -> (chance, value if he arrives, seasons until he does): the raw
        scores, the tables, the in-season move, the traded reading."""
        p, value, years = predict(tt, model)
        p, value = calibrate(p, value, cal)
        if in_season:
            p, value, years = lift_in_season(p, value, years, x["level"], c["in_season"], day, is_folded)
            value = np.minimum(value, cal["value"]["cap"])
        if traded:
            p, value = read_traded(p, value, traded_reading_for(c["traded"][reader], int(state.season)), z)
        return p, value, years

    # The traded reading: the stats-era one for every stats-era decision (a stats-era man rated
    # on his pedigree included), the pre-1990 one only before the stats era.
    reader = "stats" if state.era == "stats" else "pedigree"
    z = day_facts(state.in_season, state.date.month, x["level"][0] if rule == "stats" else np.nan,
                  state.season, c.get("era"))
    p, value, years = finish(t)
    tp, tv, _ = finish(_as_usual(t, lines, usual))
    like = c["comps"]["traded"][rule] if traded else c["comps"][rule]
    comps = {"rule": rule, "basis": basis, "reading": reading, "like_him": band(float(p[0] * value[0]), like),
             "movers": _movers(t, finish, usual, groups, set(lines))[:3],
             "typical": {"what": what}, "in_season": in_season,
             "typical_traded": _typical_traded(c, in_season_group(x["level"][0]) if rule == "stats" else "pedigree",
                                               neutral)}
    if rule == "stats":
        comps.update(level=LEVEL_LABEL[key], role=role)
    return _result(p[0], value[0], years[0], rule, comps, table, neutral, (tp[0], tv[0]))


def _typical_traded(c: dict, group: str, neutral) -> dict | None:
    """The usual TRADED minor leaguer at his level (consts["prospects"]["traded_usual"]): the
    average of what rate() gives the stats-era traded minor leaguers of that level group (the
    pedigree model: all of its stats-era traded players). This, not typical_war6, is the
    yardstick for "what if there were nothing special about this prospect" in a trade:
    typical_war6 is the usual minor leaguer in the whole league, about a third of a traded one."""
    table = c.get("traded_usual")
    if not table:
        return None
    row = dict(table.get(group) or table["all"])
    if "risk" in neutral:
        row.update(p_reach=1.0, war6=row["war6_if_reached"])
    return row
