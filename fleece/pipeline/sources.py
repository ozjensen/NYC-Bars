"""Loaders for every raw source. All other modules get their data through here.

Player ids: the pipeline's one player key is the Lahman/Baseball-Reference id
(`pid`, e.g. "ryanno01"). Retrosheet ids ("ryann001") are translated on load via
Lahman's People table. Players who never reached the majors have no id anywhere;
they appear in the transaction file by name only and get pid = None.

Team ids: the pipeline's one team key is the Retrosheet code ("NYA", "CHN").
Baseball-Reference and Lahman codes are translated on load via Lahman's Teams table.
"""
from __future__ import annotations

import functools
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"

FIRST_YEAR = 1969   # first season of moves used by the game
LAST_YEAR = 2020    # last season of moves used by the game
LAHMAN_LAST_YEAR = 2025   # last season in the pinned Lahman release

TRAN_COLS = ["date", "time", "approx", "date2", "approx2", "tid", "player", "type",
             "from_team", "from_lg", "to_team", "to_lg", "draft_type", "draft_round", "pick", "info"]
_RETRO_ID = r"^[a-z\-\'\.]{2,5}[a-z0-9\-]\d{3}$"


def _lahman(name: str, **kw) -> pd.DataFrame:
    return pd.read_csv(RAW / "lahman" / f"{name}.csv", encoding="utf-8-sig", **kw)


# --------------------------------------------------------------------------- people
@functools.lru_cache(maxsize=None)
def people() -> pd.DataFrame:
    """One row per major leaguer: pid, retro_id, name, birth date, debut, final game."""
    p = _lahman("People")
    p = p[p.playerID.notna()].copy()
    out = pd.DataFrame({
        "pid": p.playerID,
        "retro_id": p.retroID,
        "bbref_id": p.bbrefID,
        "name": (p.nameFirst.fillna("") + " " + p.nameLast.fillna("")).str.strip(),
        "birth_year": p.birthYear,
        "birth_month": p.birthMonth.fillna(7),
        "birth_day": p.birthDay.fillna(1),
        "bats": p.bats, "throws": p.throws,
        "debut": pd.to_datetime(p.debut, errors="coerce"),
        "final_game": pd.to_datetime(p.finalGame, errors="coerce"),
    })
    return out.reset_index(drop=True)


@functools.lru_cache(maxsize=None)
def retro_to_pid() -> dict:
    p = people()
    p = p[p.retro_id.notna()]
    return dict(zip(p.retro_id, p.pid))


@functools.lru_cache(maxsize=None)
def bbref_to_pid() -> dict:
    p = people()
    p = p[p.bbref_id.notna()]
    return dict(zip(p.bbref_id, p.pid))


def season_age(pid_birth_year, pid_birth_month, year):
    """Baseball age: age on June 30 of the season."""
    return year - pid_birth_year - (pid_birth_month > 6).astype(int)


# ---------------------------------------------------------------------------- teams
@functools.lru_cache(maxsize=None)
def teams() -> pd.DataFrame:
    """One row per club-season (AL/NL only) keyed by Retrosheet team code."""
    t = _lahman("Teams")
    t = t[t.lgID.isin(["AL", "NL"]) & (t.yearID >= 1960)].copy()
    out = pd.DataFrame({
        "year": t.yearID, "team": t.teamIDretro, "lg": t.lgID, "div": t.divID.fillna(""),
        "team_lahman": t.teamID, "team_br": t.teamIDBR, "franch": t.franchID,
        "name": t["name"], "g": t.G, "w": t.W, "l": t.L, "rank": t["Rank"],
        "div_win": t.DivWin.eq("Y"), "wc_win": t.WCWin.eq("Y"),
        "lg_win": t.LgWin.eq("Y"), "ws_win": t.WSWin.eq("Y"),
        "r": t.R, "ra": t.RA,
    })
    return out.reset_index(drop=True)


@functools.lru_cache(maxsize=None)
def _team_maps():
    t = teams()
    br = {(y, b): r for y, b, r in zip(t.year, t.team_br, t.team)}
    lah = {(y, l): r for y, l, r in zip(t.year, t.team_lahman, t.team)}
    return br, lah


def br_team_to_retro(year: int, team_br: str):
    """Baseball-Reference club code -> Retrosheet code. Seasons newer than the pinned
    Lahman release fall back to the latest season Lahman has."""
    m = _team_maps()[0]
    return m.get((year, team_br)) or m.get((LAHMAN_LAST_YEAR, team_br))


def lahman_team_to_retro(year: int, team_lahman: str):
    return _team_maps()[1].get((year, team_lahman))


# --------------------------------------------------------------------- transactions
@functools.lru_cache(maxsize=None)
def transactions() -> pd.DataFrame:
    """The Retrosheet transaction database, typed.

    Added columns: year/month/day (ints; month or day 0 = unknown), is_id (the player
    field is a Retrosheet id rather than a bare name), pid (Lahman id or None), and
    name_only (a player named in the file who never reached the majors).
    """
    t = pd.read_csv(RAW / "retrosheet" / "tran" / "tran.txt", header=None, names=TRAN_COLS,
                    dtype=str, encoding="latin-1", keep_default_na=False)
    for c in ("type", "player", "from_team", "to_team", "info", "time"):
        t[c] = t[c].str.strip()
    t["type"] = t.type.replace({"FG": "Fg"})      # one row in the file has this typo
    t["year"] = t.date.str[:4].astype(int)
    t["month"] = t.date.str[4:6].astype(int)
    t["day"] = t.date.str[6:8].astype(int)
    t["is_id"] = t.player.str.match(_RETRO_ID)
    t["pid"] = t.player.map(retro_to_pid()).where(t.is_id, None)
    t["name_only"] = (~t.is_id) & (t.player != "")
    t["tid"] = t.tid.astype(int)
    return t


def tran_date(row_or_str) -> pd.Timestamp | None:
    s = row_or_str if isinstance(row_or_str, str) else row_or_str["date"]
    if len(s) != 8 or s[4:6] == "00" or s[6:8] == "00":
        return None
    return pd.Timestamp(year=int(s[:4]), month=int(s[4:6]), day=int(s[6:8]))


# ------------------------------------------------------------------------ game logs
@functools.lru_cache(maxsize=None)
def games() -> pd.DataFrame:
    """One row per regular-season game: date, visiting/home team and league, runs, and
    who won and on what day the result was known.

    Retrosheet game logs have 161 fields; ten are read here.
    Field layout checked against https://www.retrosheet.org/gamelogs/glfields.txt

    Two of those fields change who won or when, and anything that builds standings must
    use them rather than the raw score and date alone:

      field 14, completion of a suspended game. The log files such a game under the day
      it BEGAN, but nobody knew the result until it was finished (usually the next day,
      once 142 days later). `known` is the day the result was known: the completion date
      for these games, the game date for every other game. Standings for a morning must
      count only games with `known` before that morning.

      field 15, forfeit. `forfeit` is "V" or "H" for the club the game was awarded to,
      whatever the score says (three of the five forfeits have a score that points the
      other way or is level), and empty for every other game.

    Who is credited with each game is worked out by credited_wins() below, from the score
    and the forfeit column at the moment it is asked. It is deliberately NOT stored as a
    column: the no-leak test replaces later scores with nonsense, and a stored answer
    would sail through that test untouched.

    `date` stays the day the game began, so the season calendar (first and last game of a
    season, games per club) is unchanged.
    """
    frames = []
    for path in sorted((RAW / "retrosheet" / "gamelogs").glob("gl*.txt")):
        g = pd.read_csv(path, header=None, usecols=[0, 1, 3, 4, 6, 7, 9, 10, 13, 14], dtype=str,
                        encoding="latin-1", keep_default_na=False)
        g.columns = ["date", "dh", "vis", "vis_lg", "home", "home_lg", "vis_r", "home_r", "completion", "forfeit"]
        frames.append(g)
    g = pd.concat(frames, ignore_index=True)
    g["date"] = pd.to_datetime(g.date, format="%Y%m%d")
    g["year"] = g.date.dt.year
    for c in ("vis_r", "home_r"):
        g[c] = pd.to_numeric(g[c], errors="coerce")
    g = g[g.vis_r.notna() & g.home_r.notna()].copy()
    # a suspended game counts from the day it was finished (if that day is in the same season)
    done = pd.to_datetime(g.completion.str[:8], format="%Y%m%d", errors="coerce")
    later = done.notna() & (done.dt.year == g.year)
    g["known"] = g.date.where(~later, done)
    g["forfeit"] = g.forfeit.str.strip().str.upper()
    return g.sort_values(["date", "dh"]).reset_index(drop=True)


def credited_wins(g: pd.DataFrame) -> tuple:
    """(visitor wins, home wins) for each row of a games() table: 1 for the club credited
    with the game, 0 for the other. A forfeit goes to the club it was awarded to. A game
    called level was replayed and counts for nobody (0 and 0)."""
    vis_w = (g.vis_r > g.home_r).astype(int)
    home_w = (g.home_r > g.vis_r).astype(int)
    vis_w = vis_w.where(g.forfeit != "H", 0).where(g.forfeit != "V", 1)
    home_w = home_w.where(g.forfeit != "V", 0).where(g.forfeit != "H", 1)
    return vis_w, home_w


# ------------------------------------------------------------------ Lahman extras
@functools.lru_cache(maxsize=None)
def salaries() -> pd.DataFrame:
    """Lahman Salaries (1985-2016): pid, year, team (Retrosheet code), salary."""
    s = _lahman("Salaries")
    s["team"] = [lahman_team_to_retro(y, t) for y, t in zip(s.yearID, s.teamID)]
    return s.rename(columns={"playerID": "pid", "yearID": "year"})[["pid", "year", "team", "salary"]]


@functools.lru_cache(maxsize=None)
def appearances() -> pd.DataFrame:
    a = _lahman("Appearances")
    a = a[a.yearID >= 1950].copy()
    a["team"] = [lahman_team_to_retro(y, t) for y, t in zip(a.yearID, a.teamID)]
    return a.rename(columns={"playerID": "pid", "yearID": "year"})


@functools.lru_cache(maxsize=None)
def batting() -> pd.DataFrame:
    b = _lahman("Batting")
    b = b[b.yearID >= 1950].copy()
    b["team"] = [lahman_team_to_retro(y, t) for y, t in zip(b.yearID, b.teamID)]
    return b.rename(columns={"playerID": "pid", "yearID": "year"})


@functools.lru_cache(maxsize=None)
def pitching() -> pd.DataFrame:
    p = _lahman("Pitching")
    p = p[p.yearID >= 1950].copy()
    p["team"] = [lahman_team_to_retro(y, t) for y, t in zip(p.yearID, p.teamID)]
    return p.rename(columns={"playerID": "pid", "yearID": "year"})


@functools.lru_cache(maxsize=None)
def awards() -> pd.DataFrame:
    return _lahman("AwardsPlayers").rename(columns={"playerID": "pid", "yearID": "year", "awardID": "award"})


@functools.lru_cache(maxsize=None)
def allstars() -> pd.DataFrame:
    return _lahman("AllstarFull").rename(columns={"playerID": "pid", "yearID": "year"})
