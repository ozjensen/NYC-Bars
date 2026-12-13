"""A club's situation on any date, from Retrosheet game logs.

`table().situation(team, date)` reports only what the standings page showed that
morning: record through the previous day, place in the division, games up or back of
a postseason spot under that season's format, and games left on the schedule.

How it is built (ported from the study in research/standings.md, which checked it
against Lahman: the final record matches in all 1,528 club-seasons 1966-2021):

  * One table per season holds every club on every morning from the first game to the
    morning after the last. A lookup is one array read.
  * A game counts from the day its result was KNOWN. A suspended game counts from the
    day it was finished, and a forfeit goes to the club it was awarded to
    (see sources.games()).
  * Games left = the schedule minus decisions so far. It is never counted from the
    games a club went on to play, because that would tell the model about rain-outs
    and strikes that had not happened yet. The schedule is the season's usual club
    total (162; 144 in 1995; 60 in 2020), each club's own total in 1972 (those games
    were cancelled before Opening Day), and an assumed 162 in 1981 and 1994, where the
    logs only hold the games that were played.
  * The postseason format (how many places, and how they are handed out) is worked
    out from Lahman's division-winner and wild-card flags, season by season: every rule
    of the form "k automatic places per division + n wild cards per league" is tried
    against the final standings and the one that reproduces the flagged clubs is kept.
    The format is a rule that was public before the season, so reading it from the
    season's own flags tells a decision nothing it could not have known.
  * Wild-card margin = games ahead of the club that would hold the last wild card if
    this club were not in the race. The division leaders are taken out first, and they
    are worked out again WITHOUT this club: a division leader's wild-card margin is its
    cushion if it lost the lead, so a leader one game up on a strong second-place club
    is not shown as one game from elimination.

Seasons where the standings on a given day did not mean what they usually mean are
marked odd=True, and in-season decisions from them are kept out of the game:
    1981  split season. Before the strike: ordinary standings. From the restart the
          race columns start again at 0-0 (the record shown stays the full-season one)
          and the four clubs that led at the stoppage are already in (`clinched`).
    1994  no postseason was played; standings use the format of 1995 (same divisions).
    2020  sixty games; the top two of each division went through plus two more.

Rule assumptions taken from general knowledge rather than read from the data (the same
ones the study lists): the 162-game schedule of 1981 and 1994; that clubs did not know
of the 1981 split before the strike; and the 2020 rule (the flags fit "top two per
division + 2" and "division winners + 5" equally well; the first is used).

Nothing here records how a season ENDED except `last_season()`, which is only ever
asked about seasons that were already over on the decision day.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import sources

ODD_SEASONS = {1981, 1994, 2020}
SPLIT_SEASONS = {1981}                       # two half-seasons, each with its own division winners
SCHEDULE_ASSUMED = {1981: 162, 1994: 162}    # rule assumption: the logs only hold the games that were played
OWN_TOTAL_SCHEDULE = {1972}                  # games cancelled before Opening Day: a club's schedule is what it played
FORMAT_TIEBREAK = {2020: (2, 2)}             # rule assumption: (automatic places per division, wild cards per league)
FORMAT_NOT_PLANNED = {2020}                  # a one-off format nobody planned on beforehand (see planning_format)
FULL_SCHEDULE = 162


@dataclass(frozen=True)
class Situation:
    team: str
    year: int
    w: int
    l: int
    games_left: int         # scheduled games not yet decided (never counted from games played later)
    div_place: int          # 1 = first (clubs level on games share a place)
    div_size: int
    div_margin: float       # games ahead of the next club if first, else minus games behind first
    wc_margin: float | None  # same idea for the last wild-card spot; None when there is no wild card
    margin: float           # distance from the postseason cut line by the better route (+ inside, - outside)
    n_wc: int
    odd: bool
    # --- added with the standings rebuild; every one has a default so older code and saved pools still load
    ties: int = 0           # games called level and replayed: they are not decisions and use up no schedule
    sched: int = FULL_SCHEDULE   # length of the schedule the race is run over
    share: float = 0.0      # postseason places / clubs under this season's format
    k_div: int = 1          # automatic places per division (2 in 2020, otherwise 1)
    half: int = 1           # 1981 only: 2 from the restart after the strike
    clinched: bool = False  # 1981 second half only: a first-half winner, already in

    @property
    def pct(self) -> float:
        return self.w / (self.w + self.l) if (self.w + self.l) else 0.5


# ---------------------------------------------------------------------------- formats
@dataclass(frozen=True)
class Format:
    year: int
    clubs: int          # clubs in the two leagues together
    n_div: int          # divisions per league
    k_div: int          # automatic places per division
    n_wc: int           # wild cards per league
    share: float        # postseason places / clubs: a club picked at random has this chance
    rules_ok: int       # how many candidate rules reproduce the flagged clubs (1 = no doubt; 0 = not testable)


def _kth_of_others(xs: np.ndarray, k: int) -> np.ndarray:
    """xs: [mornings, clubs]. For each club, the k-th best value among the OTHER clubs (1 = best)."""
    n = xs.shape[1]
    if k > n - 1:
        return np.full(xs.shape, -np.inf)
    s = -np.sort(-xs, axis=1)
    pad = np.full((xs.shape[0], 1), -np.inf)
    s = np.hstack([s, pad, pad])
    sk, sk1 = s[:, [k - 1]], s[:, [k]]
    return np.where(xs >= sk, sk1, sk)


def _league_margins(x: np.ndarray, div: np.ndarray, k_div: int, n_wc: int):
    """The race in one league. x: games over .500 (wins minus losses), [mornings, clubs];
    div: each club's division. Returns, per club and morning, all in games:

      first_margin  games ahead of the best other club in the division (minus = games behind):
                    what a standings page prints as the lead or as games behind
      div_margin    the same against the division's LAST automatic place (equal to
                    first_margin except in 2020, when the top two of each division went through)
      wc_margin     games ahead of the club that would hold the last wild card if this club
                    were not in the race (nan when the format has no wild card)
      rank          place in the division: 1 + the number of clubs strictly ahead
    """
    nd, n = x.shape
    first_margin = np.zeros((nd, n))
    div_margin = np.zeros((nd, n))
    rank = np.zeros((nd, n), int)
    divisions = np.unique(div)
    for d in divisions:
        idx = np.where(div == d)[0]
        xs = x[:, idx]
        first_margin[:, idx] = (xs - _kth_of_others(xs, 1)) / 2.0
        div_margin[:, idx] = (xs - _kth_of_others(xs, k_div)) / 2.0
        rank[:, idx] = 1 + (xs[:, None, :] > xs[:, :, None]).sum(axis=2)
    wc_margin = np.full((nd, n), np.nan)
    if n_wc > 0:
        for i in range(n):
            pool = []
            for d in divisions:
                # the division without club i: its automatic qualifiers come out, the rest go in the pool
                idx = np.array([j for j in np.where(div == d)[0] if j != i])
                s = -np.sort(-x[:, idx], axis=1)
                pool.append(s[:, k_div:])
            pool = -np.sort(-np.hstack(pool), axis=1)
            wc_margin[:, i] = (x[:, i] - pool[:, n_wc - 1]) / 2.0
    return first_margin, div_margin, wc_margin, rank


def _rule_violations(grp: pd.DataFrame, made: pd.Series, k_div: int, n_wc: int) -> int:
    """Flagged clubs the rule leaves strictly outside, plus unflagged clubs it puts strictly
    inside, judged on the final standings. Clubs level with the line are never violations:
    they were settled by tie-breakers the standings do not hold."""
    bad = 0
    for _, lg in grp.groupby("lg"):
        x = (lg.w - lg.l).values[None, :].astype(float)
        _, dm, wm, _ = _league_margins(x, lg["div"].values, k_div, n_wc)
        margin = np.fmax(dm, wm)[0]
        m = made.loc[lg.index].values
        bad += int((m & (margin < 0)).sum() + (~m & (margin > 0)).sum())
    return bad


@functools.lru_cache(maxsize=None)
def formats() -> dict:
    """year -> Format, for every season in the game logs (1966-2021).

    Nothing is assumed about eras. For each season every rule "k automatic places per
    division + n wild cards per league" that hands out the flagged number of places is
    tried against the final standings; the rule that puts no club on the wrong side is the
    format. Where two rules both fit (2020 only) FORMAT_TIEBREAK decides. 1994 has no flags
    (no postseason): it takes the rule of the next season with the same divisions. In 1981
    each half was a one-winner-per-division race."""
    t = sources.teams()
    years = sorted(int(y) for y in sources.games().year.unique())
    rows = {}
    for year in years:
        grp = t[t.year == year]
        has_div = grp["div"] != ""
        n_div = int(grp[has_div].groupby("lg")["div"].nunique().max()) if has_div.any() else 1
        made = (grp.div_win | grp.wc_win) if n_div > 1 else grp.lg_win
        q = int(made.sum() // 2)                 # places per league, as flagged
        cands = []
        if year not in SPLIT_SEASONS and q > 0:
            for k_div in range(1, 4):
                n_wc = q - k_div * n_div
                if n_wc >= 0:
                    cands.append((_rule_violations(grp, made, k_div, n_wc), k_div, n_wc))
        ok = [c for c in cands if c[0] == 0]
        best = min(cands) if cands else None
        if year in FORMAT_TIEBREAK and len(ok) > 1:
            best = [c for c in ok if (c[1], c[2]) == FORMAT_TIEBREAK[year]][0]
        rows[year] = dict(clubs=len(grp), n_div=n_div, rule=None if best is None else (best[1], best[2]),
                          rules_ok=len(ok), no_outcome=(q == 0))
    for year, r in rows.items():
        if r["no_outcome"]:                      # 1994: the rule of the next season with the same divisions
            nxt = min(y for y, o in rows.items() if y > year and o["n_div"] == r["n_div"] and not o["no_outcome"])
            r["rule"] = rows[nxt]["rule"]
        if year in SPLIT_SEASONS:                # 1981: each half is a one-winner race
            r["rule"] = (1, 0)
    out = {}
    for year, r in rows.items():
        k_div, n_wc = r["rule"]
        spots = k_div * r["n_div"] + n_wc        # per league
        out[year] = Format(year=year, clubs=r["clubs"], n_div=r["n_div"], k_div=int(k_div), n_wc=int(n_wc),
                           share=2.0 * spots / r["clubs"], rules_ok=r["rules_ok"])
    return out


def planning_format(season: int) -> Format:
    """The format a club planned on for `season`, and for the seasons after it, as far as it
    could know going in: that season's own format. Two exceptions. The 2020 format was
    improvised in the summer of 2020 and was a one-off, so the winter before it (and any look
    ahead from inside it) uses the 2019 format. A season outside the game logs uses the
    nearest season inside them."""
    f = formats()
    y = min(max(int(season), min(f)), max(f))
    while y in FORMAT_NOT_PLANNED and (y - 1) in f:
        y -= 1
    return f[y]


# ---------------------------------------------------------------------------- the daily table
@functools.lru_cache(maxsize=None)
def club_games() -> pd.DataFrame:
    """One row per club per game: year, team, date (the day the result was KNOWN), w, l, t."""
    g = sources.games()
    vis_w, home_w = sources.credited_wins(g)
    tie = ((vis_w == 0) & (home_w == 0)).astype(int)
    vis = pd.DataFrame({"year": g.year, "team": g.vis, "date": g.known, "w": vis_w, "l": home_w, "t": tie})
    home = pd.DataFrame({"year": g.year, "team": g.home, "date": g.known, "w": home_w, "l": vis_w, "t": tie})
    return pd.concat([vis, home], ignore_index=True).sort_values(["year", "team", "date"], kind="stable") \
        .reset_index(drop=True)


def season_schedule(year: int, cg: pd.DataFrame) -> dict:
    """team -> the number of games it was scheduled to play in `year`: what a club expected
    to play, not what it ended up playing. `cg` = that season's rows of club_games().

    A normal season: the most common club total of decisions (162; 144 in 1995; 60 in 2020).
    That total is only complete once the season is over, but it equals the schedule that was
    announced before it, which is the thing wanted here. 1972: each club's own total (the
    lost games were cancelled before Opening Day and never rescheduled). 1981 and 1994: an
    assumed 162, because the logs only hold the games that were played before the strikes."""
    dec = (cg.groupby("team").w.sum() + cg.groupby("team").l.sum()).astype(float)
    if year in SCHEDULE_ASSUMED:
        return {team: float(SCHEDULE_ASSUMED[year]) for team in dec.index}
    if year in OWN_TOTAL_SCHEDULE:
        return dec.to_dict()
    return {team: float(dec.mode().iloc[0]) for team in dec.index}


@functools.lru_cache(maxsize=None)
def schedule_lengths() -> dict:
    """season -> {team: scheduled games}, for every season in the game logs.

    Like formats(), this is a RULE that was public before the season, kept in one place
    and worked out once. The no-leak test holds this table and the format table fixed and
    replaces every later score with nonsense; the standings for the day must not move."""
    return {int(year): season_schedule(int(year), grp) for year, grp in club_games().groupby("year", sort=True)}


class _Season:
    """Every club on every morning of one season, as arrays shaped [mornings, clubs].

    Row 0 is the morning of the first game (every club 0-0); the last row is the morning
    after the last game (the final standings). Row i counts only games whose result was
    known before that morning. `schedule` (team -> scheduled games) is passed in rather
    than worked out here so that a check can rebuild a season from only the games known
    before a date and confirm that the line for that date does not change."""

    def __init__(self, year: int, cg: pd.DataFrame, teams: pd.DataFrame, fmt: Format, schedule: dict | None = None):
        tm = teams[teams.year == year].sort_values(["lg", "div", "team"]).reset_index(drop=True)
        self.year, self.fmt = year, fmt
        self.clubs = list(tm.team)
        self.col = {c: i for i, c in enumerate(self.clubs)}
        self.schedule = season_schedule(year, cg) if schedule is None else schedule
        self.first, last = cg.date.min(), cg.date.max()
        self.dates = pd.date_range(self.first, last + pd.Timedelta(days=1), freq="D")
        nd, n = len(self.dates), len(self.clubs)
        self.days = nd
        di = (cg.date - self.first).dt.days.values + 1       # a result shows from the next morning
        ti = cg.team.map(self.col).values.astype(int)
        cum = {}
        for name in ("w", "l", "t"):
            a = np.zeros((nd, n))
            np.add.at(a, (di, ti), cg[name].values)
            cum[name] = a.cumsum(axis=0)
        W, L = cum["w"], cum["l"]
        sched = np.array([float(self.schedule[c]) for c in self.clubs])
        half = np.ones(nd, int)
        clinched = np.zeros((nd, n), bool)
        Wr, Lr = W, L                                        # the record the race is decided on
        sched_r = np.tile(sched, (nd, 1))
        if year in SPLIT_SEASONS:
            played = np.sort(cg.date.unique())
            gap = (pd.Series(played).diff().dt.days.fillna(0)).values
            resume = pd.Timestamp(played[int(gap.argmax())])     # first game after the longest break
            r0 = int((resume - self.first).days)                 # the morning of the restart: the race is 0-0
            half = np.where(np.arange(nd) >= r0, 2, 1)
            second = half[:, None] == 2
            Wr = np.where(second, W - W[r0], W)
            Lr = np.where(second, L - L[r0], L)
            # second half: what was left of the schedule was simply played out
            sched_r = np.where(second, (W[-1] + L[-1]) - (W[r0] + L[r0]), sched_r)
            # first-half winners (already in) = the clubs leading their divisions at the stoppage
            x0 = W[r0] - L[r0]
            for _, idx in tm.groupby(["lg", "div"]).groups.items():
                idx = np.array(list(idx))
                clinched[r0:, idx[np.argmax(x0[idx])]] = True
        x = Wr - Lr
        first_margin, div_margin, wc_margin = np.zeros((nd, n)), np.zeros((nd, n)), np.zeros((nd, n))
        rank = np.zeros((nd, n), int)
        div_size = np.zeros(n, int)
        for lg in tm.lg.unique():
            idx = np.where(tm.lg.values == lg)[0]
            dv = tm["div"].values[idx]
            fm, dm, wm, rk = _league_margins(x[:, idx], dv, fmt.k_div, fmt.n_wc)
            first_margin[:, idx], div_margin[:, idx], wc_margin[:, idx], rank[:, idx] = fm, dm, wm, rk
            for d in np.unique(dv):
                div_size[idx[dv == d]] = int((dv == d).sum())
        self.w, self.l, self.t = W.astype(int), L.astype(int), cum["t"].astype(int)
        self.gl = np.maximum(sched_r - (Wr + Lr), 0.0).astype(int)
        self.sched = sched_r.astype(int)
        self.half, self.clinched = half, clinched
        self.rank, self.div_size = rank, div_size
        self.first_margin, self.div_margin, self.wc_margin = first_margin, div_margin, wc_margin
        self.margin = np.fmax(div_margin, wc_margin)         # the better of the two routes
        self.lg, self.div = tm.lg.values, tm["div"].values

    def day(self, date: pd.Timestamp) -> int:
        """Row for the morning of `date`. Before the first game: 0-0. After the last: the final standings."""
        return int(min(max((date.normalize() - self.first).days, 0), self.days - 1))


class Standings:
    def __init__(self):
        t = sources.teams()
        self._teams = t
        self._formats = formats()
        self.div = {(r.year, r.team): (r.lg, r.div) for r in t.itertuples(index=False)}
        self.final = {(r.year, r.team): (int(r.w), int(r.l), int(r.g)) for r in t.itertuples(index=False)}
        self.n_wc = {y: f.n_wc for y, f in self._formats.items()}
        cg = club_games()
        self._games = {int(y): grp for y, grp in cg.groupby("year", sort=True)}
        self.clubs = {y: sorted(grp.team.unique()) for y, grp in self._games.items()}
        self._seasons: dict = {}
        self._last: dict = {}

    def season(self, year: int) -> _Season | None:
        """That season's daily table (built the first time it is asked for, then kept)."""
        if year not in self._seasons:
            self._seasons[year] = (_Season(year, self._games[year], self._teams, self._formats[year],
                                           schedule=schedule_lengths()[year])
                                   if year in self._games else None)
        return self._seasons[year]

    def record(self, team: str, date: pd.Timestamp):
        """(wins, losses, scheduled games left) on the morning of `date`, in date's calendar year."""
        s = self.season(date.year)
        if s is None or team not in s.col:
            return None
        i, j = s.day(date), s.col[team]
        return int(s.w[i, j]), int(s.l[i, j]), int(s.gl[i, j])

    def situation(self, team: str, date: pd.Timestamp) -> Situation | None:
        """The club's standings line on the morning of `date` (record through the previous day)."""
        year = date.year
        s = self.season(year)
        if s is None or team not in s.col:
            return None
        i, j = s.day(date), s.col[team]
        wc = s.wc_margin[i, j]
        return Situation(team=team, year=year, w=int(s.w[i, j]), l=int(s.l[i, j]), games_left=int(s.gl[i, j]),
                         div_place=int(s.rank[i, j]), div_size=int(s.div_size[j]),
                         div_margin=float(s.first_margin[i, j]),
                         wc_margin=None if np.isnan(wc) else float(wc), margin=float(s.margin[i, j]),
                         n_wc=s.fmt.n_wc, odd=year in ODD_SEASONS, ties=int(s.t[i, j]), sched=int(s.sched[i, j]),
                         share=float(s.fmt.share), k_div=s.fmt.k_div, half=int(s.half[i]),
                         clinched=bool(s.clinched[i, j]))

    def last_season(self, team: str, year: int) -> dict | None:
        """Final record and finish for `team` in completed season `year` (franchise moves are
        followed by Retrosheet code, so a relocated club may have no prior line)."""
        key = (team, int(year))
        if key not in self._last:            # looked up once per club-season, then remembered
            t = self._teams
            row = t[(t.year == year) & (t.team == team)]
            if row.empty:
                self._last[key] = None
            else:
                r = row.iloc[0]
                size = int(((t.year == year) & (t.lg == r.lg) & (t["div"] == r["div"])).sum())
                self._last[key] = {"year": int(year), "w": int(r.w), "l": int(r.l), "g": int(r.g),
                                   "rank": int(r["rank"]), "div_size": size,
                                   "playoffs": bool(r.div_win or r.wc_win), "pennant": bool(r.lg_win),
                                   "title": bool(r.ws_win)}
        line = self._last[key]
        return None if line is None else dict(line)     # a fresh copy each time, so callers cannot change the stored one


@functools.lru_cache(maxsize=None)
def table() -> Standings:
    return Standings()


@functools.lru_cache(maxsize=None)
def daily_frame() -> pd.DataFrame:
    """The whole daily table as one long frame: a row per club per morning, 1966-2021 (about
    275,000 rows, a few seconds to build). Used to fit the playoff-odds constants (fit.py)
    and for checks. Columns: year, date, team, day (0 = Opening-Day morning), final (the
    morning after the last game), w, l, t, gl (scheduled games left), sched, half, clinched,
    div_rank, div_size, first_margin, div_margin, wc_margin, margin, k_div, n_wc, share."""
    S = table()
    frames = []
    for year in sorted(S._games):
        s = S.season(year)
        nd, n = s.days, len(s.clubs)
        rep = lambda v: np.tile(np.asarray(v), (nd, 1)).ravel()      # noqa: E731
        frames.append(pd.DataFrame({
            "year": year, "date": np.repeat(s.dates.values, n), "team": rep(s.clubs),
            "day": np.repeat(np.arange(nd), n), "final": np.repeat(np.arange(nd) == nd - 1, n),
            "w": s.w.ravel(), "l": s.l.ravel(), "t": s.t.ravel(), "gl": s.gl.ravel(), "sched": s.sched.ravel(),
            "half": np.repeat(s.half, n), "clinched": s.clinched.ravel(),
            "div_rank": s.rank.ravel(), "div_size": rep(s.div_size),
            "first_margin": s.first_margin.ravel(), "div_margin": s.div_margin.ravel(),
            "wc_margin": s.wc_margin.ravel(), "margin": s.margin.ravel(),
            "k_div": s.fmt.k_div, "n_wc": s.fmt.n_wc, "share": s.fmt.share,
        }))
    return pd.concat(frames, ignore_index=True)


@functools.lru_cache(maxsize=None)
def franchise_prev() -> dict:
    """(year, team) -> the same franchise's Retrosheet code the season before (handles moves and renames)."""
    t = sources.teams()
    by = {(r.year, r.franch): r.team for r in t.itertuples(index=False)}
    return {(r.year, r.team): by.get((r.year - 1, r.franch)) for r in t.itertuples(index=False)}


# ---------------------------------------------------------------------------- payroll
PAYROLL_MIN_ROWS = 0.70       # of that season's median number of salary rows per club
PAYROLL_MIN_COVERAGE = 0.60   # share of the club's player-games played by men with a salary row


@functools.lru_cache(maxsize=None)
def payroll_table() -> pd.DataFrame:
    """One row per club-season in Lahman's salary list (1985-2016): payroll (the sum of the
    club's salary rows), players (how many rows), rank (1 = highest), clubs, and two
    measures of how whole the list is:

      coverage  share of the club's player-games played by men who have a salary row for it
      thin      fewer than 70% of that season's median number of rows, or coverage under
                0.60. The total is then missing real money and the rank must not be shown.
    """
    s = sources.salaries()
    g = s.groupby(["year", "team"]).salary.agg(payroll="sum", players="size").reset_index()
    g = g.sort_values(["year", "payroll"], ascending=[True, False], kind="stable").reset_index(drop=True)
    g["rank"] = g.groupby("year").cumcount() + 1
    g["clubs"] = g.groupby("year").team.transform("size")
    g["median_players"] = g.groupby("year").players.transform("median")
    ap = sources.appearances()
    ap = ap[(ap.year >= g.year.min()) & (ap.year <= g.year.max())][["pid", "year", "team", "G_all"]]
    ap = ap.merge(s[["pid", "year", "team"]].drop_duplicates().assign(has=1), on=["pid", "year", "team"], how="left")
    cov = ap.assign(cg=ap.G_all * ap.has.fillna(0)).groupby(["year", "team"]).agg(cg=("cg", "sum"), g=("G_all", "sum")).reset_index()
    cov["coverage"] = cov.cg / cov.g
    g = g.merge(cov[["year", "team", "coverage"]], on=["year", "team"], how="left")
    g["thin_rows"] = g.players < PAYROLL_MIN_ROWS * g.median_players
    g["thin"] = g.thin_rows | (g.coverage < PAYROLL_MIN_COVERAGE)
    return g


@functools.lru_cache(maxsize=None)
def payroll_ranks() -> dict:
    """(year, team) -> (rank, clubs, payroll) from Lahman salaries, 1985-2016 only.

    Club-seasons whose salary list is too thin to trust (see payroll_table) have NO entry:
    their total is missing real money, so no rank is given for them. The other clubs keep
    their place among all the clubs of that season."""
    p = payroll_table()
    return {(int(r.year), r.team): (int(r.rank), int(r.clubs), float(r.payroll))
            for r in p.itertuples(index=False) if not r.thin}


@functools.lru_cache(maxsize=None)
def payroll_ranks_opening_day() -> dict:
    """The same, for a season still being played. `coverage` counts games over the WHOLE season,
    which a decision made in June cannot know, so here a list is thin on its row count alone
    (the salary list is an Opening-Day list). Used only for in-season decisions."""
    p = payroll_table()
    return {(int(r.year), r.team): (int(r.rank), int(r.clubs), float(r.payroll))
            for r in p.itertuples(index=False) if not r.thin_rows}
