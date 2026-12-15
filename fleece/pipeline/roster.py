"""The club depth chart: who a club had on a date, where each man fits, and what a
change is worth to THIS club.

Why this exists. grade.py values every player against a generic replacement player, so
a shortstop is worth the same to a club with a star at short as to a club with a hole
there. Real front offices trade from surplus to fill needs. This module is the layer
that knows the difference. It is not yet wired into the grade or the cards.

IMPORTANT: this module is on the decision side of the wall. It must never import
outcomes.py, realized.py or roster_fit.py, and nothing in a chart for date D may come
from D or later. tests/test_roster.py rebuilds charts and trade values with the future
destroyed and checks they do not change. What a chart for date D is built from:

  * completed seasons only (every season that was over before D) for results, playing
    time and games by position;
  * transactions dated before D. A date known only to the month counts from the first
    day of the NEXT month; one known only to the year counts once that season has begun;
  * games played before D, and only these, for the calendar (season_point()): whether a
    season is under way, how many games the clubs have played, how many are still to
    come. Games to come are an estimate from earlier seasons (the day of the year the
    last five seasons ended, their games per day), never read off the season itself, so
    a strike that had not happened yet (1981, 1994) cannot reach a chart. (seasons.py
    and projection.py, which this module may not change, still read a season's length
    off the whole game log, so grade.py's OWN numbers for a move dated inside 1981
    before play resumed, or inside 1994, know about the strike. The project's decision:
    the pool stage keeps those in-season decisions out of the game. Nothing fitted here
    depends on them: every constant is fitted on Opening Day charts and winter moves);
  * the STARTING LINEUPS of games played before D this season (Retrosheet game logs,
    which are daily): who started where for each club, and who started on the mound.
    This is the only thing a chart knows about the season in progress, and every line of
    it is dated. It tells the chart who the regulars are right now, which men have not
    started a game lately (hurt, retired, sent down: 'idle'). It says nothing about how WELL anybody has played: the WAR and
    appearance tables are season totals and cannot be dated, so they are never read for
    a season in progress. One exception, the same one grade.py makes:
      - a player who is part of the move being valued and really changes clubs that day:
        his line with the club he is leaving ended that day, so it is dated, and it is
        read through players.py exactly as grade.py reads it. Both clubs must be given:
        in season a bare player id is an ERROR (it was once silently misread), and a
        what-if about a man who is not moving must say so with Piece(moving=False).
    No season-total row of the season in progress is read for anybody else, a man who
    debuted this season included (see step 3).

Public API (full signatures in research/roster.md, section 11)
----------
  season_point(date)                       -> Cal            the calendar as known that morning
  members(team, date)                      -> list[Member]   the organisation's big leaguers that morning
  where(pid, date)                         -> str | None     the franchise holding a player that morning
  chart(team, date, consts=None)           -> DepthChart     slots, units, league ranks, strengths, weaknesses
  league(team_or_league, date, consts=None)-> dict           every club of that league on that date: code -> DepthChart
  marginal(team, date, add=(), remove=(), consts=None, earlier_add=(), earlier_remove=(), also=()) -> Marginal
                                                             what a change is worth to this club, the new way
                                                             and the old way, with who displaces whom
  Piece(...)                               a player in a move when more than his id is needed
  mover_projection(pid, date, from_team, to_team, consts=None) -> list
                                                             the projection of a man changing clubs, on this
                                                             module's calendar (for grade.py to use in season)
  same_day(team, date)                     -> list           the club's other moves dated that very day (NOT used
                                                             by any chart: for the caller to pass as earlier_*)

How a chart is built (the constants are fitted in pipeline/roster_fit.py; the evidence
for every choice is research/roster.md, written by research/roster.py)
  1. members(): start from each man's last big-league club in a completed season, then
     walk his transactions up to the date. Men released or granted free agency are out
     until someone signs them. A man with no big-league game for two full seasons, and
     no move since, is dropped as stale. The dead are dropped.
  2. Every member gets the pipeline's own projection (projection.py) from completed
     seasons: this season, next season, the one after. In season, "this season" is the
     share of the games still to come.
  3. Hitters are dealt into the lineup.
     OUT OF SEASON (and until a club has played ten games): the deal that maximises
     projected wins, with every man kept at the position he played most last season
     unless moving him gains the club more than a fitted margin. A man may play, at full
     value, any position where he has at least 15 games and a tenth of his games in the
     field over the last three completed seasons (and his main position); at a discount,
     a position down the defensive spectrum from one of those (never up it); and DH at
     a discount unless he is a DH already. A man who did not play real time in the
     majors last season (50 plate appearances or 20 innings; 200 or 60 for a man of 40
     or more) holds no regular place: a hitter counts with the end of the bench, a
     starter queues behind every starter who did.
     IN SEASON: the lineups decide. The first string is the lineup that accounts for the
     most starts over the club's last twenty games, each man at a position he started in
     them; where two lineups account for equally many, the better projection wins; a
     position nobody on the club started goes to a man who could play it. A man arriving
     in a move claims his own position as if he had started all twenty. A man who has
     been with the club all through those twenty games and has not started one is
     'idle': he holds no place and counts with the end of the bench.
     A DEBUTANT (no big-league game before the season in progress) holds no place at
     all and adds nothing: he is listed in DepthChart.debutants, flagged 'debuted this
     season', never first string, never named as displaced or next up. (The project's
     decision after the independent review: nothing dated says how good he is. A flag
     at a position he has been starting at is withheld.)
  4. What each place is worth:
       a position    its first-string man. (History: what a club gets AT a position
                     follows the first man; the backup dealt there adds nothing that can
                     be measured at that position.)
       the bench     second strings, third strings and the rest, each at the share of
                     his projection that history shows such a man delivering for his
                     club, relative to a regular. The bench is a unit of its own and
                     part of the lineup.
       the rotation  five places and the spares behind them, by place in the queue. In
                     season the men who have started lately come first and the idle last.
       the bullpen   relievers by place in the queue
     So moving a regular to the bench costs the club (1 - bench weight) of his
     projection: that is the whole mechanism by which a star is worth less to a club
     that already has one at his position.
  5. Every slot and unit is ranked against the other clubs of the league on the same
     date, built the same way (a club with fewer than fifteen men, an expansion club
     before its draft, is left out). Top quarter of the league = a strength, bottom
     quarter = a weakness, EXCEPT that a flag is withheld (Standing.held says why) when
     the chart itself is the reason: the club has a better man of that position who is
     not the one the chart has there (he is dealt to another position, or the lineups
     show another man starting ahead of him) and who would not be weak; the man holding
     a 'strong' position is not at his usual position (it is neither his main position
     nor one he played twenty games at last season nor one he has been starting at);
     the man there has no completed season to judge him by; or a debutant has been
     starting there. Every flag of a chart drawn IN SEASON carries soft=True (the chart
     cannot see injuries or how anybody is playing this season), and so do the bullpen,
     bench and DH flags at any time: show soft flags quietly.
  6. marginal() builds the club twice, without the change and with it, and reports the
     difference by unit and season, next to the old way (the players' own projections
     added up). How much of each unit's change should be believed is fitted too:
       squeeze   the share of the chart's cost of crowding that the record shows being
                 paid, counting both men (the newcomer and the man he pushes aside)
                 wherever they went on to play: an incumbent who is moved on is not
                 lost wins. For hitters every reading points the way the chart says and
                 none is pinned down (research/roster.md gives the range, and says
                 whether zero can be ruled out); for pitchers it cannot be tested
                 with this design, so pitchers are counted the old way;
       fade      how much of a chart's edge is still there one and two seasons on;
       in_season_share   one stated number (0.5: a judgment call, not fitted) that
                 scales the share for a move made IN SEASON, where the test cannot be
                 run and the chart cannot see injuries or this season's form.
     share = squeeze x fade (x in_season_share in season), and the blend is
     share x chart + (1 - share) x old, unit by unit. `chart` is always reported
     unblended as well. Marginal.units gives the old number, the chart number and the
     blend unit by unit: quote those, never the three totals side by side.
  7. Names. Every man a story can name carries `printable`: True only if he is in the
     move, or was acquired on a dated move, or played real time in the majors last
     season. A screen should print no other name (he may be retired, hurt or in the
     minors: the data cannot say).
"""
from __future__ import annotations

import bisect
import dataclasses
import datetime
import functools
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from . import metric, players, projection, seasons, sources

HORIZONS = 3                         # this season, next season, the one after
PROJ_SEASONS = 5                     # seasons of projection kept on each man (the study looks further out than the chart)
FIELD = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF")
POS_COLS = (("G_c", "C"), ("G_1b", "1B"), ("G_2b", "2B"), ("G_3b", "3B"), ("G_ss", "SS"),
            ("G_lf", "LF"), ("G_cf", "CF"), ("G_rf", "RF"), ("G_dh", "DH"))
POS_LABELS = tuple(l for _, l in POS_COLS)
ROTATION_SLOTS = 5
BULLPEN_SLOTS = 7                    # relievers a club carries (the study shows where the queue stops counting)
STRINGS = 3                          # first string, a backup, a third man
UNITS = ("lineup", "bench", "rotation", "bullpen", "club")     # the bench is part of the lineup

# ---- membership rules (see members()) ----
MAX_GAP = 1          # seasons a man may miss entirely and still count: 1 = he played in one of the last two
#                      completed seasons, or the club acquired him since. Chosen in research/roster.md.
MIN_MEMBERS_RANKED = 15   # a club with fewer men than this (an expansion club before its draft) is not ranked

# ---- eligibility rules (see _eligibility()) ----
ELIG_SEASONS = 3     # completed seasons of games by position that are read
ELIG_MIN_GAMES = 15  # games at a position over those seasons to be trusted there at full value ...
ELIG_MIN_SHARE = 0.10   # ... and at least this share of his games in the field
HOME_MIN_GAMES = 20  # a man's own position is where he played most LAST season, if he played this many games
#                      in the field; otherwise where he played most over the last two seasons (players.py)

# ---- real playing time (see _real_time(); the evidence is research/roster.md, section 1g) ----
REAL_PA = 50         # 'real time' in the majors in the last completed season: this many plate appearances ...
REAL_OUTS = 60       # ... or this many outs pitched (20 innings). Below it a man holds no regular place
OLD_AGE = 40         # from this age (in the chart's season) the floor is higher:
OLD_REAL_PA = 200    # ... this many plate appearances ...
OLD_REAL_OUTS = 180  # ... or 60 innings
# The defensive spectrum: a man trusted at the key may cover the listed positions without having played
# them, at a discount (constants: off_position). These are the moves the record shows clubs really make
# (research/roster.md, section 2, lists how often each happens, and shows that the chart predicts no better
# with moves UP the spectrum allowed as well); a first baseman is not asked to play shortstop.
SPECTRUM = {
    "SS": ("2B", "3B"),
    "2B": ("3B",),
    "3B": ("1B",),
    "CF": ("LF", "RF"),
    "LF": ("RF", "1B"),
    "RF": ("LF", "1B"),
    "C": ("1B",),
    "1B": (),
    "DH": (),
}

# ---- the calendar (see season_point()) ----
CAL_LOOKBACK = 5         # completed seasons behind the estimate of when a season ends and how many games a day
SEASON_OVER_IDLE = 3     # a season is over once no game has been played for more than this many days ...
SEASON_OVER_MARGIN = 7   # ... and the date is within this many days of the usual last day, or past it
FULL_SEASON = 162.0      # the scale projection.py works in

# ---- dated lineups, read only for the season in progress (see _with_usage()) ----
WINDOW = 20          # the club's last WINDOW games before the date say who is playing where (fitted: roster.md 7)
MIN_GAMES = 10       # until a club has played this many games this season its lineups are not read
HOME_STARTS = 10     # with this many starts this season a man's own position is where he has started most
ELIG_STARTS = 5      # starts at a position this season to be trusted there at full value
SWING_STARTS = 2     # a reliever with this many starts in the window is in the rotation
STARTER, RELIEF = "P", "p"     # lineup marks: started on the mound / was the pitcher of record without starting
_POS_NUM = {2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "LF", 8: "CF", 9: "RF", 10: "DH"}


# ---- the designated hitter ----
# American League from 1973, both leagues from 2022. The appearance file shows the National League also
# used it in 2020, but that rule came after that winter's decisions were made and no in-season 2020
# decision is in the game, so a 2020 NL chart has no DH slot (a judgement call, listed in the study).
# research/roster.md prints DH games per club by league and season from the appearance file.
def has_dh(lg: str, season: int) -> bool:
    return (lg == "AL" and season >= 1973) or season >= 2022


# ---- what a strength or a weakness is ----
FLAG_SHARE = 0.25    # top / bottom quarter of the league (3 of 12 clubs, 4 of 14, 15 or 16)
# Flags too weak to lean on (research/roster.md, section 5): the chart is no better than the league average at
# saying which bullpens will be good, it is worse than adding up projections at designated hitter, and the
# bench has nothing it can be checked against. Show these softly or not at all.
SOFT_FLAGS = frozenset({"DH", "RP", "bullpen", "bench"})
# Why a flag the ranks would give is withheld (Standing.held):
HELD_OWN_MAN = "better man of his own"      # weakness: the club's best man OF that position is not the one the chart has
#                                             there (he is playing another position, or the lineups show another man
#                                             starting ahead of him) and he would not be a weakness
HELD_BORROWED = "not his usual position"    # strength: the man there is not at the position he plays
HELD_NO_RECORD = "no record"                # either: the man there has no completed season to judge him by
HELD_THIN = "thin roster"                   # the club has too few men to rank (an expansion club before its draft)
HELD_DEBUTANT = "a debutant is starting there"   # either: a man who debuted this season (he holds no place on the
#                                             chart) has started at least half of the club's last games at the position
DEBUT_FLAG = "debuted this season"
# The project's decision after the review: in an in-season chart a man with no big-league game before the
# season in progress holds no place and adds nothing. True would seat such a man from the dated lineups
# (role and position from the games he has started, the projection of a man with no record); that path is
# kept and tested, but it is not the decided behaviour.
DEBUTANTS_HOLD_PLACES = False
IN_SEASON_SHARE = 0.5    # stated, not fitted: see share_at()

# ---- the fitted constants, with stand-ins used only until roster_fit has run ----
DEFAULTS = {
    "lineup": {"w": [1.0, 0.75, 0.5], "rest": 0.2},
    "rotation": {"a": [1.0, 1.0, 1.0, 1.0, 0.9, 0.75, 0.75, 0.75, 0.5, 0.5], "rest": 0.1},
    "bullpen": {"b": [1.0, 1.0, 1.0, 0.9, 0.9, 0.9, 0.9, 0.65, 0.65, 0.65], "rest": 0.6},
    "off_position": 0.85,
    "home_margin": 0.5,
    "fade": {"lineup": [1.0, 0.8, 0.65], "rotation": [1.0, 0.75, 0.6], "bullpen": [1.0, 0.55, 0.45]},
    "squeeze": {"lineup": 0.65, "rotation": 0.0, "bullpen": 0.0},
    "in_season_share": IN_SEASON_SHARE,
}
_CONSTS_FILE = Path(__file__).resolve().parent / "constants.json"

TO_TYPES = frozenset({"T", "Tp", "Tn", "Tr", "Tv", "P", "Pr", "Pv", "W", "Wf", "Wr", "Wv", "D", "Df", "Dm", "Dr",
                      "X", "Xe", "Xm", "Xp", "Xr", "C", "Cr", "A", "L", "Lr", "U", "F", "Fo", "Fb", "Fc", "Ds",
                      "J", "Jr", "M", "Mr", "V", "Zr"})
OUT_TYPES = frozenset({"R", "Fg", "Z", "Fv", "Vg"})
HOW = {"T": "trade", "Tp": "trade", "Tn": "sent back (refused to report)", "Tr": "sent back after a trade",
       "Tv": "trade voided", "P": "purchase", "Pr": "sent back after a purchase", "Pv": "purchase voided",
       "W": "waiver claim", "Wf": "waiver claim", "Wr": "sent back after a waiver claim", "Wv": "waiver claim voided",
       "D": "Rule 5 draft", "Df": "first-year draft", "Dm": "minor-league draft", "Dr": "returned after the Rule 5 draft",
       "X": "expansion draft", "Xe": "expansion draft", "Xm": "expansion draft", "Xp": "expansion draft",
       "Xr": "returned after the expansion draft", "C": "conditional deal", "Cr": "returned after a conditional deal",
       "A": "assigned", "L": "loan", "Lr": "returned from loan", "U": "unknown transaction", "F": "free-agent signing",
       "Fo": "free-agent signing", "Fb": "free-agent signing", "Fc": "free-agent compensation pick",
       "Ds": "special draft", "J": "jumped", "Jr": "returned", "M": "working agreement",
       "Mr": "working agreement ended", "V": "assigned by the league", "Zr": "came out of retirement"}


# =============================================================================== constants
@functools.lru_cache(maxsize=None)
def _file_consts() -> dict:
    return json.loads(_CONSTS_FILE.read_text()) if _CONSTS_FILE.exists() else {}


def _resolve(consts: dict | None) -> tuple:
    """(whole constants dict, roster constants, a hashable key for caches)."""
    consts = _file_consts() if consts is None else consts
    rc = consts.get("roster") or DEFAULTS
    key = json.dumps({"r": rc, "p": consts.get("projection")}, sort_keys=True)
    _CONSTS_BY_KEY[key] = consts
    return consts, rc, key


_CONSTS_BY_KEY: dict = {}


# =============================================================================== clubs
@functools.lru_cache(maxsize=None)
def _clubs() -> dict:
    """Club codes, franchises and leagues from Lahman's Teams table."""
    t = sources.teams()
    fr = dict(zip(t.team, t.franch))
    code = {(int(y), f): c for y, f, c in zip(t.year, t.franch, t.team)}
    lg = {(int(y), f): l for y, f, l in zip(t.year, t.franch, t.lg)}
    years = sorted(set(int(y) for y in t.year))
    by_year: dict = {}
    for (y, f), l in lg.items():
        by_year.setdefault((y, l), []).append(f)
    return {"fr": fr, "code": code, "lg": lg, "last": years[-1], "first": years[0], "by_year": by_year,
            "known": set(fr) | set(fr.values())}


def franchise(team: str) -> str:
    """The franchise a club code belongs to (Montreal and Washington are one franchise). A name that
    is not a major-league club (a Japanese or Mexican club in the transaction file) is its own 'franchise'."""
    return _clubs()["fr"].get(team, team)


def _season_key(season: int) -> int:
    c = _clubs()
    return min(max(season, c["first"]), c["last"])


def code_in(fr: str, season: int) -> str | None:
    """The franchise's club code in a season (None if it did not exist)."""
    return _clubs()["code"].get((_season_key(season), fr))


def league_of(team: str, season: int) -> str | None:
    return _clubs()["lg"].get((_season_key(season), franchise(team)))


def league_clubs(lg: str, season: int) -> list:
    """Franchises in a league in a season."""
    return sorted(_clubs()["by_year"].get((_season_key(season), lg), []))


def _club(team: str, season: int) -> str:
    """The franchise of a club code, or an error if it is not a major-league club in that season."""
    fr = franchise(team)
    if code_in(fr, season) is None:
        raise ValueError(f"{team!r} is not a major-league club in the {season} season")
    return fr


# =============================================================================== the calendar
def _ymd(d: pd.Timestamp) -> int:
    return d.year * 10000 + d.month * 100 + d.day


def _date(i: int) -> datetime.date:
    return datetime.date(i // 10000, (i // 100) % 100, i % 100)


@dataclass(frozen=True)
class Cal:
    """The calendar as it could be known on the morning of a date, from games played BEFORE it."""
    season: int          # the season the date belongs to (a December date belongs to next season)
    in_season: bool
    frac_left: float     # share of this season's games still to come (1.0 out of season)
    last_season: int     # the most recent completed season
    played: float        # games the typical club has played this season before the date (0 out of season)
    to_come: float       # games it is expected still to play: days to the usual last day x the usual games a day
    scale: float         # 162 / (played + to_come): turns a line to date into 162-game terms (1.0 out of season)
    opened: bool         # a game of the date's own calendar year has already been played

    @property
    def frac_played(self) -> float:
        return 1.0 - self.frac_left


@functools.lru_cache(maxsize=None)
def _game_days() -> dict:
    """year -> (day of every game, once for each club in it, sorted; the club, aligned)."""
    g = sources.games()
    day = (g.date.dt.year * 10000 + g.date.dt.month * 100 + g.date.dt.day).values.astype(np.int64)
    year, vis, home = g.year.values, g.vis.values, g.home.values
    out = {}
    for y in np.unique(year):
        m = year == y
        d = np.concatenate([day[m], day[m]])
        t = np.concatenate([vis[m], home[m]])
        o = np.argsort(d, kind="stable")
        out[int(y)] = (d[o], t[o])
    return out


@functools.lru_cache(maxsize=None)
def _season_shape(year: int) -> tuple | None:
    """(day of the year the typical club played its last game, games per club per calendar day, games per
    club) of one season. Only ever asked about seasons that are over."""
    rec = _game_days().get(year)
    if rec is None:
        return None
    first, last, n = {}, {}, {}
    for day, team in zip(rec[0].tolist(), rec[1].tolist()):
        first.setdefault(team, day)
        last[team] = day
        n[team] = n.get(team, 0) + 1
    a = datetime.date.fromordinal(int(np.median([_date(v).toordinal() for v in first.values()])))
    b = datetime.date.fromordinal(int(np.median([_date(v).toordinal() for v in last.values()])))
    games = float(np.median(list(n.values())))
    return b.timetuple().tm_yday, games / ((b - a).days + 1), games


@functools.lru_cache(maxsize=None)
def _outlook(year: int) -> tuple:
    """What could be expected of season `year` before it was played: (the day of the year it should end,
    games per club per day, games in a full season), each the middle value of the CAL_LOOKBACK seasons
    before it (the most games for the last). One odd season among the five (a strike) does not move it."""
    shapes = [s for s in (_season_shape(y) for y in range(year - CAL_LOOKBACK, year)) if s is not None]
    if not shapes:      # nothing before the first season in the game logs: use the first seasons there are
        first = min(_game_days())
        shapes = [s for s in (_season_shape(y) for y in range(first, first + CAL_LOOKBACK)) if s is not None]
    return (int(np.median([s[0] for s in shapes])), float(np.median([s[1] for s in shapes])),
            float(max(s[2] for s in shapes)))


@functools.lru_cache(maxsize=200000)
def _cal(D: int) -> Cal:
    y = D // 10000
    rec = _game_days().get(y)
    n_before = int(np.searchsorted(rec[0], D, side="left")) if rec is not None else 0
    if n_before == 0:
        # no game of this calendar year has been played yet (or the year is outside the game logs)
        season = y + 1 if (D // 100) % 100 >= 10 else y
        return Cal(season, False, 1.0, season - 1, 0.0, 0.0, 1.0, False)
    days, teams = rec
    today = _date(D)
    end_doy, rate, full = _outlook(y)
    usual_end = datetime.date(y, 1, 1) + datetime.timedelta(days=end_doy - 1)
    idle = (today - _date(int(days[n_before - 1]))).days
    if idle > SEASON_OVER_IDLE and today > usual_end - datetime.timedelta(days=SEASON_OVER_MARGIN):
        return Cal(y + 1, False, 1.0, y, 0.0, 0.0, 1.0, True)
    c = _clubs()
    n_clubs = sum(len(c["by_year"].get((_season_key(y), lg), [])) for lg in ("AL", "NL"))
    counts = sorted(np.unique(teams[:n_before], return_counts=True)[1].tolist())
    counts = [0] * max(n_clubs - len(counts), 0) + counts
    played = float(np.median(counts))
    to_come = max((usual_end - today).days + 1, 0) * rate
    to_come = float(min(to_come, max(full - played, 0.0)))
    total = played + to_come
    return Cal(y, True, to_come / total if total > 0 else 0.0, y - 1, played, to_come,
               FULL_SEASON / total if total > 0 else 1.0, True)


def season_point(date: pd.Timestamp) -> Cal:
    """The calendar as it could be known on the morning of `date`, read from games played before it.

    Unlike seasons.locate(), nothing here comes from a game on or after the date: not the last day of the
    season in progress, not how many games it ran to. In season, the games still to come are the days left
    to the usual last day (the middle one of the last five seasons) times the usual games a day; a season
    counts as over once no game has been played for more than three days within a week of that day.
    Differences from seasons.locate(): Opening Day morning is 'not yet in season' (no game has been played;
    the numbers are the same); the three days after a season's last game are still 'in season, nothing
    left'; and a season cut short (1994) stays 'in season' until late September."""
    return _cal(_ymd(pd.Timestamp(date)))


def _season_point(date: pd.Timestamp) -> tuple:
    cal = season_point(date)
    return cal, cal.frac_left


@functools.lru_cache(maxsize=None)
def _bounds_int() -> dict:
    return {y: (_ymd(b[0]), _ymd(b[1])) for y, b in seasons.season_bounds().items()}


def _season_window(year: int) -> tuple:
    """(first, last) game day of a COMPLETED season."""
    b = _bounds_int().get(year)
    return b if b else (year * 10000 + 401, year * 10000 + 1005)


# =============================================================================== who a club had on a date
@functools.lru_cache(maxsize=None)
def _timelines() -> dict:
    """Per player: big-league stints by season (club only: no results are kept here), every
    transaction with the day it can first be counted, and the debut date. Built once.
    A lookup for a date reads only the part of each list that lies before the date."""
    st = metric.player_stints()
    st = st[st.year >= 1955]
    stints: dict = {}
    for pid, year, stint, team in zip(st.pid, st.year, st.stint, st.team):
        stints.setdefault(pid, []).append((int(year), int(stint), team))
    for v in stints.values():
        v.sort()
    t = sources.transactions()
    t = t[t.pid.notna() & (t.year >= 1955) & (t.type.isin(TO_TYPES | OUT_TYPES))]
    order = np.lexsort((np.arange(len(t)), t.time.values, t.date.values))
    trans: dict = {}
    dates, types, frm, to, pids = t.date.values, t.type.values, t.from_team.values, t.to_team.values, t.pid.values
    for i in order:
        s = dates[i]
        y, m, d = int(s[:4]), int(s[4:6]), int(s[6:8])
        if m == 0:                       # 'some time before that season started': countable once it has begun
            known = 0                    # (decided at lookup, from games played before the date: _counts())
            sort = y * 10000
        elif d == 0:                     # day unknown: countable once the month is over
            known = y * 10000 + m * 100 + 32
            sort = y * 10000 + m * 100
        else:
            known = sort = y * 10000 + m * 100 + d
        ty = types[i]
        dest = to[i] if ty in TO_TYPES else ""
        if ty in TO_TYPES and dest == "":
            continue                     # a move with no destination on file tells us nothing
        trans.setdefault(pids[i], []).append((sort, known, ty, frm[i], dest))
    p = sources.people()
    debut = {pid: _ymd(d) for pid, d in zip(p.pid, p.debut) if not pd.isna(d)}
    name = dict(zip(p.pid, p.name))
    # which players ever touched which franchise, and over what years (to keep lookups short)
    touch: dict = {}

    def note(fr, pid, year):
        d = touch.setdefault(fr, {})
        lo, hi = d.get(pid, (year, year))
        d[pid] = (min(lo, year), max(hi, year))

    for pid, rows in stints.items():
        for year, _, team in rows:
            note(franchise(team), pid, year)
    for pid, rows in trans.items():
        for sort, _, _, _, dest in rows:
            if dest:
                note(franchise(dest), pid, sort // 10000)
    return {"stints": stints, "trans": trans, "debut": debut, "name": name, "touch": touch}


def _counts(sort: int, known: int, D: int, cal: Cal) -> bool:
    """May a transaction be counted on the morning of D?"""
    if known:
        return known < D
    y = sort // 10000                    # dated to the year only: once that season has begun
    return y < D // 10000 or (y == D // 10000 and cal.opened)


@functools.lru_cache(maxsize=None)
def _deaths() -> dict:
    """pid -> yyyymmdd of death, from Lahman's People table (sources.people() does not carry it).
    A man who died before the date is not on anybody's chart."""
    p = pd.read_csv(sources.RAW / "lahman" / "People.csv", encoding="utf-8-sig",
                    usecols=["playerID", "deathYear", "deathMonth", "deathDay"])
    p = p[p.playerID.notna() & p.deathYear.notna()]
    return {pid: int(y) * 10000 + int(m if m == m else 12) * 100 + int(d if d == d else 31)
            for pid, y, m, d in zip(p.playerID, p.deathYear, p.deathMonth, p.deathDay)}


@dataclass(frozen=True)
class Member:
    pid: str
    name: str
    how: str          # how we know he is here: "played here" / "debuted here this season" / the kind of move
    since: int        # yyyymmdd of the move that brought him, or the last completed season he played here
    last_played: int  # last completed season with a big-league game (0 if none: a debutant this season)


def _where(pid: str, D: int, sp: Cal, tl: dict):
    """(franchise or None, how, since, last completed season played) for a player on the morning of D.

    Reads only: stints of completed seasons (club and order), the club of a debut made
    before D this season, and transactions countable before D."""
    debut = tl["debut"].get(pid)
    if debut is None or debut >= D:
        return None
    died = _deaths().get(pid)
    if died is not None and died < D:
        return None
    rows = tl["stints"].get(pid, ())
    done = [r for r in rows if r[0] <= sp.last_season]
    trans = tl["trans"].get(pid, ())
    if done:
        year, _, team = done[-1]
        anchor = franchise(team)
        org, how, since = anchor, "played here", year
        start, end = _season_window(year)
        for sort, known, ty, frm, dest in trans:
            if not _counts(sort, known, D, sp):
                continue
            if sort < start:
                continue                        # before the season of his last stint: already reflected in it
            f_from = franchise(frm) if frm else ""
            f_to = franchise(dest) if dest else None
            if sort <= end:
                # during the season of his last stint: stints carry no dates, so a move is placed
                # relative to the stint by following the chain of clubs
                if f_to == anchor:
                    org, how, since = anchor, "played here", year
                elif f_from == org or (org is None and f_to is not None) or (f_from == "" and f_to is not None):
                    org, how, since = f_to, HOW.get(ty, ty), sort
                continue
            org, how, since = f_to, HOW.get(ty, ty), sort
        last_played = year
    else:
        # no completed season: he debuted this season, before D. The club is that of his first stint
        # (the club a man debuted with is fixed on the day of his debut, which is before D).
        first = [r for r in rows if r[0] == debut // 10000]
        if not first:
            return None
        org, how, since = franchise(first[0][2]), "debuted here this season", debut
        for sort, known, ty, frm, dest in trans:
            if not _counts(sort, known, D, sp) or sort <= debut:
                continue
            org, how, since = (franchise(dest) if dest else None), HOW.get(ty, ty), sort
        last_played = 0
    return org, how, since, last_played


def _stale(since: int, last_played: int, sp: Cal) -> bool:
    """No big-league game for more than MAX_GAP full seasons and no move since."""
    if last_played == 0:
        return False
    seen = last_played
    if since > 9999:                              # a dated move: counts as being seen in the season before it
        y, m = since // 10000, (since // 100) % 100
        seen = max(seen, y if m >= 10 else y - 1)
    return sp.last_season - seen > MAX_GAP


@functools.lru_cache(maxsize=50000)
def _members(fr: str, D: int) -> tuple:
    tl = _timelines()
    sp = _cal(D)
    out = []
    for pid, (lo, hi) in tl["touch"].get(fr, {}).items():
        if lo > sp.season or hi < sp.last_season - MAX_GAP - 1:
            continue
        w = _where(pid, D, sp, tl)
        if w is None or w[0] != fr or _stale(w[2], w[3], sp):
            continue
        out.append(Member(pid, tl["name"].get(pid, pid), w[1], w[2], w[3]))
    out.sort(key=lambda m: m.pid)
    return tuple(out)


def members(team: str, date: pd.Timestamp) -> list:
    """The organisation's big leaguers as known on the morning of `date`: every man who had played in
    the majors before that day and whose rights the club held. See the module docstring for the rules.
    A code that was never a major-league club is an error."""
    if team not in _clubs()["known"]:
        raise ValueError(f"{team!r} is not a major-league club")
    return list(_members(franchise(team), _ymd(pd.Timestamp(date))))


def where(pid: str, date: pd.Timestamp) -> str | None:
    """The franchise that held a player on the morning of `date` (None: nobody, or not yet a big leaguer)."""
    date = pd.Timestamp(date)
    sp = season_point(date)
    w = _where(pid, _ymd(date), sp, _timelines())
    return None if w is None or _stale(w[2], w[3], sp) else w[0]


def same_day(team: str, date: pd.Timestamp) -> list:
    """The club's moves of big leaguers dated ON `date` itself, in file order: [{pid, name, type, how,
    from_team, to_team, time, tid, way}] with way 'in' or 'out'.

    NOT used by any chart or by marginal(): a chart for the morning of a date knows nothing dated that
    day. It is here so that the caller valuing one move can see the club's other moves of the day and,
    where it knows their order (the file's `time` field orders some), pass the earlier ones to marginal()
    as earlier_add / earlier_remove. Without that, two additions at one position on the same day are each
    valued as if the other had not happened."""
    date = pd.Timestamp(date)
    fr = franchise(team)
    t = sources.transactions()
    t = t[(t.date == date.strftime("%Y%m%d")) & t.pid.notna() & t.type.isin(TO_TYPES | OUT_TYPES)]
    names = _timelines()["name"]
    out = []
    for r in t.itertuples(index=False):
        came = bool(r.to_team) and r.type in TO_TYPES and franchise(r.to_team) == fr
        left = bool(r.from_team) and franchise(r.from_team) == fr
        if came == left:
            continue
        out.append({"pid": r.pid, "name": names.get(r.pid, r.pid), "type": r.type, "how": HOW.get(r.type, r.type),
                    "from_team": r.from_team or None, "to_team": r.to_team or None, "time": r.time,
                    "tid": int(r.tid), "way": "in" if came else "out"})
    return out


# =============================================================================== dated lineups
_GL_LINEUP = tuple((3 + 3 * side, 101 + 2 * side, 105 + 27 * side) for side in (0, 1))   # club, starter, first of nine


def _gamelog_path(year: int) -> Path:
    """Where the Retrosheet game log of a season is. (A function of its own so that the time-machine test
    can hand the parser a copy of the file with every game on or after a date cut out.)"""
    return sources.RAW / "retrosheet" / "gamelogs" / f"gl{year}.txt"


def _lineup_rows(year: int) -> pd.DataFrame | None:
    """THE ONE DOOR to the season in progress: who started each game, from the Retrosheet game log of
    `year` (fields 102-159: the starting pitchers and the nine starters of each club with their fielding
    position; fields 94-99: the pitchers of record). One row per start: day (yyyymmdd), club, player,
    position (C ... RF, DH, 'P' = started on the mound, 'p' = pitcher of record). Every row is dated;
    callers read only rows dated before their date. The file is parsed as text, nothing in it is run."""
    path = _gamelog_path(year)
    if not path.exists() or path.stat().st_size == 0:
        return None
    cols = [0, 93, 95, 97]
    for team_col, sp_col, base in _GL_LINEUP:
        cols += [team_col, sp_col] + [base + 3 * k + j for k in range(9) for j in (0, 2)]
    g = pd.read_csv(path, header=None, usecols=sorted(cols), dtype=str, encoding="latin-1", keep_default_na=False)
    day = g[0].astype(int).values
    parts = []
    for team_col, sp_col, base in _GL_LINEUP:
        team = g[team_col].values
        parts.append(pd.DataFrame({"day": day, "team": team, "rid": g[sp_col].values, "pos": STARTER}))
        for k in range(9):
            pos = pd.to_numeric(g[base + 3 * k + 2], errors="coerce").map(_POS_NUM)     # the pitcher's spot maps to nothing
            parts.append(pd.DataFrame({"day": day, "team": team, "rid": g[base + 3 * k].values, "pos": pos.values}))
    for col in (93, 95, 97):
        parts.append(pd.DataFrame({"day": day, "team": "", "rid": g[col].values, "pos": RELIEF}))
    d = pd.concat(parts, ignore_index=True)
    d = d[(d.rid != "") & d.pos.notna()]
    d = d.assign(pid=d.rid.map(sources.retro_to_pid()))
    return d[d.pid.notna()][["day", "team", "pid", "pos"]].reset_index(drop=True)


@functools.lru_cache(maxsize=None)
def _starts(year: int) -> dict | None:
    """One season's lineups, indexed: by player (days in order, positions aligned) and by franchise (the
    day of each of its games, in order)."""
    d = _lineup_rows(year)
    if d is None or d.empty:
        return None
    d = d.sort_values(["pid", "day"], kind="stable")
    by = {pid: (g.day.values.astype(np.int64), g.pos.tolist()) for pid, g in d.groupby("pid", sort=False)}
    club = {}
    s = d[d.pos == STARTER]
    for team, g in s.groupby("team", sort=False):
        fr = franchise(team)
        club[fr] = np.sort(np.concatenate([club[fr], g.day.values])) if fr in club else np.sort(g.day.values)
    return {"by": by, "club": club}


def _count(pid: str, year: int, lo: int, hi: int) -> dict:
    """Starts by position for a player in `year` on days lo <= day < hi, for any club."""
    st = _starts(year)
    rec = st["by"].get(pid) if st else None
    if rec is None:
        return {}
    days, pos = rec
    out: dict = {}
    for p in pos[bisect.bisect_left(days, lo):bisect.bisect_left(days, hi)]:
        out[p] = out.get(p, 0) + 1
    return out


def _window(fr: str, D: int, cal: Cal) -> tuple:
    """(games the club has played this season before D, games in the lineup window, first day of the window).
    The window is 0 out of season and until the club has played MIN_GAMES games: lineups are then not read."""
    if not cal.in_season:
        return 0, 0, 0
    st = _starts(cal.season)
    days = st["club"].get(fr) if st else None
    if days is None:
        return 0, 0, 0
    g = bisect.bisect_left(days, D)
    if g < MIN_GAMES:
        return g, 0, 0
    w = min(g, WINDOW)
    return g, w, int(days[g - w])


def _dated_role(pid: str, season: int, D: int) -> tuple | None:
    """(kind, position) of a man with no completed season, from the games he STARTED this season before D:
    a starter if he has started on the mound at least as often as in the field; a hitter at the position
    he has started most; a reliever if he has only been a pitcher of record. None if he has started no
    game and has no decision: then nothing dated says what he plays, and the chart leaves him out."""
    c = _count(pid, season, 0, D)
    fld = {p: n for p, n in c.items() if p not in (STARTER, RELIEF)}
    n_field, n_mound = sum(fld.values()), c.get(STARTER, 0)
    if n_mound > 0 and n_mound >= n_field:
        return "SP", "SP"
    if n_field > 0:
        return "H", max(sorted(fld), key=lambda p: fld[p])
    if c.get(RELIEF, 0) > 0:
        return "RP", "RP"
    return None


# =============================================================================== one man in a chart
@dataclass(frozen=True)
class Entry:
    pid: str | None
    name: str
    kind: str          # H hitter, SP starter, RP reliever
    pos: str           # his own position: C, 1B ... DH, SP, RP (see HOME_MIN_GAMES / HOME_STARTS)
    age: int
    proj: tuple        # projected WAR: this season (the rest of it, in season), next season, the one after
    #                    (two further seasons are kept for the study; charts and trade values use the first three)
    elig: tuple        # positions he has played enough to be trusted at
    reach: tuple       # positions he could cover down the defensive spectrum, at a discount
    origin: str = "roster"     # roster / added / removed (a man in the move) / given (projection supplied)
    recent: tuple = ()         # in season: ((position, starts), ...) over the club's lineup window, for any club;
    #                            'P' = starts on the mound. Empty out of season.
    idle: bool = False         # in season: with the club all through the window and no start in it. He holds no
    #                            regular place on any season's card of that chart
    rookie: bool = False       # no completed big-league season: his projection is the one given to a man with no record
    absent: bool = False       # no big-league game in the last completed season. Out of season such a man holds no
    #                            regular place (the record: over half of them never play for the club; roster.md 1g)
    newcomer: bool = False     # arriving in the move being valued
    real: bool = True          # played real time in the majors in the last completed season (REAL_PA / REAL_OUTS,
    #                            more from OLD_AGE on). A man who did not holds no regular place unless the lineups
    #                            show him starting. (True for a man whose projection is supplied: nothing to judge by.)
    acquired: bool = False     # the club got him on a dated move since his last completed season
    on_card: tuple | None = None   # by season h: is he on that season's big-league card at all? None = every
    #                                season. A man in the move is off the card in the seasons after his control
    #                                ends, and a minor leaguer before the season his rating expects him to arrive
    #                                (Piece.control, Piece.arrives): he holds no place there, not a place worth 0.

    home: bool = True              # takes the stay-at-home margin at his own position (False: a minor leaguer)

    def present(self, h: int) -> bool:
        return self.on_card is None or (h < len(self.on_card) and bool(self.on_card[h]))

    @property
    def printable_why(self) -> str:
        """Why a screen may print this man's name ('' = it may not): he is in the move, or was acquired on a
        dated move, or played real time in the majors last season. Anybody else on a chart may be retired,
        hurt or in the minors, and the data cannot say."""
        if self.origin != "roster" or self.newcomer:
            return "in the move"
        if self.acquired:
            return "acquired on a dated move"
        if self.real:
            return "played real time last season"
        return ""

    @property
    def printable(self) -> bool:
        return bool(self.printable_why)

    def label(self, h: int = 0) -> str:
        return f"{self.name} ({self.pos}, {self.age}, {self.proj[h]:.1f})"

    def started(self, pos: str) -> int:
        """Starts at a position (or 'P') in the club's lineup window."""
        return dict(self.recent).get(pos, 0)


@functools.lru_cache(maxsize=None)
def _games() -> dict:
    """(pid, season) -> games at each position, summed over clubs. Used for completed seasons only."""
    ap = sources.appearances()
    cols = [c for c, _ in POS_COLS]
    g = ap.groupby(["pid", "year"], sort=False)[cols].sum()
    vals = g.values.astype(float)
    return {k: vals[i] for i, k in enumerate(g.index)}


def _home(pid: str, season: int, fallback: str) -> str:
    """A hitter's own position going into `season`: where he played most LAST season if he played
    HOME_MIN_GAMES games in the field, otherwise players.py's reading of his last two seasons."""
    v = _games().get((pid, season - 1))
    if v is not None and float(v.sum()) >= HOME_MIN_GAMES:
        return POS_LABELS[int(np.argmax(v))]
    return fallback


def _reach(elig) -> tuple:
    reach = []
    for p in elig:
        for q in SPECTRUM.get(p, ()):
            if q not in elig and q not in reach:
                reach.append(q)
    return tuple(reach)


def _eligibility(pid: str, season: int, main: str) -> tuple:
    """(positions at full value, positions at a discount) for a hitter going into `season`."""
    games = _games()
    tot = np.zeros(len(POS_COLS))
    for y in range(season - ELIG_SEASONS, season):
        v = games.get((pid, y))
        if v is not None:
            tot = tot + v
    field_games = float(tot.sum())
    elig = []
    for label, g in zip(POS_LABELS, tot):
        if label == main or (g >= ELIG_MIN_GAMES and g >= ELIG_MIN_SHARE * field_games):
            elig.append(label)
    if main not in elig and main in POS_LABELS:
        elig.append(main)
    return tuple(elig), _reach(elig)


def _spring(season: int) -> pd.Timestamp:
    """A date in the winter before `season`: every completed season is known, nothing of `season` is."""
    return pd.Timestamp(year=season, month=1, day=15)


def _real_time(st: players.PlayerState) -> bool:
    """Did he play real time in the majors in the last completed season? 50 plate appearances or 20 innings;
    200 or 60 for a man of 40 or more. (15 December charts 1968-2018: a first-string hitter under 50 PA the
    season before never played for the club in 30 to 60% of cases and delivered 0.6 to 0.8 of his projection,
    one over it 4 to 21% and all of it; of the 13 regulars aged 40 or more under 200 PA or 60 innings, 10
    never played for the club. research/roster.md, section 1g.)"""
    if st.mlb_seasons == 0 or not st.past or not st.past[0].played:
        return False
    line, old = st.past[0], st.age >= OLD_AGE
    return bool(line.pa >= (OLD_REAL_PA if old else REAL_PA) or line.ipouts >= (OLD_REAL_OUTS if old else REAL_OUTS))


def _played_there(pid: str | None, season: int, pos: str) -> bool:
    """Did he play HOME_MIN_GAMES games at the position in a (completed) season?"""
    v = _games().get((pid, season)) if pid else None
    return v is not None and pos in POS_LABELS and float(v[POS_LABELS.index(pos)]) >= HOME_MIN_GAMES


def _entry_from_state(st: players.PlayerState, proj: list, origin: str) -> Entry:
    kind = st.kind
    pos = _home(st.pid, st.season, st.pos) if kind == "H" else kind
    elig, reach = _eligibility(st.pid, st.season, pos) if kind == "H" else ((), ())
    return Entry(pid=st.pid, name=st.name, kind=kind, pos=pos, age=int(st.age), proj=tuple(float(x) for x in proj),
                 elig=elig, reach=reach, origin=origin, rookie=st.mlb_seasons == 0,
                 absent=st.mlb_seasons > 0 and not st.past[0].played, real=_real_time(st))


@functools.lru_cache(maxsize=None)
def _base(pid: str, season: int, key: str, role: tuple | None = None) -> Entry:
    """A roster member going into `season`, from completed seasons only: role, positions and the pipeline's
    projection for `season` (a full one) and the two after. The same for every date that belongs to `season`.
    role: (kind, position) to use instead of the record's: for a man who debuted during `season` (his role
    comes from dated lineups, _dated_role; his projection is the one a man of that role with no record gets),
    and for a reliever the lineups show starting."""
    consts = _CONSTS_BY_KEY[key]
    st = players.book().state(pid, _spring(season))
    if role is not None:
        st = dataclasses.replace(st, debuted=True, kind=role[0], pos=role[1])
    return _entry_from_state(st, projection.project(st, PROJ_SEASONS, consts), "roster")


def _rest_of_season(e: Entry, frac_left: float) -> Entry:
    if frac_left >= 1.0:
        return e
    return dataclasses.replace(e, proj=(e.proj[0] * frac_left,) + e.proj[1:])


def _with_usage(e: Entry, season: int, D: int, lo: int, window: int, settled: bool, newcomer: bool = False) -> Entry:
    """Add to a man what the dated lineups of the season in progress say about him.
    settled: he has been with the club since before the window began (so no start in it means idle)."""
    if window <= 0:
        return dataclasses.replace(e, newcomer=True) if newcomer else e
    recent = {p: n for p, n in _count(e.pid, season, lo, D).items() if p != RELIEF} if e.pid else {}
    out = {"recent": tuple(sorted(recent.items())), "newcomer": newcomer}
    if e.kind == "H":
        year = {p: n for p, n in _count(e.pid, season, 0, D).items() if p in POS_LABELS} if e.pid else {}
        pos = e.pos
        if sum(year.values()) >= HOME_STARTS:
            pos = max(sorted(year), key=lambda p: year[p])
        elig = list(e.elig)
        for p in POS_LABELS:
            if p not in elig and (p == pos or year.get(p, 0) >= ELIG_STARTS):
                elig.append(p)
        out.update(pos=pos, elig=tuple(elig), reach=_reach(elig))
        out["idle"] = settled and not newcomer and not any(p in POS_LABELS for p in recent)
    elif e.kind == "SP":
        out["idle"] = settled and not newcomer and recent.get(STARTER, 0) == 0
    return dataclasses.replace(e, **out)


# =============================================================================== deployment
@dataclass
class Deployment:
    """One horizon's lineup card: who is where, and what each slot and unit is worth."""
    h: int
    strings: dict            # position -> [(Entry, credited projection), ...] first string first
    rotation: list           # [(Entry, projection)] in queue order: in season the men starting lately, best first, then the idle
    bullpen: list
    bench: list              # hitters with no place in the first three strings (the idle among them last)
    slot: dict               # slot name -> value: a position = its first-string man; SP1..SP5; "RP" = the bullpen
    unit: dict               # lineup (regulars + bench) / bench / rotation (five places + spares) / bullpen / club

    def place(self, pid) -> tuple | None:
        """(slot, string number from 1) of a man, or None if he is not on the card."""
        for s, men in self.strings.items():
            for k, (e, _) in enumerate(men):
                if e.pid == pid and pid is not None:
                    return s, k + 1
        for k, (e, _) in enumerate(self.rotation):
            if e.pid == pid and pid is not None:
                return ("SP", k + 1)
        for k, (e, _) in enumerate(self.bullpen):
            if e.pid == pid and pid is not None:
                return ("RP", k + 1)
        return None


_INFEASIBLE = -1e9
_CLAIM = 1e4          # a claim from the lineups outranks any difference in projection


def _off(rc_off, slot: str) -> float:
    """The discount for a man dealt where he has not played: one number, or one for the field and one for DH."""
    if isinstance(rc_off, dict):
        return float(rc_off.get("DH" if slot == "DH" else "field", rc_off.get("field", 1.0)))
    return float(rc_off)


def _claims(e: Entry, window: int) -> dict:
    """position -> a man's claim on it: the games he STARTED there among the club's last `window` (for any
    club: a man who has just arrived brings his starts with him). A man arriving in the move being valued
    claims his own position as if he had started every one of them: the club is getting him to play.
    _deal_hitters withdraws that claim, and any claim from the starts he brings, when the man who has been
    starting there projects better than the newcomer by more than the margin (rc "newcomer_margin", else home_margin): a backup catcher does not
    take the job from the best catcher in the league (grade v2 review; checked on who started the club's
    next thirty games after in-season trades, research/briefs note in reports/grade_v2.md).
    The rule was chosen against three others on who started the club's next thirty games (roster.md 7)."""
    if window <= 0:
        return {}
    out = {p: n for p, n in e.recent if p in POS_LABELS and n > 0}
    if e.newcomer and e.pos in POS_LABELS:
        out[e.pos] = window
    return out


def _incumbents(hitters: list, window: int, h: int) -> dict:
    """position -> projection of the man who has been starting there (most starts over the club's last `window`
    games; ties go to the better projection), among the men who are not arriving in the move."""
    best = {}
    for e in hitters:
        if e.newcomer:
            continue
        for p, n in e.recent:
            if p in POS_LABELS and n > 0:
                k = (n, e.proj[h])
                if p not in best or k > best[p]:
                    best[p] = k
    return {p: float(k[1]) for p, k in best.items()}


def _deal_hitters(hitters: list, slots: tuple, h: int, rc: dict, window: int = 0) -> tuple:
    """Deal hitters into first, second and third strings. Each round is the assignment of the men still
    unplaced that maximises, in this order:
      1. (in season, this season's card only) the starts it accounts for: the first string is the lineup
         that covers the most of the starts the club's men made over its last `window` games, each man at
         a position he started in them (_claims). A position none of them started goes to a man who can
         play it;
      2. projected wins, with a man at his own position counted `home_margin` wins higher, so that he is
         moved off it only when the move gains the club more than that.
    The credited value of a place never includes the margin."""
    off, margin = rc["off_position"], float(rc.get("home_margin", 0.0))
    strings = {s: [] for s in slots}
    left = sorted(hitters, key=lambda e: (-e.proj[h], e.pid or e.name))
    incumbent = _incumbents(left, window, h) if window > 0 else {}
    for _ in range(STRINGS):
        if not left:
            break
        M = np.full((len(left), len(slots)), _INFEASIBLE)
        V = np.zeros((len(left), len(slots)))
        for i, e in enumerate(left):
            p = e.proj[h]
            rec = dict(e.recent) if window > 0 else {}
            claims = _claims(e, window)
            if e.newcomer:
                # a far better man has been starting there: the newcomer does not take his job, whether the claim
                # is his own position or the starts he brings from his old club
                nm = float(rc.get("newcomer_margin", margin))
                claims = {q: n for q, n in claims.items() if q not in incumbent or p >= incumbent[q] - nm}
            for j, s in enumerate(slots):
                n = rec.get(s, 0)
                claim = claims.get(s, 0)
                if s in e.elig or n > 0:
                    v = p
                elif s in e.reach or s == "DH":
                    v = p * _off(off, s)
                else:
                    continue
                V[i, j] = v
                # the stay-at-home margin is for a man's own position; a minor leaguer (Piece.home=False: an
                # expected value spread over his chance of arriving) never takes a place on the strength of it
                home = s == e.pos and e.home
                M[i, j] = v + _CLAIM * claim + (margin + 2e-6 if home else (1e-6 if s in e.elig else 0.0))
        rows, cols = linear_sum_assignment(M, maximize=True)
        used = set()
        for i, j in zip(rows, cols):
            if M[i, j] > _INFEASIBLE / 2:
                strings[slots[j]].append((left[i], float(V[i, j])))
                used.add(i)
        if not used:
            break
        left = [e for i, e in enumerate(left) if i not in used]
    return strings, left


def _weight(ws: list, k: int, rest: float) -> float:
    return float(ws[k]) if k < len(ws) else float(rest)


def _sidelined(e: Entry, lineups_read: bool) -> bool:
    """Does this man hold no regular place on a card?
    A chart drawn with the lineups read (in season): he is idle, on this season's card and the later ones
    (the record: a man idle on 1 July gives his club 0.4 wins next season per win projected, a man who is
    playing 0.9: roster.md 7), or he did not play real time last season and has not started a game in the
    window either. A chart drawn without them (out of season): he did not play real time in the majors last
    season (Entry.real). A man arriving in the move is never sidelined: the club is getting him to play."""
    if e.newcomer:
        return False
    if lineups_read:
        return e.idle or (not e.real and not any(n > 0 for _, n in e.recent))
    return not e.real


def _deploy(entries: list, dh: bool, rc: dict, h: int, window: int = 0, lineups_read: bool | None = None) -> Deployment:
    """One season's card. What each place is worth:
      a position   its first-string man (the study: what a club gets AT a position follows the first man;
                   the backup dealt there adds nothing that can be measured at that position)
      the bench    second and third strings and the rest, each at the share of a regular's projection
                   that history shows turning up for the club from such a man
      rotation     five places and the spare starters behind them, by place in the queue
      bullpen      relievers by place in the queue
    window > 0 (in season, this season's card): the lineups decide who starts where (see _deal_hitters).
    lineups_read (default: window > 0): the chart is drawn in season from the lineups, so idle men hold no
    place on this card (hitters count with the end of the bench, starters go to the back of the queue);
    give True with window 0 for the later seasons of such a chart. Otherwise (a chart drawn out of season)
    the same is done to men who did not play real time in the majors last season."""
    if lineups_read is None:
        lineups_read = window > 0
    entries = [e for e in entries if e.present(h)]
    slots = FIELD + (("DH",) if dh else ())
    w, w_rest = rc["lineup"]["w"], rc["lineup"].get("rest", 0.0)
    a, a_rest = rc["rotation"]["a"], rc["rotation"].get("rest", 0.0)
    b, b_rest = rc["bullpen"]["b"], rc["bullpen"].get("rest", 0.0)
    out = lambda e: _sidelined(e, lineups_read)
    hitters = [e for e in entries if e.kind == "H"]
    strings, bench = _deal_hitters([e for e in hitters if not out(e)], slots, h, rc, window)
    order = lambda e: (-e.proj[h], e.pid or e.name)
    bench = bench + sorted((e for e in hitters if out(e)), key=order)
    slot = {s: float(w[0] * men[0][1]) if men else 0.0 for s, men in strings.items()}
    bench_value = float(sum(_weight(w, k, w_rest) * v for men in strings.values() for k, (_, v) in enumerate(men) if k >= 1)
                        + w_rest * sum(e.proj[h] for e in bench))
    sp = sorted((e for e in entries if e.kind == "SP"), key=lambda e: (out(e),) + order(e))
    rp = sorted((e for e in entries if e.kind == "RP"), key=order)
    rotation = [(e, e.proj[h]) for e in sp]
    bullpen = [(e, e.proj[h]) for e in rp]
    for k in range(ROTATION_SLOTS):
        slot[f"SP{k + 1}"] = float(_weight(a, k, a_rest) * sp[k].proj[h]) if k < len(sp) else 0.0
    spares = float(sum(_weight(a, k, a_rest) * e.proj[h] for k, e in enumerate(sp) if k >= ROTATION_SLOTS))
    pen = float(sum(_weight(b, k, b_rest) * e.proj[h] for k, e in enumerate(rp)))
    slot["RP"] = pen
    unit = {"lineup": float(sum(slot[s] for s in slots)) + bench_value, "bench": bench_value,
            "rotation": float(sum(slot[f"SP{k + 1}"] for k in range(ROTATION_SLOTS)) + spares),
            "bullpen": pen}
    unit["club"] = unit["lineup"] + unit["rotation"] + unit["bullpen"]
    return Deployment(h=h, strings=strings, rotation=rotation, bullpen=bullpen, bench=bench, slot=slot, unit=unit)


# =============================================================================== the chart
@dataclass
class Standing:
    value: float
    rank: int | None = None      # 1 = best in the league on that date (None: the club is not ranked)
    of: int | None = None        # clubs ranked
    flag: str = ""               # "strength", "weakness" or "": the flag to show
    held: str = ""               # why a flag the rank would give is NOT shown (one of the HELD_ reasons), else ""
    soft: bool = False           # show this flag quietly: True for every slot and unit of a chart drawn IN SEASON
    #                              (it cannot see injuries or this season's form) and for SOFT_FLAGS at any time


@dataclass
class DepthChart:
    team: str                    # club code in the chart's season
    franchise: str
    date: pd.Timestamp
    season: int
    in_season: bool
    frac_left: float             # share of this season still to come (1.0 in the offseason)
    league: str | None
    dh: bool
    entries: list                # every man the chart can place, as Entry
    cards: list                  # Deployment for this season, next season, the one after
    slots: dict = field(default_factory=dict)     # slot -> Standing (this season)
    units: dict = field(default_factory=dict)     # lineup / bench / rotation / bullpen / club -> Standing (this season)
    games_played: int = 0        # games the club has played this season before the date
    window: int = 0              # games in the lineup window (0: lineups not read; the deal is the planned one)
    unplaced: list = field(default_factory=list)  # Members who debuted this season: they are on no card and count
    #                              for nothing (see .debutants). (With DEBUTANTS_HOLD_PLACES on: only those who have
    #                              started no game.)
    debut_recent: dict = field(default_factory=dict)   # pid of an unplaced debutant -> {position: starts in the window}
    alt: dict = field(default_factory=dict)       # position -> (projection, Entry): the club's best man OF that
    #                              position when he is worth more than the man the chart has there

    @property
    def card(self) -> Deployment:
        return self.cards[0]

    def _flagged(self, flag: str, solid: bool) -> list:
        # the slot "RP" and the unit "bullpen" are the same number: it is listed once, as the unit
        return [k for k, s in {**self.units, **self.slots}.items()
                if s.flag == flag and k != "RP" and not (solid and s.soft)]

    @property
    def strengths(self) -> list:
        """Units and slots in the top quarter of the league that morning (withheld flags left out)."""
        return self._flagged("strength", False)

    @property
    def weaknesses(self) -> list:
        """Units and slots in the bottom quarter of the league that morning (withheld flags left out)."""
        return self._flagged("weakness", False)

    @property
    def solid_strengths(self) -> list:
        """strengths without the soft flags (Standing.soft): none at all on a chart drawn in season, and never
        the bullpen, the bench or the DH (SOFT_FLAGS)."""
        return self._flagged("strength", True)

    @property
    def solid_weaknesses(self) -> list:
        return self._flagged("weakness", True)

    @property
    def held(self) -> dict:
        """slot -> why its flag was withheld."""
        return {k: s.held for k, s in self.slots.items() if s.held}

    @property
    def debutants(self) -> list:
        """The club's men with no big-league game before the season in progress: listed, flagged, on no card,
        counted for nothing, never named in a story. [{pid, name, flag, how, since, starts, printable}];
        starts = the games he has started over the club's lineup window, by position (dated)."""
        return [{"pid": m.pid, "name": m.name, "flag": DEBUT_FLAG, "how": m.how, "since": m.since,
                 "starts": dict(self.debut_recent.get(m.pid, {})), "printable": False} for m in self.unplaced]

    def slot_names(self) -> list:
        return list(FIELD) + (["DH"] if self.dh else []) + [f"SP{k + 1}" for k in range(ROTATION_SLOTS)] + ["RP"]

    def men(self, slot: str, h: int = 0) -> list:
        """[(Entry, credited projection)] at a slot, first string first."""
        c = self.cards[h]
        if slot in c.strings:
            return c.strings[slot]
        if slot.startswith("SP") and slot[2:].isdigit():
            k = int(slot[2:]) - 1
            return c.rotation[k:k + 1]
        if slot == "RP":
            return c.bullpen
        return []

    def _doubt(self, k: str, raw: str, floor: float | None) -> str:
        """Why the flag the ranks would give slot k should not be shown ('' if it should)."""
        card = self.card
        if k in card.strings:
            men = card.strings[k]
            first = men[0][0] if men else None
            if self.window and 2 * max((d.get(k, 0) for d in self.debut_recent.values()), default=0) >= self.window:
                return HELD_DEBUTANT
            if first is not None and first.rookie:
                return HELD_NO_RECORD
            if raw == "weakness":
                a = self.alt.get(k)
                if a is not None and floor is not None and a[0] >= floor:
                    return HELD_OWN_MAN
            if raw == "strength" and first is not None and k != first.pos and first.started(k) == 0 \
                    and not _played_there(first.pid, self.season - 1, k):
                return HELD_BORROWED
        elif k.startswith("SP"):
            men = self.men(k)
            if men and men[0][0].rookie:
                return HELD_NO_RECORD
        return ""


@functools.lru_cache(maxsize=20000)
def _roster(fr: str, D: int, key: str) -> tuple:
    """(entries the chart can place, Members it cannot) for a club on the morning of D."""
    cal = _cal(D)
    mem = _members(fr, D)

    def tag(e: Entry, m: Member) -> Entry:
        got = m.since > 9999 and m.how not in ("played here", "debuted here this season")
        return dataclasses.replace(e, acquired=True) if got else e

    if not cal.in_season:
        return tuple(tag(_base(m.pid, cal.season, key), m) for m in mem), ()
    _, window, lo = _window(fr, D, cal)
    out, unplaced = [], []
    for m in mem:
        role = None
        if m.last_played == 0:
            # a debutant: by decision he holds no place (see DEBUTANTS_HOLD_PLACES)
            role = _dated_role(m.pid, cal.season, D) if DEBUTANTS_HOLD_PLACES else None
            if role is None:
                unplaced.append(m)
                continue
        e = _base(m.pid, cal.season, key, role)
        if window and e.kind == "RP" and _count(m.pid, cal.season, lo, D).get(STARTER, 0) >= SWING_STARTS:
            e = _base(m.pid, cal.season, key, ("SP", "SP"))       # the lineups show him in the rotation
        settled = m.how == "played here" or m.since < lo
        out.append(_with_usage(_rest_of_season(tag(e, m), cal.frac_left), cal.season, D, lo, window, settled))
    return tuple(out), tuple(unplaced)


def _entries(fr: str, D: int, sp=None, frac_left=None, key: str = "") -> list:
    return list(_roster(fr, D, key)[0])


def _build(fr: str, date: pd.Timestamp, entries: list, rc: dict, unplaced=()) -> DepthChart:
    cal = season_point(date)
    lg = _clubs()["lg"].get((_season_key(cal.season), fr))
    dh = bool(lg) and has_dh(lg, cal.season)
    played, window, lo = _window(fr, _ymd(date), cal)
    cards = [_deploy(entries, dh, rc, h, window if h == 0 else 0, lineups_read=window > 0) for h in range(HORIZONS)]
    debut_recent = {}
    if window:
        for m in unplaced:
            got = {q: n for q, n in _count(m.pid, cal.season, lo, _ymd(date)).items() if q != RELIEF}
            if got:
                debut_recent[m.pid] = got
    c = DepthChart(team=code_in(fr, cal.season) or fr, franchise=fr, date=date, season=cal.season,
                   in_season=bool(cal.in_season), frac_left=float(cal.frac_left), league=lg, dh=dh,
                   entries=list(entries), cards=cards, games_played=int(played), window=int(window),
                   unplaced=list(unplaced), debut_recent=debut_recent)
    soft = bool(cal.in_season)
    c.slots = {s: Standing(cards[0].slot[s], soft=soft or s in SOFT_FLAGS) for s in c.slot_names()}
    c.units = {u: Standing(v, soft=soft or u in SOFT_FLAGS) for u, v in cards[0].unit.items()}
    for e in entries:
        if e.kind == "H" and e.present(0) and e.pos in cards[0].strings and not _sidelined(e, window > 0):
            men = cards[0].strings[e.pos]
            if (not men or men[0][0] is not e) and e.proj[0] > cards[0].slot[e.pos] + 1e-9 \
                    and e.proj[0] > c.alt.get(e.pos, (0.0, None))[0]:
                c.alt[e.pos] = (float(e.proj[0]), e)
    return c


@functools.lru_cache(maxsize=20000)
def _chart(fr: str, D: int, key: str) -> DepthChart:
    date = pd.Timestamp(year=D // 10000, month=(D // 100) % 100, day=D % 100)
    rc = _CONSTS_BY_KEY[key].get("roster") or DEFAULTS
    entries, unplaced = _roster(fr, D, key)
    return _build(fr, date, list(entries), rc, unplaced)


def _ranked(c: DepthChart) -> bool:
    return len(c.entries) >= MIN_MEMBERS_RANKED


def _settle(c: DepthChart, others: list) -> None:
    """Rank one chart against the OTHER ranked clubs of its league and set its flags, in place.
    A tie goes by franchise code. A club with too few men is not ranked and gets no flags."""
    if not _ranked(c):
        for s in list(c.slots.values()) + list(c.units.values()):
            s.rank, s.of, s.flag, s.held = None, None, "", HELD_THIN
        return
    n = len(others) + 1
    if n < 2:
        return
    cut = math.ceil(n * FLAG_SHARE)
    for group in ("slots", "units"):
        for k, s in getattr(c, group).items():
            vals = [(getattr(o, group)[k].value, o.franchise) for o in others if k in getattr(o, group)]
            if len(vals) != n - 1:
                continue
            i = sum(1 for v, f in vals if (-v, f) < (-s.value, c.franchise))     # clubs ahead of this one
            s.rank, s.of = i + 1, n
            raw = "strength" if i < cut else ("weakness" if i >= n - cut else "")
            s.flag, s.held = raw, ""
            if raw and group == "slots":
                allv = sorted([v for v, _ in vals] + [s.value], reverse=True)
                floor = allv[n - cut - 1] if n - cut - 1 >= 0 else None      # the lowest value NOT in the bottom quarter
                why = c._doubt(k, raw, floor)
                if why:
                    s.flag, s.held = "", why


def _rank(charts: dict) -> None:
    """Fill in league ranks and flags, in place, for charts of one league on one date."""
    ranked = [c for c in charts.values() if _ranked(c)]
    for c in charts.values():
        _settle(c, [o for o in ranked if o is not c])


@functools.lru_cache(maxsize=4000)
def _league(lg: str, D: int, key: str) -> dict:
    charts = {f: _chart(f, D, key) for f in league_clubs(lg, _cal(D).season)}
    _rank(charts)
    return charts


def league(team_or_league: str, date: pd.Timestamp, consts: dict | None = None) -> dict:
    """Every club of a league on a date, ranked against each other: {club code: DepthChart}.
    Give "AL" / "NL" or any club of the league. A club with fewer than MIN_MEMBERS_RANKED men (an expansion
    club before its draft) is in the dict but is not ranked, and the others are ranked without it."""
    date = pd.Timestamp(date)
    _, _, key = _resolve(consts)
    cal = season_point(date)
    lg = team_or_league if team_or_league in ("AL", "NL") else league_of(_club(team_or_league, cal.season), cal.season)
    return {c.team: c for c in _league(lg, _ymd(date), key).values()}


def chart(team: str, date: pd.Timestamp, consts: dict | None = None) -> DepthChart:
    """The club's depth chart on the morning of `date`, with every slot and unit ranked against the
    other clubs of its league on the same date. A code that is not a club in that season is an error."""
    date = pd.Timestamp(date)
    _, _, key = _resolve(consts)
    cal = season_point(date)
    fr = _club(team, cal.season)
    lg = _clubs()["lg"].get((_season_key(cal.season), fr))
    return _league(lg, _ymd(date), key)[fr]


# =============================================================================== what a change is worth
@dataclass
class Piece:
    """A player in a move.

    pid        Lahman id (None for a man with no big-league record: then give proj, kind and pos)
    from_team  the club he is leaving, to_team the club he is joining (as grade.py passes them to
               players.book().state(); they decide which of this season's stints count as 'before the move')
    proj       optional projection supplied from elsewhere (a prospect rating, a free agent valued by the
               market module): wins this season (the REST of it, in season), next season, the one after.
               When given it replaces the pipeline projection.
    kind, pos  needed with proj when there is no big-league record: "H"/"SP"/"RP" and a position
    control    seasons the club would have him, counting this one (default: every season looked at). From
               the season his control ends he is off the card (no place, no value), not a man worth 0.
    arrives    the first season (h) he is on the big-league card: a minor leaguer is off it before the
               season his rating expects him to arrive (default 0: this season). Off the card means no
               place and no value in the chart AND in the old way, so a season he is away adds no fit.
    home       False: he takes no stay-at-home margin at his position (a minor leaguer given as an expected
               value: he is placed there only when his projection earns it).
    moving     Does he really change clubs on this date? It matters only in season: a real mover's line
               with the club he is leaving ended that day, so it is dated and is read (as grade.py reads
               it); anybody else's season is a season total and is NOT read.
                 None (default)  he is moving. IN SEASON both clubs must then be known (marginal() fills
                                 in its own club: so give from_team for a man added, to_team for a man
                                 removed); a bare id, or a Piece without the other club, is an ERROR.
                 True            the same, said out loud.
                 False           no: a what-if about a man who did not move that day, or a man with no
                                 other club (a free agent signed in season). He is read from completed
                                 seasons only, like any roster member. Must be said explicitly.
               Out of season nothing of a season in progress exists, so a bare id is fine.
    """
    pid: str | None = None
    from_team: str | None = None
    to_team: str | None = None
    proj: list | None = None
    kind: str | None = None
    pos: str | None = None
    name: str | None = None
    control: int = PROJ_SEASONS
    moving: bool | None = None
    arrives: int = 0
    home: bool = True


@dataclass
class Marginal:
    """What a change of personnel is worth to one club. Every list has one entry per season:
    this season (the rest of it, in season), next season, the one after. Units are wins of
    projection: a regular stepping into an empty place counts in full."""
    team: str
    date: pd.Timestamp
    seasons: list                # the three seasons the numbers are for
    chart: list                  # change in the club's projected production THROUGH THE DEPTH CHART
    old: list                    # the old way: the added players' own projections minus the removed players'
    fade: list                   # by season: {"lineup": f, "rotation": f, "bullpen": f}, how much of a chart's
    #                              edge history shows still being there that season (fitted; 1.0 this season)
    share: list                  # by season and unit: squeeze x fade, the share of that unit's change the blend
    #                              takes from the chart (squeeze: fitted; 0 where the record cannot show the cost)
    blend: list                  # share x chart + (1 - share) x old, unit by unit, added up: THE NUMBER TO USE
    by_unit: list                # by season: {"lineup": .., "rotation": .., "bullpen": ..} change through the chart
    old_by_unit: list            # the same split for the old way (hitters / starters / relievers)
    blend_by_unit: list          # the same split for the blend. QUOTE THESE, unit by unit, in a write-up: the
    #                              blended TOTAL can lie outside the range between the chart total and the old
    #                              total when a move mixes hitters and pitchers, so never print the three totals
    #                              side by side
    added: list                  # one dict per player added (see _story_added)
    removed: list                # one dict per player removed (see _story_removed)
    skipped: list                # players the chart cannot place (no big-league record and no projection given)
    notes: list = field(default_factory=list)    # plain sentences about how a man was read (normally empty)
    in_season_share: float = 1.0                 # what the shares were scaled by: constants in_season_share for a
    #                                              move made in season, 1.0 otherwise (already inside `share`)
    before: DepthChart = None    # the club without the change (removed players in, added players out) ...
    after: DepthChart = None     # ... and with it. Both are ranked against the league's other clubs as they
    #                              stood that morning, so before.weaknesses / after.weaknesses can be compared.

    @property
    def total_chart(self) -> float:
        return float(sum(self.chart))

    @property
    def total_old(self) -> float:
        return float(sum(self.old))

    @property
    def total_blend(self) -> float:
        return float(sum(self.blend))

    @property
    def fit(self) -> list:
        """By season: what the club's own roster adds to or takes from the old way's number
        (blend - old). Negative: the newcomers overlap with men the club already had."""
        return [float(b - o) for b, o in zip(self.blend, self.old)]

    @property
    def fit_by_unit(self) -> list:
        """By season and unit: blend - old."""
        return [{u: float(b[u] - o[u]) for u in b} for b, o in zip(self.blend_by_unit, self.old_by_unit)]

    @property
    def units(self) -> dict:
        """THE BREAKDOWN TO QUOTE in a write-up: for each of lineup / rotation / bullpen, the old number, the
        chart number and the blend, as three-season totals and season by season.
          {unit: {"old", "chart", "blend", "fit" (= blend - old), "moved" (anything changed in this unit),
                  "between" (the blend total lies between the old total and the chart total),
                  "seasons": [{"season", "old", "chart", "blend", "share"}, ...]}}
        Within one unit and one season the blend always lies between the old number and the chart number.
        Added up over units it need not (a move that mixes hitters and pitchers is blended unit by unit),
        so never print total_old, total_chart and total_blend side by side."""
        out = {}
        for u in ("lineup", "rotation", "bullpen"):
            rows = [{"season": int(y), "old": float(o[u]), "chart": float(c[u]), "blend": float(b[u]), "share": float(sh[u])}
                    for y, o, c, b, sh in zip(self.seasons, self.old_by_unit, self.by_unit, self.blend_by_unit, self.share)]
            old, cht, bl = (float(sum(r[k] for r in rows)) for k in ("old", "chart", "blend"))
            out[u] = {"old": old, "chart": cht, "blend": bl, "fit": bl - old,
                      "moved": any(abs(r["old"]) > 1e-9 or abs(r["chart"]) > 1e-9 for r in rows),
                      "between": min(old, cht) - 1e-9 <= bl <= max(old, cht) + 1e-9, "seasons": rows}
        return out


def _as_piece(x) -> Piece:
    if isinstance(x, Piece):
        return x
    if isinstance(x, str):
        return Piece(pid=x)
    if isinstance(x, dict):
        return Piece(**x)
    # anything with the fields of moves.Asset
    if getattr(x, "kind", "mlb") == "ptbnl":
        # a player to be named later: on the day nobody knew who he was, so he is never looked up,
        # even though the file names him afterwards (he ends up in Marginal.skipped)
        return Piece(pid=None, name="a player to be named")
    return Piece(pid=getattr(x, "pid", None), from_team=getattr(x, "from_team", None) or None,
                 to_team=getattr(x, "to_team", None) or None, name=getattr(x, "name", None))


def _app_row_pos(pid: str, season: int, team: str | None) -> str | None:
    """Where a man played most for ONE club in `season`, from that club's row of the appearance file.
    Read only for a man who left that club on the day being valued: the row was complete that morning."""
    if not team:
        return None
    ap = _club_rows().get((pid, season), ())
    tot = sum((r[1] for r in ap if r[0] == team), np.zeros(len(POS_COLS)))
    return POS_LABELS[int(np.argmax(tot))] if float(np.sum(tot)) > 0 else None


@functools.lru_cache(maxsize=None)
def _club_rows() -> dict:
    """(pid, season) -> [(club, games by position)] from the appearance file."""
    ap = sources.appearances()
    pos = ap[[c for c, _ in POS_COLS]].fillna(0.0).values.astype(float)
    out: dict = {}
    for i, (pid, year, team) in enumerate(zip(ap.pid, ap.year, ap.team)):
        out.setdefault((pid, int(year)), []).append((team, pos[i]))
    return out


def _mover_state(pid: str, date: pd.Timestamp, frm: str | None, to: str | None, cal: Cal, moving: bool):
    """What was known about a man in a move, as players.book().state() gives it, but on this module's
    calendar. Completed seasons come from players.py unchanged. In season, for a man who really changes
    clubs, 'this season to date' is the stints he finished before the move (players.split_at_move, the
    same reading grade.py uses). Returns None when nothing dated says what he plays."""
    book = players.book()
    st = book.state(pid, _spring(cal.season))               # completed seasons only: nothing of cal.season
    person = book.person(pid)
    debut = person.debut if person is not None else None
    debuted = bool(debut is not None and not pd.isna(debut) and debut < date)
    st = dataclasses.replace(st, date=date, debuted=debuted)
    if not debuted:
        return st
    fresh = st.mlb_seasons == 0                              # he debuted this season: no completed season to read
    kind = pos = None
    if cal.in_season and moving:
        before, ok = book.split_at_move(pid, date, frm, to)
        cur = book._sum_stints(before, cal.season)
        st = dataclasses.replace(st, in_season=True, frac_played=cal.frac_played, current=cur, todate_ok=ok,
                                 career_war=st.career_war + cur.war)
        if not fresh:
            kind, pos = book._kind_and_pos(pid, cal.season, st.past, cur, frm)
        elif cur.played:
            # his line with the club he is leaving is all there is: read his role from it, as players.py does
            if cur.ipouts > cur.pa * 0.75 and cur.ipouts > 0:
                kind = "SP" if cur.g > 0 and cur.gs_p / cur.g >= 0.5 else "RP"
                pos = kind
            else:
                kind = "H"
                role = _dated_role(pid, cal.season, _ymd(date))
                pos = (role[1] if role and role[0] == "H" else None) or _app_row_pos(pid, cal.season, frm) or "UT"
    if fresh and kind is None:
        role = _dated_role(pid, cal.season, _ymd(date)) if cal.in_season else None
        if role is None:
            return None
        kind, pos = role
    if kind is not None:
        st = dataclasses.replace(st, kind=kind, pos=pos)
    return st


def _project_state(st: players.PlayerState, consts: dict, cal: Cal) -> list:
    """projection.project() for a state from _mover_state: the same arithmetic, except that a line to date
    is put in 162-game terms with this module's calendar (cal.scale, cal.frac_played), not with the number
    of games the season in progress ended up running to."""
    if not (st.in_season and st.current is not None):
        return projection.project(st, PROJ_SEASONS, consts)
    kind, f = st.kind, st.frac_played
    s = [(projection.war162(l), projection.playing_time(l, kind)) for l in st.past]
    cw = st.current.war * cal.scale
    cp = (st.current.pa if kind == "H" else st.current.ipouts) * cal.scale / projection.FULL[kind]
    eff = [(cw + (1 - f) * s[0][0], cp + (1 - f) * s[0][1]),
           (f * s[0][0] + (1 - f) * s[1][0], f * s[0][1] + (1 - f) * s[1][1]),
           (f * s[1][0] + (1 - f) * s[2][0], f * s[1][1] + (1 - f) * s[2][1])]
    params = [consts["projection"][kind][k] for k in projection.PARAM_NAMES]
    full = projection.curve([[e[0] for e in eff]], [[e[1] for e in eff]], [float(st.age)], params, n=PROJ_SEASONS + 1)[0]
    return [float(max(full[0] * (1.0 - f) if (k == 0 and f > 0) else full[k], 0.0)) for k in range(PROJ_SEASONS)]


def mover_projection(pid: str, date: pd.Timestamp, from_team: str | None, to_team: str | None,
                     consts: dict | None = None) -> list | None:
    """Projected WAR for a man changing clubs on `date`: this season (the rest of it), then the four after.
    The same reading and arithmetic as projection.project(players.book().state(pid, date, from_team,
    to_team), 5, consts), on this module's calendar: identical out of season, and in season different only
    in how far along the season is taken to be (by games played, not by the calendar that was later
    played out). None if he had not debuted or nothing dated says what he plays."""
    date = pd.Timestamp(date)
    consts, _, _ = _resolve(consts)
    cal = season_point(date)
    st = _mover_state(pid, date, from_team, to_team, cal, bool(from_team and to_team))
    if st is None or not st.debuted:
        return None
    return _project_state(st, consts, cal)


def _piece_entry(p: Piece, date: pd.Timestamp, consts: dict, origin: str, frm: str | None, to: str | None,
                 notes: list | None = None, settled: set = frozenset()):
    """(Entry, seasons of control) for a man in the move, read as grade.py reads him. None if the chart
    cannot place him. frm / to: the valuing club on the side it stands (the club he leaves if he is being
    removed, the club he joins if he is being added). settled: ids of the club's men who have been with it
    since before its lineup window began."""
    cal = season_point(date)
    D = _ymd(date)
    fr = franchise(to or frm) if (to or frm) else None
    _, window, lo = _window(fr, D, cal) if fr else (0, 0, 0)
    newcomer = origin == "added"
    st = None
    if p.pid:
        f, t = p.from_team or frm, p.to_team or to
        moving = True if p.moving is None else bool(p.moving)
        if cal.in_season and p.proj is None and moving and not (f and t):
            raise ValueError(
                f"{p.pid}: in season a player in a move needs both clubs. A bare id cannot be valued: if he changes "
                "clubs today give the other club (Piece(pid=..., from_team=...) for a man added, to_team=... for a "
                "man removed); if he is not moving (a what-if, or a free agent with no club) say so with "
                "Piece(pid=..., moving=False), and he is read from completed seasons only")
        moving = moving and bool(f and t)
        st = _mover_state(p.pid, date, f, t, cal, moving)
        if st is not None and st.debuted and st.kind == "RP" and window \
                and _count(p.pid, cal.season, lo, D).get(STARTER, 0) >= SWING_STARTS:
            st = dataclasses.replace(st, kind="SP", pos="SP")       # the lineups show him in the rotation (as _roster)
    if p.proj is not None:
        proj = [float(x) for x in p.proj][:PROJ_SEASONS]
        proj += [0.0] * (PROJ_SEASONS - len(proj))
        if st is not None and st.debuted:
            e = _entry_from_state(st, proj, "given")
            if p.kind:
                pos = p.pos or (p.kind if p.kind != "H" else e.pos)
                elig, reach = _eligibility(p.pid, st.season, pos) if p.kind == "H" else ((), ())
                e = dataclasses.replace(e, kind=p.kind, pos=pos, elig=elig, reach=reach)
        else:
            kind = p.kind
            if kind is None:
                return None
            pos = p.pos or (kind if kind != "H" else "UT")
            if kind == "H" and pos in POS_LABELS:
                elig, reach = (pos,), tuple(SPECTRUM.get(pos, ()))
            else:
                elig, reach = (), ()
            e = Entry(pid=p.pid, name=p.name or "player", kind=kind, pos=pos if kind == "H" else kind, age=0,
                      proj=tuple(proj), elig=elig, reach=reach, origin="given", rookie=True)
    else:
        if st is None or not st.debuted:
            return None
        e = _entry_from_state(st, _project_state(st, consts, cal), origin)
        if not st.in_season:
            e = _rest_of_season(e, cal.frac_left)       # a man read from completed seasons: the rest of this one
    if p.pid:
        e = _with_usage(e, cal.season, D, lo, window, p.pid in settled, newcomer)
    elif newcomer:
        e = dataclasses.replace(e, newcomer=True)
    if p.name:
        e = dataclasses.replace(e, name=p.name)
    n = max(0, int(p.control))
    a = max(0, int(getattr(p, "arrives", 0) or 0))
    on = tuple(a <= k < n for k in range(PROJ_SEASONS))
    if not all(on):
        e = dataclasses.replace(e, proj=tuple(v if on[k] else 0.0 for k, v in enumerate(e.proj)), on_card=on)
    if not getattr(p, "home", True):
        e = dataclasses.replace(e, home=False)
    return dataclasses.replace(e, origin="given" if p.proj is not None else origin), n


OFF_CARD = "not on the big-league card this season"


def _slot_label(place) -> str:
    if place is None:
        return "bench"
    s, k = place
    if s == "SP":
        return f"SP{k}" if k <= ROTATION_SLOTS else f"spare starter {k}"
    if s == "RP":
        return f"RP{k}" if k <= BULLPEN_SLOTS else f"spare reliever {k}"
    return s if k == 1 else f"{s} backup" if k == 2 else f"{s} third string"


def _man(e: Entry | None, h: int = 0) -> dict | None:
    """A man named in a story. recent: his starts by position over the club's lineup window (empty out of
    season); idle: with the club all through the window without a start; rookie: no completed season."""
    return None if e is None else {"pid": e.pid, "name": e.name, "pos": e.pos, "age": e.age, "proj": float(e.proj[h]),
                                   "recent": dict(e.recent), "idle": e.idle, "rookie": e.rookie,
                                   "printable": e.printable, "printable_why": e.printable_why}


def _in_move(x: Entry, moved: frozenset) -> bool:
    """Is this man one of the players of the move itself? (By id, or, for a man with no id, by where
    his Entry came from: only players of the move are ever 'added', 'removed' or 'given'.)"""
    return (x.pid is not None and x.pid in moved) or x.origin != "roster"


def _to_label(x: Entry, card: Deployment, moved: frozenset, word: str) -> str:
    return word if _in_move(x, moved) else _slot_label(card.place(x.pid))


def _find(card: Deployment, e: Entry) -> tuple | None:
    """A man's place on a card: by id, or by identity for a man with no id."""
    if e.pid:
        return card.place(e.pid)
    for s, men in card.strings.items():
        for k, (x, _) in enumerate(men):
            if x is e:
                return s, k + 1
    for name, queue in (("SP", card.rotation), ("RP", card.bullpen)):
        for k, (x, _) in enumerate(queue):
            if x is e:
                return name, k + 1
    return None


def _same(x: Entry, y: Entry) -> bool:
    return x is y or (x.pid is not None and x.pid == y.pid)


def _queue_change(before: Deployment, after: Deployment, s: str) -> tuple:
    """For the rotation ("SP") or the bullpen ("RP"): (regular places, the men who hold a regular place
    after but not before, the men who held one before but not after), each best first."""
    n = ROTATION_SLOTS if s == "SP" else BULLPEN_SLOTS
    b = [x for x, _ in (before.rotation if s == "SP" else before.bullpen)[:n]]
    a = [x for x, _ in (after.rotation if s == "SP" else after.bullpen)[:n]]
    return n, [x for x in a if not any(_same(x, y) for y in b)], [x for x in b if not any(_same(x, y) for y in a)]


def _story_added(e: Entry, before: Deployment, after: Deployment, rc: dict, gone: frozenset = frozenset()) -> dict:
    """Where an added man lands and whom he pushes aside (this season's card). `gone`: ids of the men
    leaving in the same move.

    slot, string  his place on the new card ("SS", "SS backup", "SP3", "spare starter 6", "bench") and the string
    regular       he holds a first-string place, one of the five rotation places or one of seven in the bullpen
    displaces     a hitter: the man who held that position and string before. A pitcher who lands in a
                  regular place (five starters, seven relievers): the man who held a regular place
                  before and no longer does. None when nobody gives way (the place was empty).
                  A dict from _man(): pid, name, pos, age, proj, recent (his starts over the club's last
                  games, by position: a dated fact), idle, rookie, printable (may a screen print his
                  name: Entry.printable_why), printable_why.
    displaced_to  where that man is on the new card, or "leaves in the same move"."""
    place = _find(after, e)
    out = {"pid": e.pid, "name": e.name, "pos": e.pos, "age": e.age, "proj": [float(v) for v in e.proj],
           "slot": _slot_label(place), "string": place[1] if place else None, "displaces": None,
           "displaced_to": None, "regular": False, "printable": True, "printable_why": "in the move",
           "on_card": e.present(0)}
    if not e.present(0):
        out["slot"] = OFF_CARD
        return out
    if place is None:
        return out
    s, k = place
    x = None
    if s in ("SP", "RP"):
        n, entrants, leavers = _queue_change(before, after, s)
        out["regular"] = k <= n
        new = [y for y in entrants if y.origin != "roster"]          # the newcomers among them, best first
        i = next((j for j, y in enumerate(new) if _same(y, e)), None)
        if i is not None and i < len(leavers):
            x = leavers[::-1][i]                                     # the best newcomer bumps the last man
    else:
        out["regular"] = k == 1
        was = before.strings.get(s, [])
        if len(was) >= k:
            x = was[k - 1][0]
    if x is not None and e.home and x.home:
        # a minor leaguer (Piece.home=False) is never said to take, or lose, a named big leaguer's job
        out["displaces"] = _man(x)
        out["displaced_to"] = _to_label(x, after, gone, "leaves in the same move")
    return out


def _story_removed(e: Entry, before: Deployment, after: Deployment, rc: dict, came: frozenset = frozenset(),
                   lineups_read: bool = False) -> dict:
    """Where a removed man stood and who steps up (this season's card). `came`: ids of the men arriving
    in the same move.

    slot, string, regular   as in _story_added, on the old card (idle: he held no place there)
    next_up       a hitter: the man who holds that position and string afterwards. A pitcher who held a
                  regular place: the man who holds a regular place afterwards and did not before. None
                  when nobody steps up. A dict from _man().
    next_up_from  where that man stood on the old card, or "arrives in the same move".
    sidelined     he held no regular place on the old card (idle in season, or no real time last season out of
                  it): what the club loses is a bench man, on any club. on_card: False for a minor leaguer not
                  yet expected in the majors (slot OFF_CARD)."""
    place = _find(before, e)
    out = {"pid": e.pid, "name": e.name, "pos": e.pos, "age": e.age, "proj": [float(v) for v in e.proj],
           "slot": _slot_label(place), "string": place[1] if place else None, "next_up": None,
           "next_up_from": None, "regular": False, "idle": e.idle, "printable": True, "printable_why": "in the move",
           "on_card": e.present(0), "sidelined": _sidelined(e, lineups_read)}
    if not e.present(0):
        out["slot"] = OFF_CARD
        return out
    if place is None:
        return out
    s, k = place
    x = None
    if s in ("SP", "RP"):
        n, entrants, leavers = _queue_change(before, after, s)
        out["regular"] = k <= n
        out_ = [y for y in leavers if y.origin != "roster"]          # the men of the move among them, best first
        i = next((j for j, y in enumerate(out_) if _same(y, e)), None)
        if i is not None and i < len(entrants):
            x = entrants[i]
    else:
        out["regular"] = k == 1
        now = after.strings.get(s, [])
        if len(now) >= k:
            x = now[k - 1][0]
    if x is not None and e.home and x.home:
        out["next_up"] = _man(x)
        out["next_up_from"] = _to_label(x, before, came, "arrives in the same move")
    return out


def _split_also(also, team: str) -> tuple:
    """also -> (pieces that came in first, pieces that went out first). An item is a dict from same_day()
    (its 'way' says which) or a pair ('in' | 'out', player). These men are not being valued, so one without
    the other club is simply read from completed seasons only."""
    ins, outs = [], []
    for x in also or ():
        if isinstance(x, dict) and "way" in x:
            way = x["way"]
            q = Piece(pid=x.get("pid"), from_team=x.get("from_team") or None, to_team=x.get("to_team") or None,
                      name=x.get("name"))
        else:
            way, q = x
            q = _as_piece(q)
        if way not in ("in", "out"):
            raise ValueError(f"also: {way!r} is neither 'in' nor 'out'")
        if q.moving is None:
            q = dataclasses.replace(q, moving=bool(q.from_team if way == "in" else q.to_team))
        (ins if way == "in" else outs).append(q)
    return ins, outs


def marginal(team: str, date: pd.Timestamp, add=(), remove=(), consts: dict | None = None,
             earlier_add=(), earlier_remove=(), also=()) -> Marginal:
    """What a change of personnel is worth to this club, with everything added and removed TOGETHER.

    add, remove   players, each one of: a Lahman id; a moves.Asset (or anything with pid, from_team,
                  to_team); a Piece (for a supplied projection or seasons of control); a dict of Piece fields.
    earlier_add, earlier_remove
                  the club's OTHER moves of the same day that came first (same forms). They are applied to
                  the club before the move is valued and are not part of its value. A chart knows nothing
                  dated on the day itself, so without these a second signing at the same position is valued
                  as if the first had not happened. same_day(team, date) lists the day's moves.
    also          the same thing in one list: the club's other moves of the day that came first, each a
                  dict from same_day() or a pair ('in' | 'out', player). Added to earlier_add / earlier_remove.
                  THE LIMIT when none is given: each move of a day is valued as if it were the club's only
                  move of that day (about a fifth of trade sides fall on such a day).
    The chart is the club's on the morning of `date`. A removed player is always part of the 'before'
    chart (that he is being traded is itself the proof he was there). Players in the move are read as
    grade.py reads them (players.py's reading of the stints finished before the move), on this module's
    calendar. IN SEASON that needs both his clubs: a bare id, or a Piece without the other club, raises
    ValueError; a man who is not really moving must be given as Piece(pid=..., moving=False) and is then
    read from completed seasons only, like any roster member (see Piece.moving).

    Returns a Marginal: by season (this one, the next, the one after) the change through the depth chart
    and the change the old way (the players' own projections added up), the fitted share of each unit's
    change that should be taken from the chart, and the blend of the two; plus, for each man added, whom
    he displaces, and for each man removed, who is next up. In season, the club 'before' the move can
    differ a little from chart(team, date): there the men in the move are read up to the day, like every
    mover, where chart() reads every member from completed seasons.
    A code that is not a club in that season is an error.
    """
    date = pd.Timestamp(date)
    consts, rc, key = _resolve(consts)
    cal = season_point(date)
    fr = _club(team, cal.season)
    D = _ymd(date)
    _, window, lo = _window(fr, D, cal)
    settled = frozenset(m.pid for m in _members(fr, D) if m.how == "played here" or m.since < lo) if window else frozenset()
    skipped, notes = [], []

    def read(items, origin, frm, to, side, record=True):
        out = []
        for x in items:
            p = _as_piece(x)
            got = _piece_entry(p, date, consts, origin, frm, to, notes if record else None, settled)
            if got is None:
                if record:
                    skipped.append({"pid": p.pid, "name": p.name, "side": side,
                                    "why": "no big-league record and no projection given"})
            else:
                out.append(got[0])
        return out

    also_in, also_out = _split_also(also, team)
    adds = read(add, "added", None, team, "add")
    rems = read(remove, "removed", team, None, "remove")
    pre_in = [dataclasses.replace(e, origin="roster", newcomer=False, acquired=True)
              for e in read(list(earlier_add) + also_in, "added", None, team, "add", record=False)]
    pre_out = {e.pid for e in read(list(earlier_remove) + also_out, "removed", team, None, "remove", record=False) if e.pid}
    base, unplaced = _roster(fr, D, key)
    moving = {e.pid for e in adds + rems + pre_in if e.pid} | pre_out
    stay = [e for e in base if e.pid not in moving] + pre_in
    unplaced = tuple(m for m in unplaced if m.pid not in moving)      # a debutant in the move is read as a mover
    before = _build(fr, date, stay + rems, rc, unplaced)
    after = _build(fr, date, stay + adds, rc, unplaced)
    if before.league is not None:
        others = [c for f, c in _league(before.league, D, key).items() if f != fr and _ranked(c)]
        _settle(before, others)
        _settle(after, others)
    chart_delta, old_delta, by_unit, old_by_unit, blend_by_unit, fades, shares, blend = [], [], [], [], [], [], [], []
    kind_unit = {"H": "lineup", "SP": "rotation", "RP": "bullpen"}
    for h in range(HORIZONS):
        b, a = before.cards[h].unit, after.cards[h].unit
        bu = {u: float(a[u] - b[u]) for u in ("lineup", "rotation", "bullpen")}
        ou = {u: 0.0 for u in bu}
        for e in adds:
            ou[kind_unit[e.kind]] += e.proj[h]
        for e in rems:
            ou[kind_unit[e.kind]] -= e.proj[h]
        f = share_at(rc, h, bool(cal.in_season))
        mix = {u: float(f[u] * bu[u] + (1.0 - f[u]) * ou[u]) for u in bu}
        by_unit.append(bu)
        old_by_unit.append({u: float(v) for u, v in ou.items()})
        blend_by_unit.append(mix)
        fades.append(fade_at(rc, h))
        shares.append(f)
        chart_delta.append(float(sum(bu.values())))
        old_delta.append(float(sum(ou.values())))
        blend.append(float(sum(mix.values())))
    gone = frozenset(e.pid for e in rems if e.pid)
    came = frozenset(e.pid for e in adds if e.pid)
    return Marginal(team=code_in(fr, cal.season) or team, date=date,
                    seasons=[cal.season + h for h in range(HORIZONS)],
                    chart=chart_delta, old=old_delta, fade=fades, share=shares, blend=blend, by_unit=by_unit,
                    old_by_unit=old_by_unit, blend_by_unit=blend_by_unit,
                    added=[_story_added(e, before.cards[0], after.cards[0], rc, gone) for e in adds],
                    removed=[_story_removed(e, before.cards[0], after.cards[0], rc, came, before.window > 0)
                             for e in rems],
                    skipped=skipped, notes=notes, before=before, after=after,
                    in_season_share=float(rc.get("in_season_share", IN_SEASON_SHARE)) if cal.in_season else 1.0)


def fade_at(rc: dict, h: int) -> dict:
    """The share of a season's value that runs through the chart, by unit, for the season h ahead:
    all of this season, less of the next, less again of the one after (how much of a chart's edge
    history shows still being there). The same figures are used for a chart drawn in mid-season: the
    study checked charts drawn on 1 July and they are no better at next season than Opening-Day charts."""
    out = {}
    for u in ("lineup", "rotation", "bullpen"):
        f = rc["fade"][u] if isinstance(rc["fade"], dict) else rc["fade"]
        out[u] = float(f[h]) if h < len(f) else 0.0
    return out


def share_at(rc: dict, h: int, in_season: bool = False) -> dict:
    """The share of each unit's change that the blend takes from the chart, for the season h ahead:
    squeeze x fade, times in_season_share for a move made in season.
    squeeze: the share of the chart's cost of crowding that the acquisition test finds being paid, counting
    both men wherever they played (research/roster.md, section 6). Hitters: every reading points the way the
    chart says; the size is not pinned down. Pitchers: it cannot be tested with this design, so pitchers are
    counted the old way (0).
    in_season_share: stated, not fitted (0.5). The test needs whole seasons and cannot be run for a move
    inside one, and an in-season chart cannot see injuries or how anybody is playing; half is a judgment
    call. Constants without a squeeze mean 1."""
    sq = rc.get("squeeze") or {}
    k = float(rc.get("in_season_share", IN_SEASON_SHARE)) if in_season else 1.0
    return {u: float(sq.get(u, 1.0)) * v * k for u, v in fade_at(rc, h).items()}


def cache_clear() -> None:
    """Forget everything computed (the data loaders' own caches are not touched)."""
    for f in (_file_consts, _clubs, _game_days, _season_shape, _outlook, _cal, _bounds_int, _timelines, _deaths,
              _members, _starts, _games, _club_rows, _base, _roster, _chart, _league):
        f.cache_clear()
    _CONSTS_BY_KEY.clear()
