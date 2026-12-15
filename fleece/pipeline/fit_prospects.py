"""Fit the prospect rating on EVERY minor leaguer, and write it to constants.json.

  python -m pipeline.fit_prospects            fit and save (a few minutes the first time: it builds
                                              the two tables below and caches them under data/derived/)
  python -m pipeline.fit_prospects --rebuild  throw the cached tables away first

What this module is, and is not
-------------------------------
It is the FITTING side of pipeline/prospect_value.py. It may read how careers turned out
(that is what "fitted on league-wide history" means); pipeline/prospect_value.py, which the
grade calls, may not and does not import this module.

Two tables, both league-wide (never the traded players: a move's own future must not grade it):

  training_table()   one row per minor leaguer per "morning": 1 November after each season
                     1988-2019, for every player with a line that season who had not yet played
                     in the majors. The features are prospects.features(prospects.league_state())
                     - the same code that builds a traded player's record.
  pedigree_table()   the same for every professional in the Chadwick register in each season
                     1969-2013, with age and draft pedigree only (no season lines exist before
                     1988, so decisions before the stats era can use nothing else).

Outcome columns (the same definition as the flat value this rating replaces,
fit_market.fit_tokens: WAR over his first six big-league seasons, zero if he never arrived):

  reached    did he play in the majors after that morning (through DATA_LAST)
  war6       WAR over the first six seasons he played in the majors after it; 0 if never.
             A short season (1994, 1995, 2020) is counted at its full-season rate, as the
             projection, the Rule 5 fit and the backtest already do (projection.season_scale);
             war6_raw is the same sum with those seasons as played (what fit_tokens added up)
  years_to   seasons from the decision season to his debut season (0 = the very next season)
  w0..w11    war6 by calendar season, counted from the decision season (they add up to war6)
  n_after    how many seasons after the morning are in the data (the right-hand edge)
"""
from __future__ import annotations

import hashlib
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import fit, players, projection, prospects, sources
from . import prospect_value as pv

CACHE = sources.DERIVED / "prospect_model"
TABLE_VERSION = 3                       # bump when a table's columns or rules change
FULL_SEASON_WAR = True
"""Count a short season's WAR at its full-season rate (x 162 / games played). On the day nobody
could expect a 60-game season, and the rest of the grade (projection.py, realized.py) already
works in full-season wins. Set False for the raw sum that fit_market.fit_tokens used."""
FIRST_MORNING, LAST_MORNING = prospects.FIRST_STATS, prospects.LAST_STATS       # 1988 .. 2019
PEDIGREE_FIRST, PEDIGREE_LAST = 1969, 2013
DATA_LAST = fit.DATA_LAST               # last complete season in every source (2025)
SIX = 6                                 # "first six big-league seasons": as fit_market.fit_tokens
SPREAD = 12                             # calendar seasons after the morning that w0..w11 cover
DEADLINE = (8, 1)                       # the trade deadline: the day the in-season spread table is measured on


# ================================================================== outcomes
def _careers() -> dict:
    """Lahman id -> (seasons he played in the majors, WAR in each at the full-season rate, WAR
    as played), through DATA_LAST."""
    book = players.book()
    scale = {y: projection.season_scale(y) for y in range(1960, DATA_LAST + 1)}
    out = {}
    for pid in book._years:
        ys = sorted(int(y) for y in book.years_played(pid) if y <= DATA_LAST)
        if ys:
            raw = [float(book.season_line(pid, y).war) for y in ys]
            out[pid] = (ys, [w * scale.get(y, 1.0) for y, w in zip(ys, raw)], raw)
    return out


def _ids() -> tuple:
    """(MLB id -> Lahman id, register key -> Lahman id, Lahman id -> debut date).
    The register carries every major leaguer's Baseball-Reference id next to his MLB id."""
    r = prospects.register()
    to_pid = sources.bbref_to_pid()
    by_mlbam, by_key = {}, {}
    for key, m, bb in zip(r.key, r.mlbam, r.bbref):
        pid = to_pid.get(bb) if isinstance(bb, str) else None
        if pid is None:
            continue
        by_key[key] = pid
        if not pd.isna(m):
            by_mlbam[int(m)] = pid
    p = sources.people()
    debut = {pid: d for pid, d in zip(p.pid, p.debut) if not pd.isna(d)}
    return by_mlbam, by_key, debut


def outcome(career, first_season: int) -> dict:
    """What followed for one player, counting from `first_season` (the decision season)."""
    out = {"reached": 0.0, "war6": 0.0, "war6_raw": 0.0, "years_to": np.nan, "debut_season": np.nan, "seasons6": 0.0}
    w = [0.0] * SPREAD
    if career is not None:
        ys, full, raw = career
        take = [(y, v, v0) for y, v, v0 in zip(ys, full if FULL_SEASON_WAR else raw, raw) if y >= first_season][:SIX]
        if take:
            out.update(reached=1.0, war6=float(sum(v for _, v, _ in take)), war6_raw=float(sum(v0 for _, _, v0 in take)),
                       years_to=float(take[0][0] - first_season), debut_season=float(take[0][0]),
                       seasons6=float(len(take)))
            for y, v, _ in take:
                if y - first_season < SPREAD:
                    w[y - first_season] += v
    out.update({f"w{k}": w[k] for k in range(SPREAD)})
    return out


# ================================================================== the cache
def _stamp() -> str:
    """The tables are rebuilt whenever the data layer's code or its parsed tables change."""
    h = hashlib.sha256(f"{TABLE_VERSION}|{DATA_LAST}|{FULL_SEASON_WAR}|{prospects.CACHE_VERSION}".encode())
    h.update(Path(prospects.__file__).read_bytes())
    for p in sorted(prospects.CACHE.glob("*.pkl")):
        st = p.stat()
        h.update(f"{p.name}|{st.st_size}\n".encode())
    return h.hexdigest()


def _cached(name: str, build, rebuild: bool = False) -> pd.DataFrame:
    want = _stamp()
    out = CACHE / f"{name}.pkl"
    if out.exists() and not rebuild:
        try:
            with open(out, "rb") as fh:
                got, table = pickle.load(fh)
            if got == want:
                return table
        except Exception:
            pass
    table = build()
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    with open(tmp, "wb") as fh:
        pickle.dump((want, table), fh, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(out)
    return table


# ================================================================== the training table (stats era)
_SHARED: dict = {}


def _season_rows(season: int) -> list:
    """Every minor leaguer with a line in `season` who had not played in the majors when it
    ended, as he stood on 1 November. Also (late = 1) the men with a line that season who made
    their big-league debut DURING it: they are NOT in the morning table, and are kept only to
    measure what an in-season rating has to add (see fit_in_season)."""
    by_mlbam, careers, debut = _SHARED["by_mlbam"], _SHARED["careers"], _SHARED["debut"]
    rows = []
    for m in prospects.league_players(season):
        pid = by_mlbam.get(m)
        career = careers.get(pid) if pid is not None else None
        first = debut.get(pid) if pid is not None else None
        late = 0.0
        if career is not None and career[0][0] <= season:
            if career[0][0] < season or first is None or first.year != season:
                continue                                    # a big leaguer before this season (rehab, sent down)
            late = 1.0
        st = prospects.league_state(m, season, era="stats")
        f = prospects.features(st)
        row = {"mlbam": m, "morning": season, "name": st.name, "late": late,
               "debut_date": pd.NaT if first is None or career is None else first}
        row.update(outcome(career, season if late else season + 1))
        row["n_after"] = float(DATA_LAST - season)
        row.update(f)
        rows.append(row)
    return rows


def _share() -> None:
    by_mlbam, by_key, debut = _ids()
    _SHARED.update(by_mlbam=by_mlbam, by_key=by_key, debut=debut, careers=_careers())
    prospects._level_rows_by_player()           # warm the big tables before the workers are forked
    prospects._fielding_index(False)
    prospects.draft_picks(), prospects.persons(), prospects._draft_index(), prospects._person_index()
    prospects._register_ids()


def _pool_map(fn, items: list) -> list:
    """Run fn over items on every core (the tables are shared by fork); in order, deterministic."""
    import multiprocessing as mp
    try:
        ctx = mp.get_context("fork")
    except ValueError:                           # no fork on this platform: one process
        return [fn(x) for x in items]
    with ctx.Pool(min(4, mp.cpu_count())) as pool:
        return pool.map(fn, items, chunksize=1)


def _build_training() -> pd.DataFrame:
    _share()
    parts = _pool_map(_season_rows, list(range(FIRST_MORNING, LAST_MORNING + 1)))
    df = pd.DataFrame([r for part in parts for r in part])
    num = [c for c in df.columns if c not in ("name", "debut_date")]
    df[num] = df[num].astype(float)
    df["mlbam"] = df.mlbam.astype(int)
    df["morning"] = df.morning.astype(int)
    df["debut_date"] = pd.to_datetime(df.debut_date)
    return df.sort_values(["morning", "mlbam"]).reset_index(drop=True)


def training_table(rebuild: bool = False) -> pd.DataFrame:
    """See the module notes. Columns: mlbam, morning, name (for the report only), late (1 = he
    came up during that very season: not a morning row), debut_date, the outcome columns,
    n_after, then every key of prospects.features()."""
    return _cached("training", _build_training, rebuild)


# ================================================================== the pedigree table (every era)
def _pedigree_rows(season: int) -> list:
    """Every professional in the register in `season` (first professional season on or before
    it, last on or after it) who had not played in the majors when it ended, as he stood on
    1 November, built by the same prospects.build_state() with no season lines."""
    r = _SHARED["register"]
    by_key, careers = _SHARED["by_key"], _SHARED["careers"]
    date = pd.Timestamp(season, 11, 1)
    live = r[(r.pro_first <= season) & (r.pro_last >= season)]
    rows = []
    for key, m, first, last_name in zip(live.key, live.mlbam, live.name_first, live.name_last):
        pid = by_key.get(key)
        career = careers.get(pid) if pid is not None else None
        if career is not None and career[0][0] <= season:
            continue
        mlbam = None if pd.isna(m) else int(m)
        name = f"{first} {last_name}".strip()
        ident = prospects.Identity(name, mlbam, "register", True, key, "a professional in the register", 1)
        st = prospects.build_state(name, ident, prospects.facts(mlbam, key), date, None, None, [], era="pedigree")
        f = prospects.features(st)
        row = {"key": key, "mlbam": np.nan if mlbam is None else float(mlbam), "morning": season, "name": name}
        row.update(outcome(career, season + 1))
        row["n_after"] = float(DATA_LAST - season)
        row.update({k: f[k] for k in pv.PEDIGREE_INPUTS})
        row["draft_status"] = st.draft_status
        rows.append(row)
    return rows


def _build_pedigree() -> pd.DataFrame:
    _share()
    _SHARED["register"] = prospects.register()
    prospects._register_key_index()
    parts = _pool_map(_pedigree_rows, list(range(PEDIGREE_FIRST, PEDIGREE_LAST + 1)))
    df = pd.DataFrame([r for part in parts for r in part])
    df["morning"] = df.morning.astype(int)
    return df.sort_values(["morning", "key"]).reset_index(drop=True)


def pedigree_table(rebuild: bool = False) -> pd.DataFrame:
    """See the module notes. Columns: key (register id), mlbam, morning, name, the outcome
    columns, n_after, the inputs the pedigree model reads (prospect_value.PEDIGREE_INPUTS) and
    draft_status."""
    return _cached("pedigree", _build_pedigree, rebuild)


# ================================================================== fitting: the pieces
TRAIN_FIRST, TRAIN_LAST = 1990, 2013
"""Mornings the stats model is fitted on. From 1990: the first winter after a season that is
complete at every level (prospects.STATS_ERA_START). To 2013: the right-hand edge. A 2013
morning has twelve later seasons in the data, and in the fully observed mornings twelve
seasons show 99.8% of all six-season WAR (99.3% for Rookie-level players, the slowest).
research/prospects.md has the table and refits with the edge two years either side."""
PEDIGREE_TRAIN = (1969, 1989)
BLOCKS = ((1990, 1994), (1995, 1999), (2000, 2004), (2005, 2009), (2010, 2013))
PEDIGREE_BLOCKS = ((1969, 1973), (1974, 1977), (1978, 1981), (1982, 1985), (1986, 1989))
TRADED_BLOCKS = ((1991, 1995), (1996, 2000), (2001, 2005), (2006, 2010), (2011, 2014))
PEDIGREE_TRADED_BLOCKS = ((1969, 1974), (1975, 1979), (1980, 1984), (1985, 2014))
RIDGE = 1e-3
CHANCE_EDGES = (0.01, 0.02, 0.035, 0.05, 0.075, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.875, 0.925,
                0.96, 0.98)
VALUE_EDGES = (0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0)
CAL_MIN_PLAYERS = 75
"""The bands of the two raw scores that the calibration tables are measured on (fit_calibration).
A band with fewer than CAL_MIN_PLAYERS different players joins the one below it, so the last
row of the value table (the cap) always rests on at least that many."""
TRADED_CAP_SHARE = 0.10
"""No traded minor leaguer is rated above what the best tenth of them delivered: the tenth of
traded players rated highest on the day, and their average war6 (fit_traded_one)."""
TRADED_COMP_EDGES = (0.0, 0.2, 0.35, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0)
PEDIGREE_TRADED_COMP_EDGES = (0.0, 0.2, 0.35, 0.5, 0.75, 1.0)
BAND_CUTS = ((0, 0.001), (0, 0.01), (0, 0.05), (0, 0.10), (0.01, 0.05), (0.05, 0.10), (0.10, 0.25), (0.25, 0.50), (0.50, 1.0))
SPREAD_EDGES = (0.75, 1.25, 1.75, 2.25, 2.75, 3.25, 3.75, 4.5)       # bands of expected seasons until he arrives
COMP_EDGES = (0.0, 0.02, 0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0)   # bands of war6
PEDIGREE_COMP_EDGES = (0.0, 0.02, 0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0, 1.5)
INFLUENCE_PLAYERS = 12


def glm(X: np.ndarray, y: np.ndarray, family: str, offset=None, ridge: float = RIDGE, iters: int = 60) -> np.ndarray:
    """A generalised linear model by iteratively reweighted least squares: "logit" (a chance)
    or "log" (a positive average; the outcome itself may be zero or negative, as WAR is).
    A small ridge keeps a level with a handful of players from running away."""
    n, k = X.shape
    off = np.zeros(n) if offset is None else offset
    b = np.zeros(k)
    eta = off + (np.log(max(float(np.mean(y)), 1e-6)) - float(np.mean(off)) if family == "log" else 0.0)
    R = ridge * np.eye(k)
    for _ in range(iters):
        if family == "log":
            mu = np.exp(np.clip(eta, -30, 30))
            w, z = mu, eta - off + (y - mu) / np.maximum(mu, 1e-12)
        else:
            mu = 1.0 / (1.0 + np.exp(-np.clip(eta, -30, 30)))
            w = np.maximum(mu * (1.0 - mu), 1e-9)
            z = eta - off + (y - mu) / w
        XtW = X.T * w
        new = np.linalg.solve(XtW @ X + R, XtW @ z)
        done = np.max(np.abs(new - b)) < 1e-9
        b = new
        eta = X @ b + off
        if done:
            break
    return b


def matrix(t: dict, names: list) -> np.ndarray:
    return np.column_stack([t[n] for n in names])


def stats_names(role: str) -> list:
    levels = [f"level:{key}" for key in pv.LEVEL_KEY.values()]
    return levels + list(pv.HITTER_TERMS if role == "hitter" else pv.PITCHER_TERMS)


def base_shape() -> dict:
    """The chosen shapes (prospect_value.SHAPE), as a fresh dict to add the measured ones to."""
    import copy
    return copy.deepcopy(pv.SHAPE)


def measure_shape(x: dict, shape: dict) -> dict:
    """The two things in the shape that are measured, not chosen: the usual age at each level
    (the median) and the mix of positions among the hitters whose position is on record
    (catchers and outfielders among them, shortstops among those infielders, centre fielders
    among those outfielders), so that the position lines average zero and cannot stand in for
    the era."""
    age, level = x["age_last"], x["level"]
    shape["typical_age"] = {key: float(np.nanmedian(age[level == code])) for code, key in pv.LEVEL_KEY.items()
                            if (level == code).any()}
    hit = (x["is_pitcher"] == 0) & (x["exact"] > 0)
    shape["position_share"] = {
        "catcher": round(float(x["catcher"][hit].mean()), 4),
        "outfield": round(float(x["outfield"][hit].mean()), 4),
        "shortstop": round(float(x["is_ss"][hit & (x["exact_if"] > 0)].mean()), 4),
        "centre_field": round(float(x["is_cf"][hit & (x["exact_of"] > 0)].mean()), 4)}
    return shape


def training_rows(table: pd.DataFrame, first: int = TRAIN_FIRST, last: int = TRAIN_LAST, late: bool = False) -> pd.DataFrame:
    """The mornings the stats model is fitted on (with late=True: plus the late debutants, for
    the in-season lift only)."""
    keep = (table.morning >= first) & (table.morning <= last)
    if not late:
        keep &= table.late == 0
    return table[keep].reset_index(drop=True)


def fit_role(t: dict, names: list, reached: np.ndarray, war6: np.ndarray, years: np.ndarray, keep: np.ndarray) -> dict:
    """The three fits for hitters or for pitchers on the rows in `keep`:
    reach (did he arrive), value (war6 of those who did), years (seasons until they did)."""
    X = matrix(t, names)
    got = keep & (reached > 0)
    b_reach = glm(X[keep], reached[keep], "logit")
    b_value = glm(X[got], war6[got], "log")
    b_years = glm(X[got], years[got], "log")
    return {"reach": dict(zip(names, b_reach)), "value": dict(zip(names, b_value)), "years": dict(zip(names, b_years))}


def fit_stats(rows: pd.DataFrame, x: dict, shape: dict, keep=None) -> dict:
    keep = np.ones(len(rows), bool) if keep is None else keep
    reached, war6, years = rows.reached.values, rows.war6.values, np.nan_to_num(rows.years_to.values)
    out = {}
    for role, flag in (("hitter", 0.0), ("pitcher", 1.0)):
        t = pv.terms(x, role, shape)
        out[role] = fit_role(t, stats_names(role), reached, war6, years, keep & (x["is_pitcher"] == flag) & x["has_line"])
    return out


def predict_stats(x: dict, shape: dict, model: dict) -> tuple:
    """(chance, value if reached, seasons until) for every row, each from its own role's model."""
    n = len(x["level"])
    p, v, y = np.zeros(n), np.zeros(n), np.zeros(n)
    for role, flag in (("hitter", 0.0), ("pitcher", 1.0)):
        m = x["is_pitcher"] == flag
        if m.any():
            pp, vv, yy = pv.predict(pv.terms(x, role, shape), model[role])
            p[m], v[m], y[m] = pp[m], vv[m], yy[m]
    return p, v, y


def cohort_block(mornings: np.ndarray, who: np.ndarray, blocks: tuple) -> np.ndarray:
    """The block each row belongs to: the one that holds its PLAYER'S first winter in the table.
    Every row of a player is therefore in one block."""
    first = pd.Series(np.asarray(mornings)).groupby(np.asarray(who)).transform("min").values
    return np.clip(np.searchsorted(np.array([b for _, b in blocks]), first), 0, len(blocks) - 1)


def folds(mornings: np.ndarray, who: np.ndarray, blocks: tuple):
    """Blocks of seasons, BY COHORT: a player belongs to the block of his first winter in the
    table, with every one of his rows (the same man is in the table once a year, so splitting
    his rows would let a model see his career). A block is rated by a model fitted on the other
    cohorts, whole.

    Why not blocks of calendar winters with the test players' other rows dropped (the first
    draft's design): that leaves, in the winters next to the test block, only the men who had
    come up or quit by then - no one who was still in the minors a few years later. A model
    fitted on such a sample rates the test block about 7% too high on average and more at the
    top, which is a fault of the test, not of the model."""
    which = cohort_block(mornings, who, blocks)
    for i, (a, b) in enumerate(blocks):
        test = which == i
        yield (a, b), test, ~test


def out_of_fold(rows: pd.DataFrame, x: dict, shape: dict, blocks: tuple = BLOCKS) -> tuple:
    """Every training row scored by a model fitted without its player's block: the RAW scores
    (chance, value if reached, seasons until, block index). See cross_calibrated()."""
    n = len(rows)
    p, v, y, which = np.zeros(n), np.zeros(n), np.zeros(n), np.full(n, -1)
    for i, (_, test, train) in enumerate(folds(rows.morning.values, rows.mlbam.values, blocks)):
        model = fit_stats(rows, x, shape, train)
        pp, vv, yy = predict_stats(x, shape, model)
        p[test], v[test], y[test], which[test] = pp[test], vv[test], yy[test], i
    return p, v, y, which


# ---------------------------------------------------------------- the tables: raw score -> rating
def fit_curve(pred: np.ndarray, actual: np.ndarray, who: np.ndarray, edges: tuple,
              min_players: int = CAL_MIN_PLAYERS) -> tuple:
    """Bands of a raw score (cut at `edges`), each with the average score and the average of
    what followed: (score, outcome, rows) per band, lowest first.
    A band with fewer than `min_players` different players joins the one below it; two
    neighbouring bands whose outcomes are out of order are read as one. So the outcomes rise
    strictly from row to row and a table built from them never turns an order round."""
    k = np.searchsorted(np.asarray(edges), pred, side="right")
    groups = [np.where(k == i)[0] for i in range(len(edges) + 1)]
    groups = [g for g in groups if len(g)]
    j = len(groups) - 1
    while j > 0:
        if pd.unique(who[groups[j]]).size < min_players:
            groups[j - 1] = np.concatenate([groups[j - 1], groups[j]])
            del groups[j]
        j -= 1
    if len(groups) > 1 and pd.unique(who[groups[0]]).size < min_players:
        groups[1] = np.concatenate([groups[0], groups[1]])
        del groups[0]
    x = [float(pred[g].mean()) for g in groups]
    y = [float(actual[g].mean()) for g in groups]
    n = [int(len(g)) for g in groups]
    i = 0
    while i < len(y) - 1:
        if y[i + 1] <= y[i]:
            tot = n[i] + n[i + 1]
            x[i], y[i], n[i] = (x[i] * n[i] + x[i + 1] * n[i + 1]) / tot, (y[i] * n[i] + y[i + 1] * n[i + 1]) / tot, tot
            del x[i + 1], y[i + 1], n[i + 1]
            i = max(i - 1, 0)
        else:
            i += 1
    return x, y, n


def fit_calibration(p: np.ndarray, value: np.ndarray, reached: np.ndarray, war6: np.ndarray, who: np.ndarray) -> dict:
    """The two tables prospect_value.calibrate() reads, from OUT-OF-FOLD raw scores:

      chance   bands of the raw chance -> the share of those players who reached the majors
               (the table runs from 0 -> 0 to 1 -> 1)
      value    among the players who DID reach: bands of the raw value -> their average war6
               (from 0 -> 0; the last row is the cap: a raw value beyond it is read as that row)"""
    x, y, n = fit_curve(p, reached, who, CHANCE_EDGES)
    y = [min(v, 1.0 - 1e-4) for v in y]
    chance = {"raw": [0.0] + [round(v, 5) for v in x] + [1.0], "chance": [0.0] + [round(v, 5) for v in y] + [1.0],
              "rows": [0] + n + [0]}
    got = reached > 0
    x, y, n = fit_curve(value[got], war6[got], who[got], VALUE_EDGES)
    top = np.argsort(value[got], kind="stable")[-n[-1]:]           # the last band: the rows with the highest raw value
    x[-1] = float(np.median(value[got][top]))     # the cap is reached at the MIDDLE raw value of that band, not at its
    #                                               average (a few raw values of 25 and more pull the average far up, and
    #                                               most of the band would then be read below what the band delivered)
    val = {"raw": [0.0] + [round(v, 5) for v in x], "value": [0.0] + [round(v, 5) for v in y], "rows": [0] + n,
           "cap": round(y[-1], 5), "cap_rows": n[-1], "cap_players": int(pd.unique(who[got][top]).size)}
    return {"chance": chance, "value": val}


def cross_calibrated(p: np.ndarray, value: np.ndarray, which: np.ndarray, reached: np.ndarray, war6: np.ndarray,
                     who: np.ndarray) -> tuple:
    """Out-of-fold raw scores read through tables that never saw the player either: the rows of
    block k are read with tables fitted on the out-of-fold scores of the OTHER blocks.
    (chance, value, the tables: one per block)."""
    pc, vc, cals = np.zeros(len(p)), np.zeros(len(p)), []
    for i in range(int(which.max()) + 1):
        test = which == i
        cal = fit_calibration(p[~test], value[~test], reached[~test], war6[~test], who[~test])
        pc[test], vc[test] = pv.calibrate(p[test], value[test], cal)
        cals.append(cal)
    return pc, vc, cals


def cluster_se(resid: np.ndarray, who: np.ndarray) -> float:
    """The standard error of an average when the same player is in the table several times."""
    sums = pd.Series(resid).groupby(np.asarray(who)).sum().values
    return float(np.sqrt((sums ** 2).sum()) / max(len(resid), 1))


def top_bands(rating: np.ndarray, war6: np.ndarray, who: np.ndarray, cuts: tuple = BAND_CUTS, p=None, reached=None,
              pooled: bool = False, by=None) -> list:
    """Players sorted by rating, best first, and cut at shares of the list ((0, 0.01) = the
    top-rated 1%): the average rating beside the average of what followed, its standard error
    (players counted once) and how many standard errors apart the two are (z).

    A band of a few dozen players cannot measure its own spread (most deliver nothing, one or
    two deliver fifteen wins; a band that happens to hold no star looks far more certain than
    it is). So with pooled=True (the traded players: 18 men in the top 1%) each band inside the
    top tenth also gets se_pooled and z_pooled: the same comparison with the spread of the
    WHOLE top tenth.

    by: sort by this instead of by the rating itself (to compare two ratings on the SAME bands
    of players, or when a cap puts many players level and their own order means nothing)."""
    order = np.argsort(-(rating if by is None else np.asarray(by, dtype=float)), kind="stable")
    k = len(order)
    tenth = order[:max(int(round(0.10 * k)), 2)]
    spread = float(np.std(war6[tenth]))
    rows_per_player = len(tenth) / max(pd.unique(who[tenth]).size, 1)
    out = []
    for a, b in cuts:
        i = order[int(round(a * k)):int(round(b * k))]
        if len(i) < 2:
            continue
        se = cluster_se(war6[i] - war6[i].mean(), who[i])
        row = {"from": a, "to": b, "n": int(len(i)), "players": int(pd.unique(who[i]).size),
               "rating": round(float(rating[i].mean()), 4), "war6": round(float(war6[i].mean()), 4), "se": round(se, 4),
               "z": round(float((rating[i].mean() - war6[i].mean()) / se), 2) if se > 0 else 0.0}
        if pooled and b <= 0.10 + 1e-9:
            pooled_se = spread / np.sqrt(len(i) / rows_per_player)
            row.update(se_pooled=round(float(pooled_se), 4),
                       z_pooled=round(float((rating[i].mean() - war6[i].mean()) / pooled_se), 2))
        if p is not None:
            row.update(chance=round(float(p[i].mean()), 4), reached=round(float(reached[i].mean()), 4))
        out.append(row)
    return out


# ---------------------------------------------------------------- in season
IN_SEASON_GROUPS = ("triple_a", "double_a", "high_a", "single_a_and_below")
IN_SEASON_DATES = ((4, 1), (5, 1), (6, 1), (7, 1), (8, 1), (9, 1))
"""The days of a season on which the in-season lift is measured (rate() interpolates between)."""


def in_season_base(table: pd.DataFrame, shape: dict, model: dict, cal: dict) -> pd.DataFrame:
    """Everyone with a line in a training season who had not played in the majors BEFORE that
    season, rated by the end-of-season model (raw scores read through the tables `cal`) on his
    line of that season: the morning rows plus the men who came up during the season (late)."""
    rows = training_rows(table, late=True)
    x = pv.inputs(rows, shape)
    p, v, y = predict_stats(x, shape, model)
    p, v = pv.calibrate(p, v, cal)
    out = pd.DataFrame({
        "mlbam": rows.mlbam.values, "morning": rows.morning.values, "late": rows.late.values > 0,
        "debut_date": rows.debut_date.values, "level": x["level"],
        "group": [pv.in_season_group(l) for l in x["level"]], "is_pitcher": x["is_pitcher"],
        "p": p, "value": v, "years": y, "reached": rows.reached.values, "war6": rows.war6.values,
        "years_to": np.nan_to_num(rows.years_to.values)})
    for k in range(SPREAD):
        out[f"w{k}"] = rows[f"w{k}"].values
    return out[x["has_line"] & ~np.isnan(x["is_pitcher"])].reset_index(drop=True)


def in_season_frame(base: pd.DataFrame, kind: str, month_day: tuple) -> pd.DataFrame:
    """The league-wide stand-in for a decision made on `month_day` of a season: the men still
    without a big-league game that morning, each with the rating the end-of-season model gives
    him and what followed, counted from that season (years_now, v0..v11).

      "to_date"   the record shows this season's line: everyone with a line in season Y who had
                  not come up before the day (the morning rows of Y plus the men who came up
                  on or after it). The stand-in rates him on his whole line of Y; the real
                  record holds the part played before the day.
      "no_line"   the record stops at last season (no dated games on record): the morning rows
                  of Y-1 without the men who came up in Y before the day."""
    m, d = month_day
    if kind == "to_date":
        day = pd.to_datetime({"year": base.morning, "month": m, "day": d})
        f = base[~base.late | (base.debut_date >= day)].copy()
        f["years_base"] = f.years + 1.0                       # the model counts from next season; he may come up in this one
        f["years_now"] = np.where(f.late, f.years_to, f.years_to + 1.0)
        for k in range(SPREAD):                               # WAR by season from Y: a morning row's seasons start one later
            f[f"v{k}"] = np.where(f.late, f[f"w{k}"], 0.0 if k == 0 else f[f"w{max(k - 1, 0)}"])
    else:
        day = pd.to_datetime({"year": base.morning + 1, "month": m, "day": d})
        f = base[~base.late & ~(base.debut_date < day)].copy()
        f["years_base"], f["years_now"] = f.years, f.years_to
        for k in range(SPREAD):
            f[f"v{k}"] = f[f"w{k}"]
    return f.reset_index(drop=True)


def fit_in_season(base: pd.DataFrame) -> tuple:
    """One number per level group and measured day for each of the three fits, for each kind
    of in-season record: how far the end-of-season rating has to move for a man still in the
    minors that morning. Fitted with the end-of-season rating held fixed (an offset), so the
    main model is not touched."""
    lift = {"day_of_year": [int(pd.Timestamp(2001, m, d).dayofyear) for m, d in IN_SEASON_DATES]}
    report = {}
    for kind in ("to_date", "no_line"):
        lift[kind] = {part: {g: [] for g in IN_SEASON_GROUPS} for part in ("reach", "value", "years")}
        report[kind] = {}
        for md in IN_SEASON_DATES:
            f = in_season_frame(base, kind, md)
            D = np.column_stack([(f.group == g).values.astype(float) for g in IN_SEASON_GROUPS])
            p, got = np.clip(f.p.values, 1e-6, 1 - 1e-6), f.reached.values > 0
            a = glm(D, f.reached.values, "logit", offset=np.log(p / (1 - p)), ridge=1e-6)
            b = glm(D[got], f.war6.values[got], "log", offset=np.log(f.value.values[got]), ridge=1e-6)
            c = glm(D[got], f.years_now.values[got], "log", offset=np.log(f.years_base.values[got]), ridge=1e-6)
            for g, va, vb, vc in zip(IN_SEASON_GROUPS, a, b, c):
                lift[kind]["reach"][g].append(round(float(va), 4))
                lift[kind]["value"][g].append(round(float(vb), 4))
                lift[kind]["years"][g].append(round(float(vc), 4))
            pl = 1.0 / (1.0 + np.exp(-(np.log(p / (1 - p)) + D @ a)))
            vl = f.value.values * np.exp(D @ b)
            by = {}
            for g in IN_SEASON_GROUPS:
                k = (f.group == g).values
                by[g] = {"players": int(k.sum()), "rating_before": round(float((f.p * f.value)[k].mean()), 4),
                         "rating_after": round(float((pl * vl)[k].mean()), 4), "war6": round(float(f.war6[k].mean()), 4),
                         "reached": round(float(f.reached[k].mean()), 4)}
            report[kind][f"{md[0]:02d}-{md[1]:02d}"] = by
    return lift, report


# ---------------------------------------------------------------- how war6 spreads over the seasons
SPREAD_MIN_PLAYERS = 200


def fit_spread(years: np.ndarray, w: np.ndarray) -> dict:
    """For bands of "expected seasons until he arrives": the share of those players' six-season
    WAR that fell in the decision season, the next, and so on. `w` is rows x SPREAD seasons.
    A band with fewer than SPREAD_MIN_PLAYERS players is left out (rate() reads the nearest)."""
    edges = np.array(SPREAD_EDGES)
    band = np.searchsorted(edges, years, side="right")
    at, shares, n = [], [], []
    for k in range(len(edges) + 1):
        m = band == k
        if m.sum() < SPREAD_MIN_PLAYERS:
            continue
        tot = np.clip(w[m].sum(axis=0), 0.0, None)          # a season whose total is negative carries nothing
        at.append(round(float(years[m].mean()), 3))
        shares.append([round(float(v), 4) for v in tot / tot.sum()])
        n.append(int(m.sum()))
    return {"years": at, "shares": shares, "players": n}


# ---------------------------------------------------------------- players rated like him
def fit_comps(rating: np.ndarray, reached: np.ndarray, war6: np.ndarray, edges: tuple) -> dict:
    """Bands of the rating, each with what really became of the league's players rated in it
    (rated out of fold): how many, the shares who reached the majors, became regulars, became
    stars, and their average war6."""
    e = np.array(edges)
    k = np.searchsorted(e, rating, side="right") - 1
    rows = []
    for i in range(len(e)):
        m = k == i
        assert m.any(), f"no player rated in the band from {e[i]}: change the edges"
        rows.append({"from": float(e[i]), "to": None if i == len(e) - 1 else float(e[i + 1]), "n": int(m.sum()),
                     "reached": round(float(reached[m].mean()), 4), "regular": round(float((war6[m] >= pv.REGULAR_WAR6).mean()), 4),
                     "star": round(float((war6[m] >= pv.STAR_WAR6).mean()), 4),
                     "mean_rating": round(float(rating[m].mean()), 4), "mean_war6": round(float(war6[m].mean()), 4)})
    return {"edges": [float(v) for v in e], "rows": rows}


def fit_usual(x: dict, shape: dict) -> dict:
    """The usual player at each level: the average of every line of the model, for hitters and
    for pitchers. The yardstick for "what moves his rating most"."""
    out = {}
    for role, flag in (("hitter", 0.0), ("pitcher", 1.0)):
        t = pv.terms(x, role, shape)
        names = pv.HITTER_TERMS if role == "hitter" else pv.PITCHER_TERMS
        out[role] = {}
        for code, key in pv.LEVEL_KEY.items():
            m = (x["is_pitcher"] == flag) & (x["level"] == code) & x["has_line"]
            if m.sum() >= 50:
                out[role][key] = {n: (0.0 if n == "age" else round(float(t[n][m].mean()), 4)) for n in names}
    return out


def fit_usual_pedigree(rows: pd.DataFrame, shape: dict) -> dict:
    t = pv.pedigree_terms(pv.pedigree_inputs(rows, shape), shape)
    return {n: round(float(t[n].mean()), 4) for n in pv.PEDIGREE_TERMS if n != "const"}


# ---------------------------------------------------------------- the pedigree model
def pedigree_rows(table: pd.DataFrame, first: int = PEDIGREE_TRAIN[0], last: int = PEDIGREE_TRAIN[1]) -> pd.DataFrame:
    return table[(table.morning >= first) & (table.morning <= last)].reset_index(drop=True)


def pedigree_typical_age(table: pd.DataFrame, shape: dict) -> dict:
    """The usual age (the median) for each number of seasons as a professional."""
    x = pv.pedigree_inputs(table, shape)
    lo, hi = shape["pedigree_pro_clip"]
    pro = np.clip(np.where(np.isnan(x["pro"]), shape["pro_ref"], x["pro"]), lo, hi)
    return {str(int(k)): float(np.nanmedian(x["age_last"][pro == k])) for k in range(int(lo), int(hi) + 1)}


def fit_pedigree(rows: pd.DataFrame, shape: dict, keep=None) -> dict:
    keep = np.ones(len(rows), bool) if keep is None else keep
    t = pv.pedigree_terms(pv.pedigree_inputs(rows, shape), shape)
    return fit_role(t, list(pv.PEDIGREE_TERMS), rows.reached.values, rows.war6.values,
                    np.nan_to_num(rows.years_to.values), keep)


def pedigree_out_of_fold(rows: pd.DataFrame, shape: dict, who: np.ndarray, blocks: tuple = PEDIGREE_BLOCKS) -> tuple:
    """The pedigree model's RAW scores out of fold: (chance, value, seasons until, block index)."""
    t = pv.pedigree_terms(pv.pedigree_inputs(rows, shape), shape)
    n = len(rows)
    p, v, y, which = np.zeros(n), np.zeros(n), np.zeros(n), np.full(n, -1)
    for i, (_, test, train) in enumerate(folds(rows.morning.values, who, blocks)):
        pp, vv, yy = pv.predict(t, fit_pedigree(rows, shape, train))
        p[test], v[test], y[test], which[test] = pp[test], vv[test], yy[test], i
    return p, v, y, which


# ---------------------------------------------------------------- the players the rating is used on
def universe_records() -> pd.DataFrame:
    """Every traded minor leaguer and Rule 5 pick (prospects.universe()) with his record on the
    day (`state`) and what followed, counted from the decision season: reached, war6, years_to.

    The transaction file gives a big-league id only for men who had reached the majors when it
    was compiled; `pid_register` is the id the register links him to when the file gives none
    (a later debut), and the outcome uses whichever exists. prior_mlb: he had already played in
    the majors on the day (some Rule 5 picks), so he is outside the population the rating was
    fitted on. About a minute (identifying 4,000 names)."""
    from . import seasons
    careers = _careers()
    by_mlbam, _, debut = _ids()
    rows = []
    for r in prospects.universe().itertuples(index=False):
        date = pd.Timestamp(r.date)
        st = prospects.state(r.name, r.pid, date, r.from_team, r.to_team)
        pid = r.pid if isinstance(r.pid, str) and r.pid else None
        linked = by_mlbam.get(int(st.identity.mlbam)) if st.identity.mlbam is not None else None
        use = pid or linked
        career = careers.get(use) if use else None
        season = seasons.locate(date).season
        row = {"name": r.name, "kind": r.kind, "date": date, "season": season, "in_season": bool(st.in_season),
               "era": st.era, "from_team": r.from_team, "to_team": r.to_team, "pid": pid, "pid_register": linked,
               "mlbam": st.identity.mlbam, "register_key": st.identity.register_key, "resolved": bool(st.resolved),
               "how": st.identity.how, "reversed": bool(r.reversed), "state": st,
               "prior_mlb": bool(career is not None and (career[0][0] < season or (use in debut and debut[use] < date)))}
        o = outcome(career, season)
        row.update(reached=o["reached"], war6=o["war6"], years_to=o["years_to"], debut_season=o["debut_season"])
        rows.append(row)
    return pd.DataFrame(rows)


def fit_unknown(records: pd.DataFrame) -> dict:
    """A minor leaguer who could not be identified is rated as the average traded minor
    leaguer of the stats era (trades for decision seasons up to TRAIN_LAST + 1): the idea of the
    flat value the game used for every minor leaguer before. That a name could not be
    identified is itself a clue (the file names every man who reached the majors), and it is
    deliberately NOT used."""
    d = records[(records.kind == "trade") & (records.era == "stats") & (records.season <= TRAIN_LAST + 1)]
    p = float(d.reached.mean())
    return {"n": int(len(d)), "p_reach": round(p, 4), "war6": round(float(d.war6.mean()), 4),
            "war6_if_reached": round(float(d.war6.mean() / p), 4),
            "years_to": round(float(d.years_to.mean()), 3)}


def _block_of(morning: int, blocks: tuple) -> int:
    return int(np.clip(np.searchsorted([b for _, b in blocks], morning), 0, len(blocks) - 1))


def rate_universe(records: pd.DataFrame, consts: dict, stats_folds: list, pedigree_folds: list) -> pd.DataFrame:
    """Every universe player rated on his day by pipeline.prospect_value.rate(), OUT OF FOLD and
    LEAGUE-WIDE (traded=False): with the stats model, its tables, the in-season move and the
    pedigree model all fitted without him.

    Which fold: the one whose held-out cohort he belongs to (the only models that never saw a
    row of his). A player who is in no training row at all (a record from after the training
    winters, mostly) is rated by the fold of the nearest block of seasons. `rating_all_data` is
    the shipped model's league-wide rating. The traded reading is added by read_universe()."""
    c = consts["prospects"]
    s_holder = {m: k for k, f in enumerate(stats_folds) for m in f["held"]}
    p_holder = {key: k for k, f in enumerate(pedigree_folds) for key in f["held"]}
    out = []
    for r in records.itertuples(index=False):
        st = r.state
        folded, showing_now = pv.as_rated(st)
        morning = st.season if showing_now else st.season - 1
        use = dict(c)
        use["calibration"] = dict(c["calibration"])
        fold = None
        if st.era == "stats":
            m = None if r.mlbam is None or pd.isna(r.mlbam) else int(r.mlbam)
            fold = s_holder.get(m, _block_of(morning, BLOCKS))
            use["stats"], use["in_season"] = stats_folds[fold]["stats"], stats_folds[fold]["in_season"]
            use["calibration"]["stats"] = stats_folds[fold]["calibration"]
        k = p_holder.get(r.register_key) if isinstance(r.register_key, str) else None
        if k is None and st.era != "stats":
            k = _block_of(morning, PEDIGREE_BLOCKS)
        if k is not None:
            use["pedigree"] = pedigree_folds[k]["pedigree"]
            use["calibration"]["pedigree"] = pedigree_folds[k]["calibration"]
        v = pv.rate(st, {"prospects": use}, traded=False)
        full = pv.rate(st, consts, traded=False)
        x = pv.inputs(pv._one(prospects.features(folded)), c["shape"])
        case = "off-season"
        if st.in_season:
            case = "in season, this season's games on record" if showing_now else "in season, record through last season"
        out.append({"model": v.model, "rule": v.comps["rule"], "case": case, "fold": fold,
                    "level": float(x["level"][0]), "is_pitcher": float(x["is_pitcher"][0]),
                    "age_last": float(x["age_last"][0]), "drafted": float(x["drafted"][0]),
                    "last_line_seasons_ago": float(x["last_ago"][0]),
                    "rating": v.war6, "p": v.p_reach, "value": v.war6_if_reached, "years": v.years_to,
                    "typical": v.typical_war6, "rating_all_data": full.war6, "p_full": full.p_reach,
                    "value_full": full.war6_if_reached})
    return pd.concat([records.drop(columns=["state"]).reset_index(drop=True), pd.DataFrame(out)], axis=1)


def traded_mask(rated: pd.DataFrame, model: str) -> np.ndarray:
    """The trades a "traded" reading is measured on: identified, no big-league game yet, old
    enough for the outcome to be complete (decision season up to TRAIN_LAST + 1). The stats
    reading: stats-era trades rated by the stats model. The pedigree reading: trades before the
    stats era (a stats-era man rated on his pedigree is read with the stats reading)."""
    base = (rated.kind == "trade") & ~rated.prior_mlb & (rated.season <= TRAIN_LAST + 1) & rated.resolved
    if model == "stats":
        return (base & (rated.era == "stats") & (rated.rule == "stats")).values
    return (base & (rated.era != "stats") & (rated.rule == "pedigree")).values


def traded_sample(rated: pd.DataFrame, model: str) -> pd.DataFrame:
    return rated[traded_mask(rated, model)].reset_index(drop=True)


def reader_of(rated: pd.DataFrame) -> np.ndarray:
    """Which traded reading rate() uses: the stats one for every stats-era decision."""
    return np.where(rated.era.values == "stats", "stats", "pedigree")


def fit_era(careers: dict, first: int = 1950) -> dict:
    """New big leaguers per season (first season in the WAR file), for the `era` day fact
    (prospect_value.DAY_TERMS). ref: the average of the trailing ten-season mean over the
    decision seasons the stats-era reading is fitted on (1991-2014), so era = 0 there on average."""
    counts = pd.Series([ys[0] for ys, _, _ in careers.values()]).value_counts()
    debuts = [int(counts.get(y, 0)) for y in range(first, DATA_LAST + 1)]
    table = {"first": first, "debuts": debuts, "trail": 10, "ref": 1.0}
    seasons = np.arange(TRAIN_FIRST + 1, TRAIN_LAST + 2)
    table["ref"] = round(float(np.exp(pv.era_index(seasons, table).mean())), 3)
    e = pv.era_index(seasons, table)
    table["clip"] = [round(float(e.min()), 4), round(float(e.max()), 4)]   # never read beyond the fitted seasons
    return table


TRADED_DESIGNS = {
    # name: (knot of the bend in the value line or None, day lines)
    "straight": (None, ()),
    "bend 3": (3.0, ()), "bend 4": (4.0, ()), "bend 6": (6.0, ()), "bend 8": (8.0, ()),
    "bend 8 + day": (8.0, ("triple_a_in_season", "august_on")),
    "bend 8 + day + era": (8.0, pv.DAY_TERMS),
    "day": (None, ("triple_a_in_season", "august_on")),
    "bend 3 + day": (3.0, ("triple_a_in_season", "august_on")),
    "bend 4 + day": (4.0, ("triple_a_in_season", "august_on")),
    "bend 6 + day": (6.0, ("triple_a_in_season", "august_on")),
    "day + era": (None, pv.DAY_TERMS),
    "bend 3 + day + era": (3.0, pv.DAY_TERMS),
    "bend 4 + day + era": (4.0, pv.DAY_TERMS),
    "bend 6 + day + era": (6.0, pv.DAY_TERMS),
}
"""The forms of the stats-era traded reading that were tried. Which one ships is chosen by
choose_traded_design(), on trades left out by block of decision seasons, never on the trades it
is judged on (a nested split reports how well the CHOICE does)."""


def fit_traded_one(p: np.ndarray, value: np.ndarray, reached: np.ndarray, war6: np.ndarray, z: dict | None = None,
                   knot: float | None = None, day: tuple = ()) -> dict:
    """How the league-wide rating has to be read on TRADED players (prospect_value.read_traded):

      chance   score' = a + b x score + the day lines (score = log of the odds). b below 1:
               traded players are more alike than their records say
      value    log value' = c + d x log value + the day lines, fitted on the traded players who
               arrived, with log value counted only up to log knot: above the knot (a league-wide
               value of `knot` WAR if he arrives) the line is flat (read_traded's bend with
               h = -d). The best league-wide values delivered no more than those at the knot.
    No cap: the bend replaces the earlier hard cap on war6 (it put the top tenth level and ran
    the value if he arrives backwards there)."""
    z = z or {}
    p = np.clip(p, 1e-6, 1 - 1e-6)
    lp = np.log(p / (1 - p))
    zc = [np.asarray(z[k], dtype=float) for k in day]
    a = glm(np.column_stack([np.ones(len(p)), lp] + zc), reached, "logit", ridge=1e-6)
    got = reached > 0
    lv = np.log(np.maximum(value, 1e-6))
    # above the knot the value line is flat: log value counts only up to log knot
    lv_used = lv if knot is None else np.minimum(lv, np.log(knot))
    b = glm(np.column_stack([np.ones(int(got.sum())), lv_used[got]] + [c[got] for c in zc]), war6[got], "log", ridge=1e-6)
    t = {"reach": [round(float(a[0]), 4), round(float(a[1]), 4)], "value": [round(float(b[0]), 4), round(float(b[1]), 4)]}
    j = 2
    if knot is not None:
        t["bend"] = {"knot": float(knot), "slope": -t["value"][1]}
    if day:
        t["reach_day"] = {k: round(float(a[2 + i]), 4) for i, k in enumerate(day)}
        t["value_day"] = {k: round(float(b[j + i]), 4) for i, k in enumerate(day)}
    return t


def _block_index(season: np.ndarray, blocks: tuple) -> np.ndarray:
    return np.clip(np.searchsorted(np.array([b for _, b in blocks]), season), 0, len(blocks) - 1)


def _sse_out_of_block(d: dict, blk: np.ndarray, keep: np.ndarray, design: tuple) -> float:
    """Squared error of war6 on the blocks in `keep`, each read with a reading fitted on the
    OTHER kept blocks."""
    knot, day = design
    sse = 0.0
    for i in np.unique(blk[keep]):
        tr, te = keep & (blk != i), keep & (blk == i)
        t = fit_traded_one(d["p"][tr], d["value"][tr], d["reached"][tr], d["war6"][tr],
                           {k: v[tr] for k, v in d["z"].items()}, knot, day)
        p2, v2 = pv.read_traded(d["p"][te], d["value"][te], t, {k: v[te] for k, v in d["z"].items()})
        sse += float(((p2 * v2 - d["war6"][te]) ** 2).sum())
    return sse


def choose_traded_design(d: dict, blk: np.ndarray) -> dict:
    """Pick the form of the stats reading. `shipped`: the form with the least squared error on
    blocks left out one at a time (all trades). `nested`: for each block, the form chosen
    WITHOUT it, its squared error on that block, against the straight reading's on it: what
    choosing honestly is worth."""
    every = np.ones(len(blk), bool)
    scores = {name: _sse_out_of_block(d, blk, every, design) for name, design in TRADED_DESIGNS.items()}
    shipped = min(scores, key=scores.get)
    nested = []
    for i in np.unique(blk):
        inner = blk != i
        inner_scores = {name: _sse_out_of_block(d, blk, inner, design) for name, design in TRADED_DESIGNS.items()}
        pick = min(inner_scores, key=inner_scores.get)
        only = blk == i
        # the chosen form fitted on every other block, judged on this one
        def judged(design):
            knot, day = design
            t = fit_traded_one(d["p"][inner], d["value"][inner], d["reached"][inner], d["war6"][inner],
                               {k: v[inner] for k, v in d["z"].items()}, knot, day)
            p2, v2 = pv.read_traded(d["p"][only], d["value"][only], t, {k: v[only] for k, v in d["z"].items()})
            return float(((p2 * v2 - d["war6"][only]) ** 2).sum())
        nested.append({"block": int(i), "chosen_without_it": pick, "sse_chosen": round(judged(TRADED_DESIGNS[pick]), 1),
                       "sse_straight": round(judged(TRADED_DESIGNS["straight"]), 1)})
    return {"shipped": shipped, "sse_blocks_left_out": {k: round(v, 1) for k, v in scores.items()}, "nested": nested}


def _traded_inputs(rated: pd.DataFrame, era: dict) -> dict:
    """What a traded reading is fitted on and applied to: the SHIPPED league-wide chance and
    value (what rate() feeds the reading), the outcome and the day facts."""
    return {"p": rated.p_full.values.astype(float), "value": rated.value_full.values.astype(float),
            "reached": rated.reached.values.astype(float), "war6": rated.war6.values.astype(float),
            "z": pv.day_facts(rated.in_season.values, pd.to_datetime(rated.date).dt.month.values, rated.level.values,
                              rated.season.values, era)}


def _sub(d: dict, m: np.ndarray) -> dict:
    return {k: ({a: b[m] for a, b in v.items()} if isinstance(v, dict) else v[m]) for k, v in d.items()}


def fit_traded(rated: pd.DataFrame, era: dict) -> tuple:
    """The "traded" readings, fitted on every trade at once from the SHIPPED league-wide ratings
    (with 130,000 training rows the league fit's own optimism is nil, and these are the numbers
    rate() feeds the reading). The stats reading's form is chosen on blocks left out
    (choose_traded_design); the pedigree reading is the straight one. Returns (readings, choice)."""
    out = {}
    S = traded_sample(rated, "stats")
    d = _traded_inputs(S, era)
    choice = choose_traded_design(d, _block_index(S.season.values, TRADED_BLOCKS))
    knot, day = TRADED_DESIGNS[choice["shipped"]]
    out["stats"] = fit_traded_one(d["p"], d["value"], d["reached"], d["war6"], d["z"], knot, day)
    out["stats"].update(trades=int(len(S)), form=choice["shipped"],
                        blocks=_block_readings(S, d, TRADED_BLOCKS, knot, day))
    P = traded_sample(rated, "pedigree")
    dp = _traded_inputs(P, era)
    out["pedigree"] = fit_traded_one(dp["p"], dp["value"], dp["reached"], dp["war6"])
    out["pedigree"].update(trades=int(len(P)), form="straight",
                           blocks=_block_readings(P, dp, PEDIGREE_TRADED_BLOCKS, None, ()))
    return out, choice


def _block_readings(S: pd.DataFrame, d: dict, blocks: tuple, knot, day) -> list:
    """The reading in the shipped form fitted WITHOUT each block of decision seasons. rate()
    reads a decision in a block with that block's reading, so no trade's own future enters its
    own rating (prospect_value.traded_reading_for); decisions after the last block use the
    reading fitted on all."""
    blk = _block_index(S.season.values, blocks)
    out = []
    for i, (a, b) in enumerate(blocks):
        tr = blk != i
        t = fit_traded_one(d["p"][tr], d["value"][tr], d["reached"][tr], d["war6"][tr],
                           {k: v[tr] for k, v in d["z"].items()}, knot, day)
        t.update(first=0 if i == 0 else int(blocks[i - 1][1]) + 1, last=int(b), trades_left_out=int((~tr).sum()))
        out.append(t)
    return out


def read_universe(rated: pd.DataFrame, shipped: dict, era: dict) -> pd.DataFrame:
    """Adds p_traded, value_traded, rating_traded: every identified trade's SHIPPED league-wide
    rating read the way rate() reads it (prospect_value.traded_reading_for: a decision inside a
    block of seasons the reading was fitted on is read with the reading fitted WITHOUT that
    block, so these are out of sample for every trade in the samples). p_ship / value_ship /
    rating_ship are the same numbers (kept as names for the report). Rule 5 picks and
    unidentified players keep the league-wide numbers."""
    out = rated.copy()
    d = _traded_inputs(rated, era)
    reader = reader_of(rated)
    p2, v2 = out.p_full.values.astype(float).copy(), out.value_full.values.astype(float).copy()
    trade = (rated.kind == "trade").values & rated.resolved.values
    seasons = rated.season.values
    for i in np.where(trade)[0]:
        t = pv.traded_reading_for(shipped[reader[i]], int(seasons[i]))
        a, b = pv.read_traded(d["p"][i:i + 1], d["value"][i:i + 1], t, {k: v[i:i + 1] for k, v in d["z"].items()})
        p2[i], v2[i] = a[0], b[0]
    out["p_traded"], out["value_traded"] = p2, v2
    out["p_ship"], out["value_ship"] = p2, v2
    out["rating_traded"] = out.p_traded * out.value_traded
    out["rating_ship"] = out.rating_traded
    return out


def traded_slices(S: pd.DataFrame) -> dict:
    """Rated (out of block) against delivered for the groups the review named: in season at
    Triple-A, 1 August on, the rest of in season, off season, and by block of decision seasons
    (all trades, and the top-rated quarter of each block)."""
    month = pd.to_datetime(S.date).dt.month.values
    ins, aaa = S.in_season.values, S.level.values == 6
    groups = {"in season at Triple-A": ins & aaa, "in season, 1 August on": ins & (month >= 8),
              "either of those": ins & (aaa | (month >= 8)), "in season, neither": ins & ~aaa & (month < 8),
              "off season": ~ins, "off season at Triple-A": ~ins & aaa}
    blk = _block_index(S.season.values, TRADED_BLOCKS)
    for i, (a, b) in enumerate(TRADED_BLOCKS):
        groups[f"{a}-{b}"] = blk == i
    out = {}
    for name, m in groups.items():
        r, w = S.rating_traded.values[m], S.war6.values[m]
        se = float(np.std(w) / np.sqrt(max(len(w), 1)))
        out[name] = {"n": int(m.sum()), "rated": round(float(r.mean()), 4), "delivered": round(float(w.mean()), 4),
                     "se": round(se, 4), "z": round(float((r.mean() - w.mean()) / se), 2) if se > 0 else 0.0,
                     "league_rating": round(float(S.rating_all_data.values[m].mean()), 4)}
        if name[0].isdigit():
            q = m & (S.rating_traded.values >= np.quantile(S.rating_traded.values[m], 0.75))
            out[name]["top_quarter"] = {"n": int(q.sum()), "rated": round(float(S.rating_traded.values[q].mean()), 4),
                                        "delivered": round(float(S.war6.values[q].mean()), 4)}
    return out


def fit_traded_usual(u: pd.DataFrame) -> dict:
    """The usual traded minor leaguer by level group (prospect_value._typical_traded): the
    average of the shipped traded ratings of the stats-era trades in the sample at that level
    (chance and war6 averaged; value = war6 / chance, so war6 = chance x value holds)."""
    S = traded_sample(u, "stats")
    group = np.array([pv.in_season_group(l) for l in S.level.values])
    out = {}

    def row(m, what):
        p, w = float(S.p_ship.values[m].mean()), float(S.rating_ship.values[m].mean())
        return {"what": what, "n": int(m.sum()), "p_reach": round(p, 4), "war6": round(w, 4),
                "war6_if_reached": round(w / p, 4)}
    for g in pv.IN_SEASON_GROUP_NAMES:
        m = group == g
        if m.sum() >= 30:
            out[g] = row(m, f"the usual traded minor leaguer at {pv.IN_SEASON_GROUP_LABEL[g]}")
    out["all"] = row(np.ones(len(S), bool), "the usual traded minor leaguer")
    ped = (u.kind == "trade").values & (u.era == "stats").values & (u.rule == "pedigree").values & u.resolved.values
    if ped.sum() >= 30:
        p, w = float(u.p_ship.values[ped].mean()), float(u.rating_ship.values[ped].mean())
        out["pedigree"] = {"what": "the usual traded minor leaguer without a season line", "n": int(ped.sum()),
                           "p_reach": round(p, 4), "war6": round(w, 4), "war6_if_reached": round(w / p, 4)}
    return out


def fit_comps_rising(rating: np.ndarray, reached: np.ndarray, war6: np.ndarray, edges: tuple, min_n: int = 30) -> dict:
    """fit_comps with bands merged (from the top down) until each holds at least min_n players
    and what they delivered rises from band to band."""
    e = list(edges)
    while True:
        k = np.searchsorted(np.array(e), rating, side="right") - 1
        n = [int((k == i).sum()) for i in range(len(e))]
        means = [float(war6[k == i].mean()) if n[i] else -1 for i in range(len(e))]
        bad = [i for i in range(1, len(e)) if n[i] < min_n or means[i] < means[i - 1]]
        if not bad:
            return fit_comps(rating, reached, war6, tuple(e))
        del e[bad[-1]]


def traded_influence(d: pd.DataFrame, shipped: dict, era: dict) -> dict:
    """Leave one trade out, refit the shipped form of the reading, and see (a) how far ANY traded
    player's rating moves and (b) how far the left-out player's OWN rating moves, and whether
    that move follows his own later WAR (it should not)."""
    x = _traded_inputs(d, era)
    knot = shipped.get("bend", {}).get("knot")
    day = tuple(shipped.get("reach_day", {}))
    bp, bv = pv.read_traded(x["p"], x["value"], fit_traded_one(x["p"], x["value"], x["reached"], x["war6"], x["z"], knot, day), x["z"])
    base = bp * bv
    big = base >= 0.1
    any_, own, own_war = 0.0, np.zeros(len(d)), np.zeros(len(d))
    for i in range(len(d)):
        keep = np.ones(len(d), bool)
        keep[i] = False
        t = fit_traded_one(x["p"][keep], x["value"][keep], x["reached"][keep], x["war6"][keep],
                           {k: v[keep] for k, v in x["z"].items()}, knot, day)
        qp, qv = pv.read_traded(x["p"], x["value"], t, x["z"])
        ratio = (qp * qv) / base
        any_ = max(any_, float(np.max(np.abs(ratio[big & keep] - 1.0))))
        own[i] = float(ratio[i]) - 1.0
        own_war[i] = float(base[i] - qp[i] * qv[i])
    top = base >= np.quantile(base, 0.95)
    return {"trades": int(len(d)), "largest_change_any_rating": round(any_, 4),
            "largest_change_own_rating": round(float(np.abs(own).max()), 4),
            "typical_change_own_rating": round(float(np.median(np.abs(own))), 5),
            "largest_own_change_war": round(float(np.abs(own_war).max()), 4),
            "own_change_vs_own_war6_correlation_top_5pct": round(float(np.corrcoef(own_war[top], x["war6"][top])[0, 1]), 3),
            "own_change_war_mean_top_5pct": round(float(own_war[top].mean()), 4)}


# ---------------------------------------------------------------- how much one player moves the fit
def influence(rows: pd.DataFrame, x: dict, shape: dict, model: dict, top: int = INFLUENCE_PLAYERS) -> dict:
    """Refit with one player's rows removed, for each of the players who pull hardest on the
    fit (the largest totals of war6 over their rows), and see how far ANY rating in the table
    moves."""
    p, v, _ = predict_stats(x, shape, model)
    base = p * v
    pull = rows.groupby("mlbam").war6.sum().sort_values(ascending=False)
    worst = []
    for who in pull.index[:top]:
        keep = rows.mlbam.values != who
        alt = fit_stats(rows, x, shape, keep)
        pp, vv, _ = predict_stats(x, shape, alt)
        ratio = (pp * vv) / base
        big = base >= 0.1                       # ratings that matter; a rating of 0.01 moving to 0.011 is nothing
        worst.append({"player": str(rows.name[rows.mlbam == who].iloc[0]), "rows": int((~keep).sum()),
                      "war6_total_over_rows": round(float(pull[who]), 1),
                      "largest_change_any_rating": round(float(np.max(np.abs(ratio[big] - 1.0))), 4),
                      "typical_change": round(float(np.median(np.abs(ratio[big] - 1.0))), 5),
                      "change_in_mean_rating": round(float((pp * vv).mean() / base.mean() - 1.0), 5)})
    return {"players_removed_one_at_a_time": worst,
            "largest_change_any_rating": max(w["largest_change_any_rating"] for w in worst)}


# ================================================================== rating a player out of fold
def fold_models(table: pd.DataFrame, shape: dict, cals: list, blocks: tuple = BLOCKS) -> list:
    """For each block: the stats model AND the in-season move fitted without that block's cohort
    (the players whose first winter in the table falls in it), with the tables `cals[k]`
    (cross_calibrated) that never saw them either. Used to rate the traded players, and anyone
    else, with a model that never saw them:
    [{"block": (first, last), "held": set of MLB ids, "stats", "in_season", "calibration"}].
    `held` also counts the men whose only row is the season they came up in."""
    rows = training_rows(table)
    x = pv.inputs(rows, shape)
    every = training_rows(table, late=True)
    cohort = cohort_block(every.morning.values, every.mlbam.values, blocks)
    out = []
    for i, (block, _test, train) in enumerate(folds(rows.morning.values, rows.mlbam.values, blocks)):
        held = set(int(m) for m in every.mlbam.values[cohort == i])
        model = fit_stats(rows, x, shape, train)
        base = in_season_base(table, shape, model, cals[i])
        lift, _ = fit_in_season(base[~base.mlbam.isin(held)].reset_index(drop=True))
        out.append({"block": block, "held": held, "stats": {role: _rounded(model[role]) for role in ("hitter", "pitcher")},
                    "in_season": lift, "calibration": cals[i]})
    return out


def pedigree_fold_models(pedigree: pd.DataFrame, shape: dict, cals: list, blocks: tuple = PEDIGREE_BLOCKS) -> list:
    """The same for the pedigree model: [{"block", "held": set of register keys, "pedigree", "calibration"}]."""
    rows = pedigree_rows(pedigree)
    out = []
    for i, (block, test, train) in enumerate(folds(rows.morning.values, rows.key.values, blocks)):
        out.append({"block": block, "held": set(rows.key.values[test]),
                    "pedigree": _rounded(fit_pedigree(rows, shape, train)), "calibration": cals[i]})
    return out


# ================================================================== how good is a rating (shared with research/)
def accuracy(rating: np.ndarray, war6: np.ndarray) -> dict:
    """Headline numbers for a set of ratings against what followed: the two averages, the
    correlation, the share of the variance explained, and the share of all the real value that
    sat with the top-rated tenth of the players (a rating that knows nothing scores 0.10)."""
    order = np.argsort(-rating, kind="stable")
    top = order[: max(len(order) // 10, 1)]
    r2 = 1.0 - float(((war6 - rating) ** 2).sum() / ((war6 - war6.mean()) ** 2).sum())
    return {"n": int(len(war6)), "mean_rating": round(float(rating.mean()), 4), "mean_war6": round(float(war6.mean()), 4),
            "correlation": round(float(np.corrcoef(rating, war6)[0, 1]), 4), "r2": round(r2, 4),
            "top_tenth_share_of_war6": round(float(war6[top].sum() / war6.sum()), 4)}


def auc(p: np.ndarray, reached: np.ndarray) -> float:
    """Take one player who reached the majors and one who did not: how often the first was
    given the higher chance (0.5 = no better than a coin)."""
    order = np.argsort(p, kind="stable")
    rank = np.empty(len(p))
    rank[order] = np.arange(1, len(p) + 1)
    n1 = float(reached.sum())
    n0 = len(reached) - n1
    return float((rank[reached > 0].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def log_loss(p: np.ndarray, reached: np.ndarray) -> float:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return float(-np.mean(reached * np.log(p) + (1 - reached) * np.log(1 - p)))


def tenths(rating: np.ndarray, war6: np.ndarray, p=None, reached=None, k: int = 10) -> list:
    """Players sorted by rating and cut into k equal groups, lowest first: the average rating
    of each beside the average of what followed (and the same for the chance of arriving)."""
    out = []
    for part in np.array_split(np.argsort(rating, kind="stable"), k):
        row = {"n": int(len(part)), "rating": round(float(rating[part].mean()), 4), "war6": round(float(war6[part].mean()), 4)}
        if p is not None:
            row.update(chance=round(float(p[part].mean()), 4), reached=round(float(reached[part].mean()), 4))
        out.append(row)
    return out


def by_group(labels, rating: np.ndarray, war6: np.ndarray, p: np.ndarray, reached: np.ndarray, order=None) -> list:
    """The same comparison for each value of a label (level, age band, decade ...)."""
    labels = np.asarray(labels, dtype=object)
    out = []
    for g in (order if order is not None else sorted(set(labels))):
        m = labels == g
        if m.any():
            out.append({"group": g, "n": int(m.sum()), "rating": round(float(rating[m].mean()), 4),
                        "war6": round(float(war6[m].mean()), 4), "chance": round(float(p[m].mean()), 4),
                        "reached": round(float(reached[m].mean()), 4)})
    return out


def _rounded(model: dict, digits: int = 5) -> dict:
    return {part: {name: round(float(b), digits) for name, b in coef.items()} for part, coef in model.items()}


# ================================================================== the whole fit
def fit_all(rebuild: bool = False, say=lambda *a: None) -> dict:
    """Everything `python -m pipeline.fit_prospects` writes: {"prospects": the constants
    prospect_value.rate() reads, "_prospects_report": how they were fitted and how well they do}."""
    table = training_table(rebuild)
    say(f"  training table: {len(table):,} rows (mornings {FIRST_MORNING}-{LAST_MORNING})")
    pedigree = pedigree_table(rebuild)
    say(f"  pedigree table: {len(pedigree):,} rows (mornings {PEDIGREE_FIRST}-{PEDIGREE_LAST})")

    # ---- the stats model: the two curves, then the tables that read them (fitted out of fold)
    rows = training_rows(table)
    shape = base_shape()
    x = pv.inputs(rows, shape)
    shape = measure_shape(x, shape)
    played = np.nan_to_num(rows.s1_played.values.astype(float)) > 0
    shape["rate_mean"] = {s: round(float(np.nansum(rows[f"s1_{s}"].values[played]) / np.nansum(rows.s1_pa.values[played])), 5)
                          for s in ("hr", "sb")}
    x = pv.inputs(rows, shape)             # home-run and steal rates are pulled toward these usual rates
    prow = pedigree_rows(pedigree)
    shape["pedigree_typical_age"] = pedigree_typical_age(prow, shape)
    rated = x["has_line"] & ~np.isnan(x["is_pitcher"])
    model = fit_stats(rows, x, shape)
    reached, war6, who = rows.reached.values, rows.war6.values, rows.mlbam.values
    years_to = np.nan_to_num(rows.years_to.values)
    raw_p, raw_v, y = predict_stats(x, shape, model)
    raw_po, raw_vo, yo, which = out_of_fold(rows, x, shape)
    cal = fit_calibration(raw_po, raw_vo, reached, war6, who)
    po, vo, fold_cals = cross_calibrated(raw_po, raw_vo, which, reached, war6, who)
    p, v = pv.calibrate(raw_p, raw_v, cal)
    say(f"  stats model: {int(rated.sum()):,} rows, {rows.mlbam.nunique():,} players (mornings {TRAIN_FIRST}-{TRAIN_LAST}); "
        f"nobody is rated above {cal['value']['cap']:.1f} WAR if he arrives")

    # ---- in season
    base = in_season_base(table, shape, model, cal)
    lift, lift_report = fit_in_season(base)
    W = rows[[f"w{k}" for k in range(SPREAD)]].values
    deadline = in_season_frame(base, "to_date", DEADLINE)
    _, _, y_deadline = pv.lift_in_season(deadline.p.values, deadline.value.values, deadline.years.values,
                                         deadline.level.values, lift, pd.Timestamp(2001, *DEADLINE).dayofyear, True)
    spread = {"morning": fit_spread(y[rated], W[rated]),
              "in_season": fit_spread(y_deadline, deadline[[f"v{k}" for k in range(SPREAD)]].values)}

    # ---- the pedigree model
    pmodel = fit_pedigree(prow, shape)
    pkey, preached, pwar6 = prow.key.values, prow.reached.values, prow.war6.values
    raw_pp, raw_pv, _, pwhich = pedigree_out_of_fold(prow, shape, pkey)
    pcal = fit_calibration(raw_pp, raw_pv, preached, pwar6, pkey)
    pp, pvv, ped_cals = cross_calibrated(raw_pp, raw_pv, pwhich, preached, pwar6, pkey)
    say(f"  pedigree model: {len(prow):,} rows (mornings {PEDIGREE_TRAIN[0]}-{PEDIGREE_TRAIN[1]})")

    comps = {"stats": fit_comps((po * vo)[rated], reached[rated], war6[rated], COMP_EDGES),
             "pedigree": fit_comps(pp * pvv, preached, pwar6, PEDIGREE_COMP_EDGES)}
    usual = fit_usual(x, shape)
    usual["pedigree"] = fit_usual_pedigree(prow, shape)
    say("  the players the rating is used on ...")
    records = universe_records()
    unknown = fit_unknown(records)
    era = fit_era(_careers())
    moved = influence(rows, x, shape, model)
    say(f"  one player removed at a time: the largest change in any rating is {100 * moved['largest_change_any_rating']:.1f}%")

    consts = {
        "shape": shape,
        "stats": {role: _rounded(model[role]) for role in ("hitter", "pitcher")},
        "calibration": {"stats": cal, "pedigree": pcal},
        "in_season": lift,
        "spread": spread,
        "comps": comps,
        "usual": usual,
        "pedigree": _rounded(pmodel),
        "unknown": unknown,
        "era": era,
        "fitted_on": {"mornings": [TRAIN_FIRST, TRAIN_LAST], "pedigree_mornings": list(PEDIGREE_TRAIN),
                      "data_through": DATA_LAST, "full_season_war": FULL_SEASON_WAR},
    }
    # ---- the traded players: rated league-wide out of fold, then the reading fitted on all of them at once
    league = rate_universe(records, {"prospects": consts}, fold_models(table, shape, fold_cals),
                           pedigree_fold_models(pedigree, shape, ped_cals))
    consts["traded"], choice = fit_traded(league, era)
    u = read_universe(league, consts["traded"], era)
    consts["traded_usual"] = fit_traded_usual(u)
    S, SP = traded_sample(u, "stats"), traded_sample(u, "pedigree")
    # "players rated like him": bands of what rate() itself returns (the shipped reading)
    comps["traded"] = {
        "stats": fit_comps_rising(S.rating_ship.values, S.reached.values, S.war6.values, TRADED_COMP_EDGES),
        "pedigree": fit_comps_rising(SP.rating_ship.values, SP.reached.values, SP.war6.values, PEDIGREE_TRADED_COMP_EDGES)}
    one_trade = traded_influence(S, consts["traded"]["stats"], era)
    t = consts["traded"]["stats"]
    say(f"  traded players: {t['trades']:,} stats-era trades, form '{t['form']}' (chosen on blocks left out), "
        f"{consts['traded']['pedigree']['trades']:,} on the pedigree model; one trade removed at a time moves no "
        f"traded rating by more than {100 * one_trade['largest_change_any_rating']:.1f}%")
    got = reached > 0
    decade = np.array([f"{a}-{b}" for a, b in BLOCKS], dtype=object)[
        np.searchsorted([b for _, b in BLOCKS], rows.morning.values)]
    cohort = np.array([f"{a}-{b}" for a, b in BLOCKS], dtype=object)[which]
    idx = np.arange(len(S))
    report = {
        "what": ("war6 = chance he reaches the majors x WAR over his first six big-league seasons if he does; two "
                 "generalised linear models per role (hitters, pitchers) fitted on every minor leaguer with a line in "
                 "each season, each read through a short table measured out of fold (the value table stops at what "
                 "its best band delivered); for a minor leaguer in a trade, one more reading fitted on all trades at "
                 "once. research/prospects.md has the tables."),
        "table": {"rows": int(rated.sum()), "players": int(rows.mlbam.nunique()), "mornings": [TRAIN_FIRST, TRAIN_LAST],
                  "reached": round(float(reached.mean()), 4), "war6": round(float(war6.mean()), 4),
                  "war6_if_reached": round(float(war6[got].mean()), 4),
                  "regular_if_reached": round(float((war6[got] >= pv.REGULAR_WAR6).mean()), 4),
                  "star_if_reached": round(float((war6[got] >= pv.STAR_WAR6).mean()), 4)},
        "in_sample": accuracy(p * v, war6),
        "out_of_fold": {
            "how": "five blocks of seasons by cohort: a player belongs to the block of his first winter in the table "
                   "with all his rows, and is rated by curves and tables fitted on the other four blocks",
            **accuracy(po * vo, war6),
            "raw_scores_before_the_tables": accuracy(raw_po * raw_vo, war6),
            "highest_rating": round(float((po * vo).max()), 3), "highest_raw_score": round(float((raw_po * raw_vo).max()), 3),
            "reach_auc": round(auc(po, reached), 4), "reach_log_loss": round(log_loss(po, reached), 4),
            "years_to_mean_predicted_among_reached": round(float(yo[got].mean()), 3),
            "years_to_mean_actual_among_reached": round(float(years_to[got].mean()), 3),
            "years_to_correlation_among_reached": round(float(np.corrcoef(yo[got], years_to[got])[0, 1]), 4),
            "tenths": tenths(po * vo, war6, po, reached),
            "bands": top_bands(po * vo, war6, who, p=po, reached=reached),
            "bands_raw_scores": top_bands(raw_po * raw_vo, war6, who, p=raw_po, reached=reached),
            "by_cohort": by_group(cohort, po * vo, war6, po, reached, [f"{a}-{b}" for a, b in BLOCKS]),
            "by_block_of_seasons": by_group(decade, po * vo, war6, po, reached, [f"{a}-{b}" for a, b in BLOCKS]),
        },
        "traded": {
            "how": "stats-era trades for decision seasons to 2014, each rated by a fold that never saw the player and "
                   "read with a traded reading fitted without his block of decision seasons",
            "n": int(len(S)), "war6": round(float(S.war6.mean()), 4), "reached": round(float(S.reached.mean()), 4),
            "league_reading": {**accuracy(S.rating.values, S.war6.values), "chance": round(float(S.p.mean()), 4),
                               "bands": top_bands(S.rating.values, S.war6.values, idx, p=S.p.values, reached=S.reached.values,
                                                  pooled=True)},
            "traded_reading": {**accuracy(S.rating_traded.values, S.war6.values), "chance": round(float(S.p_traded.mean()), 4),
                               "bands_in_league_order": top_bands(S.rating_traded.values, S.war6.values, idx, p=S.p_traded.values,
                                                                  reached=S.reached.values, pooled=True, by=S.rating.values),
                               "bands": top_bands(S.rating_traded.values, S.war6.values, idx, p=S.p_traded.values,
                                                  reached=S.reached.values, pooled=True)},
            "one_trade_removed": one_trade,
            "form_choice": choice,
            "slices": traded_slices(S),
        },
        "in_season": {"days_measured": [f"{m:02d}-{d:02d}" for m, d in IN_SEASON_DATES],
                      "at_the_deadline": {k: lift_report[k]["08-01"] for k in lift_report},
                      "on_1_june": {k: lift_report[k]["06-01"] for k in lift_report}},
        "pedigree": {
            "table": {"rows": int(len(prow)), "players": int(prow.key.nunique()), "mornings": list(PEDIGREE_TRAIN),
                      "reached": round(float(preached.mean()), 4), "war6": round(float(pwar6.mean()), 4)},
            "out_of_fold": {**accuracy(pp * pvv, pwar6), "reach_auc": round(auc(pp, preached), 4),
                            "tenths": tenths(pp * pvv, pwar6, pp, preached),
                            "bands": top_bands(pp * pvv, pwar6, pkey, p=pp, reached=preached)}},
        "influence": moved,
        "unknown": "a player who could not be identified is given the average over every traded minor leaguer "
                   f"({unknown['n']} of them): the old flat value",
    }
    return {"prospects": consts, "_prospects_report": report}


def main() -> None:
    rebuild = "--rebuild" in sys.argv[1:]
    print("prospect rating ...")
    out = fit_all(rebuild, print)
    fit.save(out)
    r = out["_prospects_report"]["out_of_fold"]
    print(f"  out of fold: rated {r['mean_rating']:.3f} against {r['mean_war6']:.3f} WAR; correlation {r['correlation']:.3f}; "
          f"the top-rated tenth held {100 * r['top_tenth_share_of_war6']:.0f}% of the value; reach AUC {r['reach_auc']:.3f}")
    head = f"  {'band':<16}{'n':>7}{'rated':>8}{'delivered':>11}{'+/-':>7}{'apart':>7}{'apart (spread of the top tenth)':>34}"
    t = out["_prospects_report"]["traded"]
    for title, rows in (("every minor leaguer, out of fold", r["bands"]),
                        ("traded minor leaguers, league-wide reading", t["league_reading"]["bands"]),
                        ("traded minor leaguers, read as traded (the default)", t["traded_reading"]["bands"])):
        print(f"  {title}\n{head}")
        for b in rows:
            name = f"top {100 * b['to']:g}%" if b["from"] == 0 else f"{100 * b['from']:g}-{100 * b['to']:g}%"
            print(f"  {name:<16}{b['n']:>7,}{b['rating']:>8.2f}{b['war6']:>11.2f}{b['se']:>7.2f}{b['z']:>+7.1f}"
                  + (f"{b['z_pooled']:>+34.1f}" if "z_pooled" in b else ""))
    print(f"wrote 'prospects' and '_prospects_report' to {fit.OUT}")


if __name__ == "__main__":
    main()
