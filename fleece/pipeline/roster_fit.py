"""Fit the depth-chart constants (pipeline/roster.py) on league-wide history.

Run:  python -m pipeline.roster_fit        fits, prints the constants and saves them to constants.json
                                           under "roster" and "_roster_report" (other keys untouched).
                                           About four minutes. Run it again after pipeline.fit
                                           has refitted the projection constants: the charts are built
                                           on those projections.

THIS MODULE LOOKS AT WHAT HAPPENED AFTER EACH CHART DATE. That is what fitting is: a chart
built from what was known before a season is set beside what the club then got. So it
sits on the fitting side, like fit.py, and roster.py must never import it.

Nothing here looks at which moves the game asks about: every club-season is used.

What is fitted, and on what (every club's chart on Opening Day morning, 1969-2019)
  home_margin        how many wins a move off his own position must gain the club before the chart
                     makes it: the value, from a grid, that predicts best out of sample what clubs
                     got at each position
  off_position       what a man dealt to a position he had not played produced, relative to a
                     man at his own position: the discount that reproduces itself
  lineup weights     per win of projection, how much a second-string man, a third-string man and
                     the rest produced for their club, relative to a first-string man
  rotation, bullpen  the same by place in the queue of starters and of relievers (smoothed so
                     that a weight can only go down the queue)
  fade               how much of a chart's edge is still there one and two seasons on, by unit
  squeeze            how much of the cost the chart puts on crowding a unit is really paid: the acquisition
                     test (every winter trade and signing of an established player, the cost the chart
                     predicted that morning against what the club then got). Hitters: between 0 and 1,
                     counting both men wherever they played. Pitchers: 0, stated (it cannot be tested with
                     this design). marginal() blends by it. See SQUEEZE_RULE.
  in_season_share    stated, not fitted (0.5): what every share is multiplied by for a move made in season.
  newcomer_margin    (grade v2 review) in season, a hitter arriving in the move takes the job at his own
                     position only if he projects within this many wins of the man who has been starting there:
                     the value, from a grid, under which the chart's first-string man at his position is most
                     often the man who then started most there over the club's next thirty games, on every
                     in-season trade that brought a hitter, 1970-2019. python -m pipeline.roster_fit newcomer
  typical_fit        (grade v2) what a club's roster does to a hitter's value on average: see TYPICAL_RULE.
The study that chose the forms, with the out-of-sample checks, is research/roster.py -> roster.md.
"""
from __future__ import annotations

import functools
import json

import numpy as np
import pandas as pd

from . import metric, players, projection, roster, seasons, sources

FIT_FIRST, FIT_LAST = 1969, 2019      # chart seasons used (the transaction file is complete through 2021)
DATA_LAST = 2025                      # last season with both WAR and games by position
QUEUE_PLACES = 10                     # places in a queue of arms that get their own weight; the rest share one
OFF_GRID = (0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0)
MARGIN_GRID = (0.0, 0.25, 0.5, 0.75, 1.0, 2.0)   # wins a move off his own position must gain (roster: home_margin)
OFF_START = 0.85                      # the discount assumed while the margin is chosen (re-checked afterwards)
FOLDS = (("fitted on odd seasons, tested on even", 1), ("fitted on even seasons, tested on odd", 0))
BOOT = 400                            # bootstrap draws (whole seasons are resampled)
BUCKETS = roster.FIELD + ("DH", "PH", "SP", "RP")
LINEUP_BUCKETS = roster.FIELD + ("DH", "PH")
MAX_H = roster.PROJ_SEASONS


# =============================================================================== what clubs actually got
@functools.lru_cache(maxsize=None)
def role_outs() -> dict:
    """season -> (outs per start, outs per relief appearance), by least squares on every pitcher
    stint of the season. Used only to split a swingman's WAR between rotation and bullpen."""
    st = metric.player_stints()
    ap = sources.appearances()[["pid", "year", "team", "G_p"]]
    d = st[(st.ipouts > 0) & (st.year >= 1960)].groupby(["pid", "year", "team"], as_index=False)[["ipouts", "gs_p"]].sum()
    d = d.merge(ap, on=["pid", "year", "team"], how="left")
    d["rel"] = (d.G_p.fillna(d.gs_p) - d.gs_p).clip(lower=0)
    out = {}
    for y, g in d.groupby("year"):
        X = np.column_stack([g.gs_p.values, g.rel.values]).astype(float)
        coef = np.linalg.lstsq(X, g.ipouts.values.astype(float), rcond=None)[0]
        out[int(y)] = (float(coef[0]), float(coef[1]))
    return out


@functools.lru_cache(maxsize=None)
def actual() -> pd.DataFrame:
    """What every club got from every player at every slot: one row per season, franchise, player
    and bucket (C ... RF, DH, PH = hitters' games with no position, SP, RP), WAR scaled to 162 games.

    How a player's WAR is split. A club-season of a position player goes to the positions he
    played in proportion to games at each (Lahman Appearances: C, 1B, 2B, 3B, SS, LF, CF, RF,
    DH; a game at two positions counts at both). A pitcher's goes to rotation and bullpen in
    proportion to estimated outs in each role: starts x that season's outs per start against
    relief appearances x outs per relief appearance. A pitcher's batting stays with his
    pitching; a position player's rare mound work goes to the bullpen."""
    st = metric.player_stints()
    st = st[(st.year >= 1966) & (st.year <= DATA_LAST)]
    s = st.groupby(["pid", "year", "team"], as_index=False)[["war", "war_bat", "war_pitch", "pa", "ipouts", "gs_p"]].sum()
    ap = sources.appearances()
    cols = [c for c, _ in roster.POS_COLS]
    s = s.merge(ap[["pid", "year", "team", "G_p"] + cols], on=["pid", "year", "team"], how="left")
    s[["G_p"] + cols] = s[["G_p"] + cols].fillna(0.0)
    ro = role_outs()
    rows = []
    for r in s.itertuples(index=False):
        sc = projection.season_scale(int(r.year))
        fr = roster.franchise(r.team)
        games = np.array([getattr(r, c) for c in cols], dtype=float)
        gsum = games.sum()
        ops, opr = ro.get(int(r.year), (18.0, 4.0))
        so = r.gs_p * ops
        rel = max(r.G_p - r.gs_p, 0.0) * opr
        share_sp = so / (so + rel) if (so + rel) > 0 else (1.0 if r.gs_p > 0 else 0.0)
        pitcher = r.ipouts > 0 and (gsum == 0 or r.ipouts > r.pa * 0.75)
        bat, pit = r.war_bat * sc, r.war_pitch * sc
        if pitcher:
            pit, bat = pit + bat, 0.0
        if pit != 0.0 or r.ipouts > 0:
            if not pitcher:
                share = 0.0                       # a position player on the mound: bullpen
            else:
                share = share_sp
            if share > 0:
                rows.append((int(r.year), fr, r.pid, "SP", pit * share, r.ipouts * share / 600.0 * sc))
            if share < 1:
                rows.append((int(r.year), fr, r.pid, "RP", pit * (1 - share), r.ipouts * (1 - share) / 600.0 * sc))
        if not pitcher and (bat != 0.0 or r.pa > 0):
            if gsum > 0:
                for (c, label), g in zip(roster.POS_COLS, games):
                    if g > 0:
                        rows.append((int(r.year), fr, r.pid, label, bat * g / gsum, r.pa * g / gsum / 650.0 * sc))
            else:
                rows.append((int(r.year), fr, r.pid, "PH", bat, r.pa / 650.0 * sc))
    return pd.DataFrame(rows, columns=["year", "fr", "pid", "bucket", "war", "pt"])


@functools.lru_cache(maxsize=None)
def actual_index() -> dict:
    """Fast lookups into actual(): by (year, franchise, bucket) -> {pid: war}; by (year, franchise, pid) -> war."""
    a = actual()
    by_slot: dict = {}
    by_man: dict = {}
    pt_man: dict = {}
    for y, fr, pid, b, w, pt in zip(a.year, a.fr, a.pid, a.bucket, a.war, a.pt):
        by_slot.setdefault((y, fr, b), {})[pid] = by_slot.get((y, fr, b), {}).get(pid, 0.0) + w
        by_man[(y, fr, pid)] = by_man.get((y, fr, pid), 0.0) + w
        pt_man[(y, fr, pid)] = pt_man.get((y, fr, pid), 0.0) + pt
    anywhere: dict = {}
    pt_anywhere: dict = {}
    for (y, fr, pid), w in by_man.items():
        anywhere[(y, pid)] = anywhere.get((y, pid), 0.0) + w
    for (y, fr, pid), w in pt_man.items():
        pt_anywhere[(y, pid)] = pt_anywhere.get((y, pid), 0.0) + w
    return {"slot": by_slot, "man": by_man, "pt": pt_man, "anywhere": anywhere, "pt_anywhere": pt_anywhere}


# =============================================================================== charts before each season
def chart_date(season: int, when: str = "opening") -> pd.Timestamp:
    """The morning a study chart is drawn: Opening Day, or 1 July for the mid-season check."""
    if when == "opening":
        return seasons.season_bounds()[season][0]
    if when == "july":
        return pd.Timestamp(year=season, month=7, day=1)
    raise ValueError(when)


def frames(first: int = FIT_FIRST, last: int = FIT_LAST, when: str = "opening", off: float | None = None,
           consts: dict | None = None, margin: float | None = None) -> dict:
    """Every club's chart on the chosen morning of every season, as long tables.

    cells   one row per season, club, horizon h, position and string: who was dealt there
            (pid, his projection for season+h, the credited value, native = he has played there,
            home = it is his own position)
    bench   hitters left over after three strings (idle = the lineups show him not starting)
    arms    starters and relievers in queue order
    men     every member with his role, own position and projections
    The deal for horizon h uses the projections for season+h, exactly as roster.chart() deals it
    (roster._deploy): out of season the planned deal, on 1 July the lineups for this season's card and
    no regular place for an idle man on any.
    off, margin: try another discount off position / another margin for keeping a man at his own position."""
    consts, rc, key = roster._resolve(consts)
    rc = dict(rc)
    if off is not None:
        rc["off_position"] = off
    if margin is not None:
        rc["home_margin"] = margin
    cells, bench, arms, men = [], [], [], []
    for S in range(first, last + 1):
        date = chart_date(S, when)
        D = roster._ymd(date)
        cal = roster.season_point(date)
        for lg in ("AL", "NL"):
            dh = roster.has_dh(lg, S)
            for fr in roster.league_clubs(lg, S):
                entries = list(roster._roster(fr, D, key)[0])
                _, window, _ = roster._window(fr, D, cal)
                for e in entries:
                    men.append((S, fr, e.pid, e.kind, e.pos, e.age, e.idle, e.rookie) + tuple(e.proj))
                for h in range(MAX_H):
                    card = roster._deploy(entries, dh, rc, h, window if h == 0 else 0, lineups_read=window > 0)
                    for s, lst in card.strings.items():
                        for k, (e, v) in enumerate(lst):
                            cells.append((S, fr, h, s, k + 1, e.pid, e.proj[h], v, s in e.elig or e.started(s) > 0,
                                          e.pos, s == e.pos))
                    for e in card.bench:
                        bench.append((S, fr, h, e.pid, e.proj[h], bool(roster._sidelined(e, window > 0))))
                    for kind, q in (("SP", card.rotation), ("RP", card.bullpen)):
                        for k, (e, _) in enumerate(q):
                            arms.append((S, fr, h, kind, k + 1, e.pid, e.proj[h],
                                         bool(kind == "SP" and roster._sidelined(e, window > 0))))
    pc = [f"p{h}" for h in range(MAX_H)]
    return {
        "cells": pd.DataFrame(cells, columns=["S", "fr", "h", "slot", "k", "pid", "proj", "v", "native", "pos", "home"]),
        "bench": pd.DataFrame(bench, columns=["S", "fr", "h", "pid", "proj", "idle"]),
        "arms": pd.DataFrame(arms, columns=["S", "fr", "h", "kind", "k", "pid", "proj", "idle"]),
        "men": pd.DataFrame(men, columns=["S", "fr", "pid", "kind", "pos", "age", "idle", "rookie"] + pc),
        "when": when, "off": rc["off_position"], "margin": rc.get("home_margin", 0.0),
    }


def club_seasons(first: int = FIT_FIRST, last: int = FIT_LAST) -> list:
    out = []
    for S in range(first, last + 1):
        for lg in ("AL", "NL"):
            for fr in roster.league_clubs(lg, S):
                out.append((S, fr, lg))
    return out


# =============================================================================== acquisitions
ACQ_MIN_PROJ = 0.3        # an acquisition is looked at only if the man projects for at least this much that season


def acquisitions(first: int = FIT_FIRST, last: int = FIT_LAST, consts: dict | None = None) -> pd.DataFrame:
    """Every trade and free-agent signing that brought a big leaguer to a NEW club, set beside what then
    happened. One row per acquired player.

    Known that morning (from roster.py, nothing later): his projection, where the club's chart would
    put him, the man he pushes out of a regular place ("the incumbent") and that man's projection.
    What happened after (this is the fitting side): what he and the incumbent then did for the club,
    and anywhere, in that season and the two after.

    The club's chart is the one of the morning of the move with the players it sent away in the same
    trade already taken out. A man re-signing with his own club is not an acquisition."""
    consts, rc, key = roster._resolve(consts)
    ix = actual_index()
    book = players.book()
    t = sources.transactions()
    t = t[t.type.isin(["T", "F"]) & t.pid.notna() & (t.to_team != "") & (t.month > 0) & (t.day > 0)
          & (t.year >= first - 1) & (t.year <= last)]
    out_by: dict = {}
    for tid, pid, frm in zip(t.tid[t.type == "T"], t.pid[t.type == "T"], t.from_team[t.type == "T"]):
        out_by.setdefault((int(tid), roster.franchise(frm)), []).append((pid, frm))
    tl = roster._timelines()
    rows = []
    for r in t.itertuples(index=False):
        date = pd.Timestamp(year=int(r.year), month=int(r.month), day=int(r.day))
        sp, frac_left = roster._season_point(date)
        S = sp.season
        if not (first <= S <= last):
            continue
        fr = roster.franchise(r.to_team)
        if roster.code_in(fr, S) is None or roster.league_of(r.to_team, S) is None:
            continue
        D = roster._ymd(date)
        debut = tl["debut"].get(r.pid)
        if debut is None or debut >= D:
            continue
        if roster.where(r.pid, date) == fr:
            continue                                   # his own club: a re-signing, or a paper move
        # a man with no club on file to leave (a signing, a purchase from outside) is read from completed seasons
        piece = roster.Piece(pid=r.pid, from_team=r.from_team or None, to_team=r.to_team, moving=bool(r.from_team))
        got = roster._piece_entry(piece, date, consts, "added", None, r.to_team)
        if got is None:
            continue
        x = got[0]
        if x.proj[0] < ACQ_MIN_PROJ * frac_left:
            continue
        gone = {p for p, _ in out_by.get((int(r.tid), fr), [])} if r.type == "T" else set()
        base = [e for e in roster._entries(fr, D, sp, frac_left, key) if e.pid not in gone and e.pid != x.pid]
        before = roster._build(fr, date, base, rc)
        after = roster._build(fr, date, base + [x], rc)
        story = roster._story_added(x, before.cards[0], after.cards[0], rc)
        disp = story["displaces"]
        # the incumbent at his own position, whether or not the deal lands him there
        if x.kind == "H":
            men = before.cards[0].strings.get(x.pos, [])
            inc = men[0][0] if men else None
        elif x.kind == "SP":
            q = before.cards[0].rotation
            inc = q[roster.ROTATION_SLOTS - 1][0] if len(q) >= roster.ROTATION_SLOTS else None
        else:
            q = before.cards[0].bullpen
            n = roster.BULLPEN_SLOTS
            inc = q[n - 1][0] if len(q) >= n else None
        # first-string hitters at the OTHER positions of the same chart: the comparison group
        others = [men[0][0] for s, men in before.cards[0].strings.items() if men and s != x.pos
                  and (inc is None or men[0][0].pid != inc.pid)]
        row = {"tid": int(r.tid), "type": r.type, "date": date, "S": S, "in_season": bool(sp.in_season),
               "frac_left": frac_left, "fr": fr, "pid": r.pid, "kind": x.kind, "pos": x.pos, "age": x.age,
               "slot": story["slot"], "string": story["string"], "regular": bool(story["regular"]),
               "disp_pid": disp["pid"] if disp else None, "disp_proj": disp["proj"] if disp else np.nan,
               "disp_to": story["displaced_to"] if disp else None,
               "disp_here": ix["man"].get((S, fr, disp["pid"]), 0.0) if disp else np.nan,
               "disp_any": ix["anywhere"].get((S, disp["pid"]), 0.0) if disp else np.nan,
               "disp_pt_here": ix["pt"].get((S, fr, disp["pid"]), 0.0) if disp else np.nan,
               "lg": roster.league_of(r.to_team, S),
               "inc_pid": inc.pid if inc is not None else None,
               "n_other": len(others), "other_proj": float(sum(e.proj[0] for e in others)),
               "other_here": float(sum(ix["man"].get((S, fr, e.pid), 0.0) for e in others)),
               "other_any": float(sum(ix["anywhere"].get((S, e.pid), 0.0) for e in others))}
        for h in range(roster.HORIZONS):
            row[f"p{h}"] = x.proj[h]
            row[f"here{h}"] = ix["man"].get((S + h, fr, r.pid), 0.0)
            row[f"any{h}"] = ix["anywhere"].get((S + h, r.pid), 0.0)
            row[f"pt_here{h}"] = ix["pt"].get((S + h, fr, r.pid), 0.0)
            row[f"inc_p{h}"] = inc.proj[h] if inc is not None else 0.0
            row[f"inc_here{h}"] = ix["man"].get((S + h, fr, inc.pid), 0.0) if inc is not None else 0.0
            row[f"inc_any{h}"] = ix["anywhere"].get((S + h, inc.pid), 0.0) if inc is not None else 0.0
            row[f"inc_pt_here{h}"] = ix["pt"].get((S + h, fr, inc.pid), 0.0) if inc is not None else 0.0
            row[f"inc_pt_any{h}"] = ix["pt_anywhere"].get((S + h, inc.pid), 0.0) if inc is not None else 0.0
            b, a = before.cards[h], after.cards[h]
            row[f"chart{h}"] = a.unit["club"] - b.unit["club"]
            unit = "lineup" if x.kind == "H" else "rotation" if x.kind == "SP" else "bullpen"
            row[f"unit_before{h}"] = b.unit[unit]
            row[f"slot_before{h}"] = b.slot.get(x.pos, np.nan) if x.kind == "H" else np.nan
        row["slot_actual"] = sum(ix["slot"].get((S, fr, x.pos), {}).values()) if x.kind == "H" else np.nan
        # the place the chart gives him: the first-string value there before and after, and what the club got there
        land = story["slot"] if (x.kind == "H" and story["string"] == 1) else None
        row["land"] = land
        row["v1_before"] = before.cards[0].slot.get(land, np.nan) if land else np.nan
        row["v1_after"] = after.cards[0].slot.get(land, np.nan) if land else np.nan
        row["land_actual"] = sum(ix["slot"].get((S, fr, land), {}).values()) if land else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def departures(first: int = FIT_FIRST, last: int = FIT_LAST, consts: dict | None = None) -> pd.DataFrame:
    """The other side of a trade: every hitter with a first-string place who was traded away between
    seasons, and what the next man up then did. One row per departing regular.

    Known that morning: his projection, the man the chart moves into his place and that man's
    projection and former string. After: what the next man did for the club that season, and what the
    club got at the position. The 'after' chart has the players who arrived in the same trade in it."""
    consts, rc, key = roster._resolve(consts)
    ix = actual_index()
    t = sources.transactions()
    t = t[(t.type == "T") & t.pid.notna() & (t.from_team != "") & (t.month > 0) & (t.day > 0)
          & (t.year >= first - 1) & (t.year <= last)]
    tl = roster._timelines()
    by_tid: dict = {}
    for r in t.itertuples(index=False):
        by_tid.setdefault(int(r.tid), []).append(r)
    rows = []
    for tid, grp in by_tid.items():
        r0 = grp[0]
        date = pd.Timestamp(year=int(r0.year), month=int(r0.month), day=int(r0.day))
        sp, frac_left = roster._season_point(date)
        S = sp.season
        if sp.in_season or not (first <= S <= last):
            continue
        D = roster._ymd(date)
        for fr in {roster.franchise(r.from_team) for r in grp}:
            if roster.code_in(fr, S) is None:
                continue
            out_ids = {r.pid for r in grp if roster.franchise(r.from_team) == fr}
            came = []
            for r in grp:
                if r.to_team and roster.franchise(r.to_team) == fr and tl["debut"].get(r.pid, 99999999) < D:
                    got = roster._piece_entry(roster.Piece(pid=r.pid, from_team=r.from_team, to_team=r.to_team,
                                                           moving=bool(r.from_team and r.to_team)),
                                              date, consts, "added", None, r.to_team)
                    if got is not None:
                        came.append(got[0])
            base = roster._entries(fr, D, sp, frac_left, key)
            before = roster._build(fr, date, [e for e in base if e.pid not in {c.pid for c in came}], rc)
            after = roster._build(fr, date, [e for e in base if e.pid not in out_ids] + came, rc)
            came_ids = frozenset(c.pid for c in came)
            for e in before.entries:
                if e.pid not in out_ids or e.kind != "H":
                    continue
                story = roster._story_removed(e, before.cards[0], after.cards[0], rc, came_ids)
                if story["string"] != 1 or story["next_up"] is None:
                    continue
                nxt = story["next_up"]
                slot = story["slot"]
                rows.append({"tid": tid, "date": date, "S": S, "fr": fr, "pid": e.pid, "slot": slot,
                             "p0": e.proj[0], "next_pid": nxt["pid"], "next_p0": nxt["proj"],
                             "next_from": story["next_up_from"],
                             "next_here": ix["man"].get((S, fr, nxt["pid"]), 0.0),
                             "next_pt": ix["pt"].get((S, fr, nxt["pid"]), 0.0),
                             "next_at_slot": ix["slot"].get((S, fr, slot), {}).get(nxt["pid"], 0.0),
                             "v1_before": before.cards[0].slot.get(slot, np.nan),
                             "v1_after": after.cards[0].slot.get(slot, np.nan),
                             "slot_actual": sum(ix["slot"].get((S, fr, slot), {}).values())})
    return pd.DataFrame(rows)


# =============================================================================== is the squeeze real?
EST = {"H": 1.0, "SP": 1.0, "RP": 0.4}      # an "established" acquisition: projected wins that season, by role
UNIT_OF = {"H": "lineup", "SP": "rotation", "RP": "bullpen"}
SQUEEZE_RULE = (
    "LINEUP: the acquisition test read the way that counts both men (the newcomer and the man he pushed aside) "
    "wherever they played that season: wins lost per win of cost the chart predicted, kept between 0 and 1 and "
    "rounded to the nearest 0.05. An incumbent who is moved on and plays elsewhere is not lost wins; that is "
    "trading from surplus. The honest range runs from the newcomer's own line alone (the low end) to the reading "
    "that counts only what the club itself got from the two men (the high end). ROTATION and BULLPEN: 0, stated "
    "and not fitted. The cost of crowding a staff cannot be tested with this design (the cost the chart predicts "
    "for a pitcher is small and tied up with how deep the staff already is, and the test cannot separate depth "
    "from crowding), so pitchers are counted the old way. That is not a finding that crowding pitchers costs nothing. "
    "IN SEASON: every share is multiplied by in_season_share, stated at 0.5: the test needs whole seasons and "
    "cannot be run for a move inside one, and an in-season chart cannot see injuries or this season's form. "
    "A judgment call.")
SQUEEZE_STEP = 0.05


def established(d: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Acquisitions of one role projecting for at least EST wins (scaled to the share of the season left)."""
    return d[(d.kind == kind) & (d.p0 >= EST[kind] * d.frac_left)]


def with_pair(d: pd.DataFrame, kind: str, place_rate: dict) -> pd.DataFrame:
    """Add to a table of acquisitions:
      cost   what the chart says the squeeze costs: the newcomer's projection minus the chart's gain
      G      the 'pair' for the club: the newcomer's wins for the club plus the incumbent's shortfall, which is
             the incumbent's wins for the club minus what a man in his place normally delivers. For hitters
             'normally' is the rate of the first-string men at the other positions of the same charts; for
             pitchers the fitted rate of the 5th starter / the 7th reliever (place_rate).
      G_any  the same pair counting both men's wins wherever they played that season."""
    d = d.copy()
    d["cost"] = d.p0 - d.chart0
    if kind == "H":
        ctl = float(d.other_here.sum() / d.other_proj.sum())
        ctl_any = float(d.other_any.sum() / d.other_proj.sum())
    else:
        ctl = ctl_any = float(place_rate[kind])
    d["G"] = d.here0 + d.inc_here0 - ctl * d.inc_p0
    d["G_any"] = d.any0 + d.inc_any0 - ctl_any * d.inc_p0
    d.attrs["ctl"] = ctl
    d.attrs["ctl_any"] = ctl_any
    return d


def coef_spread(d: pd.DataFrame, cols: list, ycol: str, which: int) -> tuple:
    """Least squares of ycol on a constant and cols: (coefficient of cols[which], its standard error,
    the ends of a 95% interval from resampling whole seasons, cases)."""
    X = np.column_stack([np.ones(len(d))] + [d[c].values.astype(float) for c in cols])
    y = d[ycol].values.astype(float)
    b, se, _ = _ols(X, y)
    _, lo, hi = boot_seasons(d.S.values, lambda ii: np.linalg.lstsq(X[ii], y[ii], rcond=None)[0][which + 1])
    return float(b[which + 1]), float(se[which + 1]), float(lo[0]), float(hi[0]), int(len(d))


def acquisitions_out_of_sample(rc: dict, halves: dict, first: int = FIT_FIRST, last: int = FIT_LAST) -> pd.DataFrame:
    """acquisitions(), with the chart of each move drawn with deployment weights fitted on the OTHER
    half of the seasons (halves: FOLDS name -> weights), so that the cost a chart predicts owes nothing
    to the season it is tested on."""
    from . import fit as _fit
    base = dict(_fit.load())
    parts = []
    for name, parity in FOLDS:                      # weights fitted on seasons of this parity
        c = dict(base)
        c["roster"] = {**rc, **halves[name]}
        A = acquisitions(first, last, consts=c)
        parts.append(A[A.S % 2 != parity])
    return pd.concat(parts, ignore_index=True)


def place_rates(delivery_by_place: dict) -> dict:
    """What the 5th starter and the 7th reliever of an Opening Day chart deliver per win projected."""
    return {"SP": [r for r in delivery_by_place["SP"] if r["place"] == roster.ROTATION_SLOTS][0]["rate"],
            "RP": [r for r in delivery_by_place["RP"] if r["place"] == roster.BULLPEN_SLOTS][0]["rate"]}


def squeeze_test(AO: pd.DataFrame, place_rate: dict) -> dict:
    """The acquisition test, by unit. If the chart is right, each win of cost it predicts shows up as
    a win the pair did not deliver: a coefficient of -1 on cost (with the newcomer's own projection in
    the equation). If adding up projections is right, 0. Winter moves by established players only (the
    pair cannot be measured for a move inside a season: the incumbent's season is one row).

    Per unit: the pair for the club, the pair wherever the two men played, the newcomer alone, how closely
    the predicted cost follows the projection of the man pushed aside (when it follows it very closely the
    test cannot tell a cost of crowding from plain depth), and the share by SQUEEZE_RULE."""
    off = AO[~AO.in_season & AO.inc_pid.notna()]
    out = {}
    for kind in ("H", "SP", "RP"):
        d = with_pair(established(off, kind), kind, place_rate)
        club = coef_spread(d, ["p0", "cost"], "G", 1)
        anyw = coef_spread(d, ["p0", "cost"], "G_any", 1)
        own = coef_spread(d, ["p0", "cost"], "here0", 1)
        own_any = coef_spread(d, ["p0", "cost"], "any0", 1)
        held = coef_spread(d, ["p0", "cost", "inc_p0"], "G", 1)
        found = club[3] < 0                      # the sign is established: the for-the-club interval is below zero
        clip = lambda v: min(max(-v, 0.0), 1.0)
        both = round(round(clip(anyw[0]) / SQUEEZE_STEP) * SQUEEZE_STEP, 2)
        key = lambda t: {"coefficient": round(t[0], 3), "se": round(t[1], 3), "lo": round(t[2], 3), "hi": round(t[3], 3)}
        out[UNIT_OF[kind]] = {
            "cases": club[4], "average_projection": round(float(d.p0.mean()), 3),
            "average_cost_predicted": round(float(d.cost.mean()), 3),
            "cost_90th_percentile": round(float(d.cost.quantile(0.9)), 3),
            "pair_for_the_club": key(club), "pair_wherever_they_played": key(anyw),
            "newcomer_alone": key(own), "newcomer_alone_any_club": key(own_any),
            "pair_with_incumbent_projection_held": key(held),
            "cost_follows_incumbent_projection": round(float(np.corrcoef(d.cost, d.inc_p0)[0, 1]), 3),
            # kept under the old names for readers of earlier reports
            "pair_coefficient": round(club[0], 3), "se": round(club[1], 3), "lo": round(club[2], 3), "hi": round(club[3], 3),
            "found": bool(found), "testable": kind == "H",
            "range": {"low_newcomer_alone": round(clip(own[0]), 2), "both_men_wherever_they_played": round(clip(anyw[0]), 2),
                      "high_for_the_club_only": round(clip(club[0]), 2)},
            "share": float(both) if kind == "H" else 0.0}
    return out


# =============================================================================== small tools
def _pava_down(y, w) -> np.ndarray:
    """Weighted least-squares fit of a sequence that can only go down (pool-adjacent-violators)."""
    blocks = [[float(v), float(max(wt, 1e-9)), 1] for v, wt in zip(y, w)]
    i = 0
    while i < len(blocks) - 1:
        if blocks[i][0] < blocks[i + 1][0] - 1e-12:
            a, b = blocks[i], blocks[i + 1]
            blocks[i] = [(a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1]), a[1] + b[1], a[2] + b[2]]
            del blocks[i + 1]
            i = max(i - 1, 0)
        else:
            i += 1
    out = []
    for v, _, n in blocks:
        out += [v] * n
    return np.array(out)


def _ols(X, y) -> tuple:
    """(coefficients, standard errors, R squared)."""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    r = y - X @ b
    dof = max(len(y) - X.shape[1], 1)
    se = np.sqrt(np.diag((r @ r / dof) * np.linalg.pinv(X.T @ X)))
    tss = float(((y - y.mean()) ** 2).sum())
    return b, se, (1.0 - float(r @ r) / tss if tss > 0 else float("nan"))


def boot_seasons(seasons_col, stat, n: int = BOOT, seed: int = 7) -> tuple:
    """Spread of a statistic when whole seasons are resampled: (standard error, 2.5%, 97.5%).
    `stat` takes an array of row numbers and returns a number or an array."""
    col = np.asarray(seasons_col)
    by = {}
    for i, v in enumerate(col):
        by.setdefault(v, []).append(i)
    keys = sorted(by)
    groups = [np.array(by[k]) for k in keys]
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        draws.append(np.atleast_1d(stat(np.concatenate([groups[j] for j in pick]))))
    d = np.array(draws, dtype=float)
    return d.std(axis=0), np.nanpercentile(d, 2.5, axis=0), np.nanpercentile(d, 97.5, axis=0)


# =============================================================================== who delivered what
def people_frame(F: dict, h: int = 0) -> pd.DataFrame:
    """Every man on every study chart with his place and what he then did: one row per season, club
    and player. group H: place = string 1, 2, 3 or 4 (= left over after three strings); group SP / RP:
    place in the queue. proj = his projection for season S+h; here = his WAR for THIS club in S+h;
    anywhere = for any club; native = dealt to a position he had played (hitters, strings 1-3)."""
    ix = actual_index()
    c = F["cells"][F["cells"].h == h]
    b = F["bench"][F["bench"].h == h]
    a = F["arms"][F["arms"].h == h]
    parts = [pd.DataFrame({"S": c.S, "fr": c.fr, "pid": c.pid, "group": "H", "place": c.k, "proj": c.proj,
                           "credit": c.v, "native": c.native.astype(bool), "slot": c.slot}),
             pd.DataFrame({"S": b.S, "fr": b.fr, "pid": b.pid, "group": "H", "place": 4, "proj": b.proj,
                           "credit": b.proj, "native": True, "slot": "-"}),
             pd.DataFrame({"S": a.S, "fr": a.fr, "pid": a.pid, "group": a.kind, "place": a.k, "proj": a.proj,
                           "credit": a.proj, "native": True, "slot": a.kind})]
    P = pd.concat(parts, ignore_index=True)
    P["here"] = [ix["man"].get((S + h, fr, pid), 0.0) for S, fr, pid in zip(P.S, P.fr, P.pid)]
    P["anywhere"] = [ix["anywhere"].get((S + h, pid), 0.0) for S, pid in zip(P.S, P.pid)]
    P["at_slot"] = [ix["slot"].get((S + h, fr, s), {}).get(pid, 0.0) for S, fr, s, pid in zip(P.S, P.fr, P.slot, P.pid)]
    return P


def delivery(P: pd.DataFrame, group: str, places: int, col: str = "here") -> pd.DataFrame:
    """Per win of projection, wins delivered, by place (the last row pools every place past `places`)."""
    d = P[P.group == group].copy()
    d["pl"] = d.place.clip(upper=places + 1)
    g = d.groupby("pl").agg(men=("pid", "size"), proj=("proj", "sum"), got=(col, "sum"))
    g["rate"] = g.got / g.proj
    g["proj_per_man"] = g.proj / g.men
    g["got_per_man"] = g.got / g.men
    return g


def weights_from(P: pd.DataFrame) -> dict:
    """The deployment weights from a people_frame: delivery by place relative to the regulars, smoothed
    so that it can only go down the queue, never above 1."""
    out = {}
    g = delivery(P, "H", 3)
    rate = _pava_down(g.rate.values, g.proj.values)
    rel = np.clip(rate / rate[0], 0.0, 1.0)
    out["lineup"] = {"w": [round(float(x), 2) for x in rel[:3]], "rest": round(float(rel[3]), 2) if len(rel) > 3 else 0.0}
    for group, key, name, regular in (("SP", "rotation", "a", roster.ROTATION_SLOTS), ("RP", "bullpen", "b", roster.BULLPEN_SLOTS)):
        g = delivery(P, group, QUEUE_PLACES)
        rate = _pava_down(g.rate.values, g.proj.values)
        base = float(g.got.values[:regular].sum() / g.proj.values[:regular].sum())     # the regular places as a group
        rel = np.clip(rate / base, 0.0, 1.0)
        out[key] = {name: [round(float(x), 2) for x in rel[:QUEUE_PLACES]],
                    "rest": round(float(rel[QUEUE_PLACES]), 2) if len(rel) > QUEUE_PLACES else 0.0}
    return out


# =============================================================================== the discount off position
def off_profile(first: int = FIT_FIRST, last: int = FIT_LAST, grid: tuple = OFF_GRID, margin: float | None = None) -> list:
    """For each candidate discount: deal every chart with it, then see what the first-string men who
    were dealt to a position they had NOT played delivered per win of projection, relative to the
    first-string men at their own positions. The discount that reproduces itself is the fitted one."""
    rows = []
    for off in grid:
        P = people_frame(frames(first, last, off=off, margin=margin))
        d = P[(P.group == "H") & (P.place == 1)]
        nat, non = d[d.native], d[~d.native]
        dh, fld = non[non.slot == "DH"], non[non.slot != "DH"]
        r_nat = float(nat.here.sum() / nat.proj.sum())

        def rel(x):
            return float(x.here.sum() / x.proj.sum() / r_nat) if len(x) and x.proj.sum() > 0 else float("nan")
        rows.append({"off": off, "men_off_position": int(len(non)), "delivered_relative": round(rel(non), 3),
                     "in_the_field": int(len(fld)), "field_relative": round(rel(fld), 3),
                     "at_dh": int(len(dh)), "dh_relative": round(rel(dh), 3)})
    return rows


def off_from(profile: list) -> float:
    """Where 'delivered relative to a man at his own position' crosses the discount assumed."""
    xs = [r["off"] for r in profile]
    gap = [r["delivered_relative"] - r["off"] for r in profile]
    for i in range(len(xs) - 1):
        if gap[i] >= 0 > gap[i + 1]:
            t = gap[i] / (gap[i] - gap[i + 1])
            return round(float(xs[i] + t * (xs[i + 1] - xs[i])), 2)
    return float(xs[int(np.argmin(np.abs(gap)))])


# =============================================================================== club tables
def _targets() -> dict:
    """(season, franchise, bucket) -> WAR the club got there, plus unit totals under 'lineup', 'rotation',
    'bullpen', 'pitching', 'club'."""
    a = actual()
    out = a.groupby(["year", "fr", "bucket"]).war.sum().to_dict()
    for (y, fr, b), w in list(out.items()):
        unit = "lineup" if b in LINEUP_BUCKETS else ("rotation" if b == "SP" else "bullpen")
        out[(y, fr, unit)] = out.get((y, fr, unit), 0.0) + w
        if unit != "lineup":
            out[(y, fr, "pitching")] = out.get((y, fr, "pitching"), 0.0) + w
        out[(y, fr, "club")] = out.get((y, fr, "club"), 0.0) + w
    return out


TARGETS = roster.FIELD + ("DH", "lineup", "rotation", "bullpen", "pitching", "club")


def unit_frame(F: dict, rc: dict, horizons: tuple = (0, 1, 2)) -> pd.DataFrame:
    """One row per season, club and horizon: the chart's value at every position and unit with the
    weights `rc` (columns c_*), the old way's number (columns o_*: the members' own projections added
    up, a position getting every man whose main position it is), and what the club then got (y_*)."""
    cells, bench, arms, men = F["cells"], F["bench"], F["arms"], F["men"]
    w, w_rest = rc["lineup"]["w"], rc["lineup"].get("rest", 0.0)
    tg = _targets()
    rows = []
    for h in horizons:
        c = cells[cells.h == h]
        first = c[c.k == 1].pivot_table(index=["S", "fr"], columns="slot", values="v", aggfunc="sum")
        idx = first.index
        out = pd.DataFrame(index=idx)
        for s in roster.FIELD + ("DH",):
            out[f"c_{s}"] = first[s] if s in first.columns else np.nan
        wk = c.k.map(lambda k: roster._weight(w, int(k) - 1, w_rest))
        bq = (c.v * wk).where(c.k >= 2, 0.0).groupby([c.S, c.fr]).sum().reindex(idx).fillna(0.0)
        bl = bench[bench.h == h].groupby(["S", "fr"]).proj.sum().reindex(idx).fillna(0.0) * w_rest
        out["c_bench"] = bq + bl
        out["c_lineup"] = out[[f"c_{s}" for s in roster.FIELD + ("DH",)]].sum(axis=1) + out.c_bench
        for kind, key, name, col in (("SP", "rotation", "a", "c_rotation"), ("RP", "bullpen", "b", "c_bullpen")):
            q = arms[(arms.h == h) & (arms.kind == kind)]
            ws, rest = rc[key][name], rc[key].get("rest", 0.0)
            wq = q.k.map(lambda k: roster._weight(ws, int(k) - 1, rest))
            out[col] = (q.proj * wq).groupby([q.S, q.fr]).sum().reindex(idx).fillna(0.0)
        out["c_pitching"] = out.c_rotation + out.c_bullpen
        out["c_club"] = out.c_lineup + out.c_pitching
        m = men.assign(p=men[f"p{h}"])
        by_pos = m[m.kind == "H"].pivot_table(index=["S", "fr"], columns="pos", values="p", aggfunc="sum")
        for s in roster.FIELD + ("DH",):
            out[f"o_{s}"] = by_pos[s].reindex(idx).fillna(0.0) if s in by_pos.columns else 0.0
        kind_sum = m.pivot_table(index=["S", "fr"], columns="kind", values="p", aggfunc="sum").reindex(idx).fillna(0.0)
        out["o_lineup"], out["o_rotation"], out["o_bullpen"] = kind_sum["H"], kind_sum["SP"], kind_sum["RP"]
        out["o_pitching"] = out.o_rotation + out.o_bullpen
        out["o_club"] = out.o_lineup + out.o_pitching
        out = out.reset_index()
        out["h"] = h
        for t in TARGETS:
            out[f"y_{t}"] = [tg.get((S + h, fr, t), np.nan) for S, fr in zip(out.S, out.fr)]
        out.loc[out.S + h > DATA_LAST, [f"y_{t}" for t in TARGETS]] = np.nan
        rows.append(out)
    return pd.concat(rows, ignore_index=True)


def slot_frame(U: pd.DataFrame) -> pd.DataFrame:
    """unit_frame stacked to one row per season, club, horizon and position (the DH only where the
    chart had one)."""
    parts = []
    for s in roster.FIELD + ("DH",):
        d = U[["S", "fr", "h", f"c_{s}", f"o_{s}", f"y_{s}"]].copy()
        d.columns = ["S", "fr", "h", "c", "o", "y"]
        d["slot"] = s
        parts.append(d[d.c.notna() & d.y.notna()])
    return pd.concat(parts, ignore_index=True)


# =============================================================================== the fade
def fade_slopes(U: pd.DataFrame, horizons: tuple = (0, 1, 2)) -> dict:
    """Per win of chart value, how much shows up h seasons on.
    lineup    what a club got at a position in season S+h on the chart's first-string value there
    rotation, bullpen   the club's pitching WAR in S+h on the chart's rotation and bullpen values together
                        (together, because men the chart has as relievers start games and the other way)"""
    T = slot_frame(U)
    out = {"lineup": [], "rotation": [], "bullpen": []}
    for h in horizons:
        d = T[T.h == h]
        b, _, _ = _ols(np.column_stack([np.ones(len(d)), d.c]), d.y)
        out["lineup"].append(float(b[1]))
        d = U[(U.h == h) & U.y_pitching.notna()]
        b, _, _ = _ols(np.column_stack([np.ones(len(d)), d.c_rotation, d.c_bullpen]), d.y_pitching)
        out["rotation"].append(float(b[1]))
        out["bullpen"].append(float(b[2]))
    return out


def fade_from(slopes: dict) -> dict:
    """Slopes relative to this season's, kept between 0 and 1 and never rising."""
    out = {}
    for unit, v in slopes.items():
        rel = [1.0]
        for x in v[1:]:
            rel.append(float(min(max(x / v[0], 0.0), rel[-1])))
        out[unit] = [round(x, 2) for x in rel]
    return out


# =============================================================================== three predictors, out of sample
def _fit_line(x, y) -> tuple:
    b, _, _ = _ols(np.column_stack([np.ones(len(x)), x]), y)
    return float(b[0]), float(b[1])


def compare(F: dict, off_fixed: dict, horizons: tuple = (0, 1, 2)) -> pd.DataFrame:
    """Three ways to predict what a club gets at each position and unit, each tested on seasons it was
    not fitted on: (a) the members' own projections added up, (b) the depth chart, (c) the league
    average. (a) and (b) each get one straight line (level and slope) fitted on the training seasons;
    the chart's weights are refitted on the training seasons too. Rows: horizon, target; columns: test
    cases, the spread of the target, and each predictor's typical miss (RMSE) and share of the spread
    explained (1 - its squared error / the league average's)."""
    P = people_frame(F)
    parity = {1: P.S % 2 == 1, 0: P.S % 2 == 0}
    preds = []
    for _, train_parity in FOLDS:
        rc = dict(off_fixed)
        rc.update(weights_from(P[parity[train_parity]]))
        U = unit_frame(F, rc, horizons)
        tr = U[U.S % 2 == train_parity]
        te = U[U.S % 2 != train_parity]
        for h in horizons:
            a, b = tr[tr.h == h], te[te.h == h]
            for t in TARGETS:
                aa = a[a[f"y_{t}"].notna() & a[f"c_{t}"].notna()]
                bb = b[b[f"y_{t}"].notna() & b[f"c_{t}"].notna()]
                if len(aa) < 30 or len(bb) < 30:
                    continue
                mean = float(aa[f"y_{t}"].mean())
                c0, c1 = _fit_line(aa[f"c_{t}"], aa[f"y_{t}"])
                o0, o1 = _fit_line(aa[f"o_{t}"], aa[f"y_{t}"])
                preds.append(pd.DataFrame({"h": h, "target": t, "y": bb[f"y_{t}"].values, "avg": mean,
                                           "old": o0 + o1 * bb[f"o_{t}"].values,
                                           "chart": c0 + c1 * bb[f"c_{t}"].values}))
    d = pd.concat(preds, ignore_index=True)
    rows = []
    for (h, t), g in d.groupby(["h", "target"], sort=False):
        sse = {k: float(((g.y - g[k]) ** 2).sum()) for k in ("avg", "old", "chart")}
        rows.append({"h": int(h), "target": t, "n": int(len(g)), "sd": float(g.y.std()),
                     "rmse_avg": float(np.sqrt(sse["avg"] / len(g))), "rmse_old": float(np.sqrt(sse["old"] / len(g))),
                     "rmse_chart": float(np.sqrt(sse["chart"] / len(g))),
                     "r2_old": 1.0 - sse["old"] / sse["avg"], "r2_chart": 1.0 - sse["chart"] / sse["avg"]})
    # all positions pooled (one row per club and position)
    pos = d[d.target.isin(roster.FIELD + ("DH",))]
    for h, g in pos.groupby("h"):
        sse = {k: float(((g.y - g[k]) ** 2).sum()) for k in ("avg", "old", "chart")}
        rows.append({"h": int(h), "target": "any position", "n": int(len(g)), "sd": float(g.y.std()),
                     "rmse_avg": float(np.sqrt(sse["avg"] / len(g))), "rmse_old": float(np.sqrt(sse["old"] / len(g))),
                     "rmse_chart": float(np.sqrt(sse["chart"] / len(g))),
                     "r2_old": 1.0 - sse["old"] / sse["avg"], "r2_chart": 1.0 - sse["chart"] / sse["avg"]})
    return pd.DataFrame(rows)


# =============================================================================== the fit
def margin_profile(first: int = FIT_FIRST, last: int = FIT_LAST, off: float = OFF_START, grid: tuple = MARGIN_GRID) -> list:
    """For each candidate margin (the wins a move off his own position must gain the club before the chart
    makes it): how well the chart then predicts, out of sample, what clubs got at each position this season;
    how many first-string men end up off their own position; and how many first-string men who then played
    regularly for the club played mostly where the chart had them."""
    a = actual()
    a = a[a.bucket.isin(roster.FIELD + ("DH",))]
    main = a.sort_values("pt").groupby(["year", "fr", "pid"]).tail(1).set_index(["year", "fr", "pid"]).bucket.to_dict()
    ptot = a.groupby(["year", "fr", "pid"]).pt.sum().to_dict()
    rows = []
    for m in grid:
        F = frames(first, last, off=off, margin=m)
        cm = compare(F, {"off_position": off}, horizons=(0,))
        r = cm[cm.target == "any position"].iloc[0]
        c = F["cells"]
        c = c[(c.h == 0) & (c.k == 1)]
        reg = [(main.get((S, fr, pid)) == slot) for S, fr, slot, pid in zip(c.S, c.fr, c.slot, c.pid)
               if ptot.get((S, fr, pid), 0.0) >= 0.3]
        rows.append({"margin": m, "r2_depth_chart": round(float(r.r2_chart), 4), "rmse_depth_chart": round(float(r.rmse_chart), 4),
                     "first_string_off_own_position": round(float((~c.home).mean()), 4),
                     "first_string_where_never_played": round(float((~c.native).mean()), 4),
                     "regulars_who_played_mostly_there": round(float(np.mean(reg)), 4), "regulars": int(len(reg))})
    return rows


def margin_from(profile: list) -> float:
    """The margin that predicts best out of sample (the smaller one on a tie)."""
    best = max(profile, key=lambda r: (r["r2_depth_chart"], -r["margin"]))
    return float(best["margin"])


def fit(first: int = FIT_FIRST, last: int = FIT_LAST, verbose: bool = True, keep: dict | None = None) -> dict:
    """Fit every depth-chart constant. Returns {"roster": {...}, "_roster_report": {...}}.
    keep: an empty dict to be filled with the working tables (for the study, which reuses them)."""
    say = print if verbose else (lambda *a, **k: None)
    say("  the margin for keeping a man at his own position ...")
    mprof = margin_profile(first, last, off=OFF_START)
    margin = margin_from(mprof)
    say(f"    home_margin = {margin}")
    say("  the discount off position ...")
    prof = off_profile(first, last, margin=margin)
    off = off_from(prof)
    say(f"    off_position = {off}")
    mprof2 = margin_profile(first, last, off=off)
    if margin_from(mprof2) != margin:                  # the two were chosen one after the other: settle them together
        margin = margin_from(mprof2)
        prof = off_profile(first, last, margin=margin)
        off = off_from(prof)
        mprof2 = margin_profile(first, last, off=off)
        say(f"    settled together: home_margin = {margin}, off_position = {off}")
    F = frames(first, last, off=off, margin=margin)
    P = people_frame(F)
    w = weights_from(P)
    rc = {"off_position": off, "home_margin": margin, **w}
    say(f"    lineup {w['lineup']}\n    rotation {w['rotation']}\n    bullpen {w['bullpen']}")
    U = unit_frame(F, rc, horizons=(0, 1, 2, 3, 4))
    slopes = fade_slopes(U, horizons=(0, 1, 2, 3, 4))
    fade_all = fade_from(slopes)
    fade = {k: v[:roster.HORIZONS] for k, v in fade_all.items()}
    rc["fade"] = fade
    say(f"    fade {fade}")
    # how well it predicts, out of sample
    cmp_ = compare(F, {"off_position": off, "home_margin": margin})
    kept = cmp_[cmp_.target.isin(["any position", "lineup", "rotation", "bullpen", "pitching", "club"])]
    # the weights when fitted on each half of the seasons (how much they move)
    halves = {name: weights_from(P[P.S % 2 == par]) for name, par in FOLDS}
    # bootstrap spread of the delivery rates behind the weights
    spread = {}
    for group, places in (("H", 3), ("SP", QUEUE_PLACES), ("RP", QUEUE_PLACES)):
        d = P[P.group == group]
        pl = d.place.clip(upper=places + 1).values
        proj, got = d.proj.values, d.here.values

        def stat(ii, pl=pl, proj=proj, got=got, places=places):
            num = np.bincount(pl[ii], weights=got[ii], minlength=places + 2)[1:]
            den = np.bincount(pl[ii], weights=proj[ii], minlength=places + 2)[1:]
            return num / np.where(den > 0, den, np.nan)
        se, lo, hi = boot_seasons(d.S.values, stat)
        g = delivery(P, group, places)
        spread[group] = [{"place": int(k), "men": int(r.men), "projected_per_man": round(float(r.proj_per_man), 3),
                          "delivered_per_man": round(float(r.got_per_man), 3), "rate": round(float(r.rate), 3),
                          "se": round(float(se[i]), 3), "lo": round(float(lo[i]), 3), "hi": round(float(hi[i]), 3)}
                         for i, (k, r) in enumerate(g.iterrows())]
    say("  the acquisition test (is the cost of a squeeze really paid?) ...")
    rc["squeeze"] = {"lineup": 1.0, "rotation": 1.0, "bullpen": 1.0}      # (not used by the test: it reads the chart, not the blend)
    AO = acquisitions_out_of_sample(rc, halves, first, last)
    sq = squeeze_test(AO, place_rates(spread))
    rc["squeeze"] = {u: v["share"] for u, v in sq.items()}
    rc["in_season_share"] = roster.IN_SEASON_SHARE          # stated, not fitted (SQUEEZE_RULE)
    say(f"    squeeze {rc['squeeze']}")
    if keep is not None:
        keep.update({"F": F, "P": P, "U": U, "compare": cmp_, "acq_oos": AO})
    report = {
        "seasons": [first, last], "club_seasons": int(U[U.h == 0].shape[0]),
        "home_margin_profile": mprof2,
        "home_margin_profile_at_start_discount": mprof,
        "off_position_profile": prof,
        "delivery_by_place": spread,
        "weights_by_half": halves,
        "squeeze_test": sq,
        "squeeze_rule": SQUEEZE_RULE,
        "fade_slopes": {k: [round(x, 3) for x in v] for k, v in slopes.items()},
        "fade_through_five_seasons": fade_all,
        "out_of_sample": [{"seasons_ahead": int(r.h), "target": r.target, "n": int(r.n),
                           "rmse_league_average": round(float(r.rmse_avg), 3),
                           "rmse_sum_of_projections": round(float(r.rmse_old), 3),
                           "rmse_depth_chart": round(float(r.rmse_chart), 3),
                           "r2_sum_of_projections": round(float(r.r2_old), 3),
                           "r2_depth_chart": round(float(r.r2_chart), 3)} for r in kept.itertuples()],
        "method": "weights = wins delivered for the club per win of projection, by place, relative to the regulars; "
                  "see research/roster.md",
    }
    return {"roster": rc, "_roster_report": report}


# =============================================================================== the typical club (grade v2)
TYPICAL_RULE = (
    "What a club's roster does to a hitter's value ON AVERAGE: for every hitter added to a new club (the "
    "acquisitions above: trades and signings, projecting for at least 0.3 wins that season) and every hitter "
    "traded away by a club he was on (projecting for at least 0.3 wins), the change through the depth chart minus "
    "the change the old way, divided by the man's own projection, season by season (this season, next, the one "
    "after), as a ratio of sums. Winter moves and moves made in season are kept apart. Unblended: the grade "
    "multiplies it by the same share (squeeze x fade, x in_season_share in season) that marginal() applies, so "
    "'the typical club' and 'this club' are measured with one yardstick. Pitchers: none (their squeeze is 0). "
    "Departing hitters who held no regular place on their club's card (idle in season; no real time last season "
    "out of it) are averaged on their own (hitter_removed_sidelined): such a man is a bench man on any club's "
    "chart, so what that takes off his value is the same for the typical club and cancels out of need.")


def _removals(first: int, last: int, consts: dict | None = None) -> pd.DataFrame:
    """Every hitter traded away by a club he was on, valued by removing him ALONE from that morning's chart.
    One row per departing hitter: chart{h} and old{h} (= -his projection) by season, in_season."""
    consts, rc, key = roster._resolve(consts)
    t = sources.transactions()
    t = t[(t.type == "T") & t.pid.notna() & (t.from_team != "") & (t.month > 0) & (t.day > 0)
          & (t.year >= first - 1) & (t.year <= last)]
    by_club: dict = {}
    for r in t.itertuples(index=False):
        date = pd.Timestamp(year=int(r.year), month=int(r.month), day=int(r.day))
        by_club.setdefault((roster.franchise(r.from_team), date), set()).add(r.pid)
    rows = []
    for (fr, date), pids in sorted(by_club.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        sp, frac_left = roster._season_point(date)
        S = sp.season
        if not (first <= S <= last) or roster.code_in(fr, S) is None:
            continue
        D = roster._ymd(date)
        base = roster._entries(fr, D, sp, frac_left, key)
        mine = [e for e in base if e.pid in pids and e.kind == "H" and e.proj[0] >= ACQ_MIN_PROJ * frac_left]
        if not mine:
            continue
        before = roster._build(fr, date, base, rc)
        for e in mine:
            after = roster._build(fr, date, [x for x in base if x.pid != e.pid], rc)
            row = {"date": date, "S": S, "fr": fr, "pid": e.pid, "in_season": bool(sp.in_season),
                   "sidelined": bool(roster._sidelined(e, before.window > 0))}
            for h in range(roster.HORIZONS):
                row[f"p{h}"] = float(e.proj[h])
                row[f"chart{h}"] = float(after.cards[h].unit["lineup"] - before.cards[h].unit["lineup"])
            rows.append(row)
    return pd.DataFrame(rows)


def typical_fit(first: int = FIT_FIRST, last: int = FIT_LAST, consts: dict | None = None,
                verbose: bool = True) -> dict:
    """{"typical_fit": ...} for constants["roster"], and its report. See TYPICAL_RULE."""
    say = print if verbose else (lambda *a, **k: None)
    say("  the typical club: hitters added ...")
    A = acquisitions(first, last, consts)
    A = A[A.kind == "H"]
    say(f"    {len(A)} hitters added; hitters removed ...")
    Rm = _removals(first, last, consts)
    say(f"    {len(Rm)} hitters removed")
    out, rep = {}, {}
    # a man who held no regular place on his club's card (idle in season, no real time last season out of it) is
    # a bench man on ANY club's chart: his own average, so that what his idleness takes off his value cancels out of
    # 'need' (grade v2 review: a hurt regular was booked as need) and the other departures are not mixed with his
    side = Rm.sidelined.astype(bool) if "sidelined" in Rm.columns else pd.Series(False, index=Rm.index)
    for name, d, sign in (("hitter_added", A, 1.0), ("hitter_removed", Rm[~side], -1.0),
                           ("hitter_removed_sidelined", Rm[side], -1.0)):
        out[name], rep[name] = {}, {}
        for when, part in (("winter", d[~d.in_season]), ("in_season", d[d.in_season])):
            ratios, ns = [], []
            for h in range(roster.HORIZONS):
                p = part[f"p{h}"].values.astype(float)
                ch = part[f"chart{h}"].values.astype(float)
                old = sign * p
                den = float(p.sum())
                ratios.append(round(float((ch - old).sum() / den), 4) if den > 0 else 0.0)
                ns.append(int(len(part)))
            out[name][when] = ratios
            # the spread of the ratio, from resampling whole seasons (this season's ratio)
            if len(part) > 20:
                p0, c0 = part.p0.values.astype(float), part.chart0.values.astype(float)
                _, lo, hi = boot_seasons(part.S.values, lambda ii, p0=p0, c0=c0: np.array(
                    [((c0[ii] - sign * p0[ii]).sum()) / p0[ii].sum()]))
                ci = [round(float(lo[0]), 4), round(float(hi[0]), 4)]
            else:
                ci = None
            rep[name][when] = {"cases": int(len(part)), "ratio_by_season": ratios, "this_season_95pct": ci,
                               "average_projection_this_season": round(float(part.p0.mean()), 3) if len(part) else None}
    if "pos" in A.columns:
        reg = A[A.regular] if "regular" in A.columns else A
        rep["hitter_added"]["winter_regulars_only"] = round(float(
            ((reg[~reg.in_season].chart0 - reg[~reg.in_season].p0).sum()) / max(reg[~reg.in_season].p0.sum(), 1e-9)), 4)
    rep["rule"] = TYPICAL_RULE
    rep["seasons"] = [first, last]
    say(f"    typical fit per win: {out}")
    return {"typical_fit": out, "report": rep}


NEWCOMER_GRID = (-1.0, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0, 1.5, None)    # None: he always claims (the old rule)
NEWCOMER_NO_MID = (1981, 1994, 2020)


def newcomer_margin(first: int = 1970, last: int = FIT_LAST, consts: dict | None = None, verbose: bool = True) -> dict:
    """Fit roster "newcomer_margin" on who STARTED (the answers; never an input to a chart). Every in-season trade
    that brought a hitter with a big-league record and a fielding position to a club, with 20 or more of the
    club's games to come: the chart's card for that morning with the newcomers in, under each margin, against the
    man who started most at the newcomer's own position over the club's next thirty games."""
    import collections
    say = print if verbose else (lambda *a, **k: None)
    consts, rc, key = roster._resolve(consts)
    t = sources.transactions()
    t = t[(t.type == "T") & t.pid.notna() & (t.to_team != "") & (t.month > 0) & (t.day > 0) & (t.year >= first)
          & (t.year <= last) & ~t.year.isin(NEWCOMER_NO_MID)]
    groups = collections.defaultdict(list)
    for r in t.itertuples(index=False):
        groups[(r.to_team, pd.Timestamp(year=int(r.year), month=int(r.month), day=int(r.day)))].append(r)
    score = {m: [0, 0, 0, 0] for m in NEWCOMER_GRID}
    lineups: dict = {}
    for (team, date), rs in sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        cal = roster.season_point(date)
        if not cal.in_season:
            continue
        try:
            fr = roster._club(team, cal.season)
        except Exception:
            continue
        D = roster._ymd(date)
        _, window, lo = roster._window(fr, D, cal)
        if not window:
            continue
        settled = frozenset(m.pid for m in roster._members(fr, D) if m.how == "played here" or m.since < lo)
        adds = []
        for r in rs:
            try:
                got = roster._piece_entry(roster.Piece(pid=r.pid, from_team=r.from_team or None, to_team=r.to_team),
                                          date, consts, "added", None, team, None, settled)
            except Exception:
                got = None
            if got and got[0].kind == "H" and got[0].pos in roster.FIELD:
                adds.append(got[0])
        if not adds:
            continue
        base, _ = roster._roster(fr, D, key)
        ids = {e.pid for e in adds}
        entries = [e for e in base if e.pid not in ids] + adds
        lg = roster._clubs()["lg"].get((roster._season_key(cal.season), fr))
        dh = bool(lg) and roster.has_dh(lg, cal.season)
        if cal.season not in lineups:
            d = roster._lineup_rows(cal.season)
            d = d[d.pos.isin(roster.POS_LABELS)]
            lineups[cal.season] = d.assign(fr=[roster.franchise(x) for x in d.team])
        d = lineups[cal.season]
        d = d[d.fr == fr]
        days = sorted(set(d.day[d.day >= D]))[:30]
        if len(days) < 20:
            continue
        fut = d[d.day.isin(days)]
        for e in adds:
            c = collections.Counter(fut.pid[fut.pos == e.pos])
            if not c:
                continue
            top = min(c.items(), key=lambda kv: (-kv[1], kv[0]))[0]
            for m in NEWCOMER_GRID:
                r2 = dict(rc)
                r2["newcomer_margin"] = 1e9 if m is None else m
                men = roster._deploy(entries, dh, r2, 0, window).strings.get(e.pos, [])
                first_man = men[0][0].pid if men else None
                sc = score[m]
                sc[0] += first_man == top
                sc[1] += 1
                sc[2] += first_man == e.pid
                sc[3] += top == e.pid
    table = {("always" if m is None else str(m)): {"right": round(v[0] / max(v[1], 1), 4), "cases": v[1],
                                                   "newcomer_first_string": round(v[2] / max(v[1], 1), 4),
                                                   "newcomer_really_started_most": round(v[3] / max(v[1], 1), 4)}
             for m, v in score.items()}
    best = max((m for m in NEWCOMER_GRID if m is not None), key=lambda m: (score[m][0], -abs(m)))
    say(f"    newcomer margin: {best} ({table[str(best)]}); old rule (always claims): {table['always']}")
    return {"newcomer_margin": float(best),
            "report": {"rule": "in season a hitter arriving in the move takes the job at his own position only if "
                               "he projects within newcomer_margin wins of the man who has been starting there; "
                               "chosen from a grid on who started most at that position over the club's next "
                               "thirty games", "seasons": [first, last], "grid": table}}


def save_newcomer(first: int = 1970, last: int = FIT_LAST) -> dict:
    """Add roster "newcomer_margin" (and its report) without touching any other roster constant."""
    from . import fit as _fit
    consts = _fit.load()
    got = newcomer_margin(first, last, consts)
    rc = dict(consts["roster"])
    rc["newcomer_margin"] = got["newcomer_margin"]
    rep = dict(consts.get("_roster_report", {}))
    rep["newcomer_margin"] = got["report"]
    return _fit.save({"roster": rc, "_roster_report": rep})


def save_typical(first: int = FIT_FIRST, last: int = FIT_LAST) -> dict:
    """Add the typical-club averages to constants["roster"] (and their report to "_roster_report") without
    touching any other roster constant. python -m pipeline.roster_fit typical"""
    from . import fit as _fit
    consts = _fit.load()
    got = typical_fit(first, last, consts)
    rc = dict(consts["roster"])
    rc["typical_fit"] = got["typical_fit"]
    rep = dict(consts.get("_roster_report", {}))
    rep["typical_fit"] = got["report"]
    return _fit.save({"roster": rc, "_roster_report": rep})


def save(update: dict) -> dict:
    """Merge into constants.json through fit.save(), which rewrites every other key exactly as it was."""
    from . import fit as _fit
    return _fit.save(update)


def main() -> None:
    print("depth chart ...")
    out = fit()
    save(out)
    roster.cache_clear()
    print("the in-season newcomer margin ...")
    save_newcomer()
    roster.cache_clear()
    print("the typical club ...")
    save_typical()
    roster.cache_clear()
    from . import fit as _fit
    print(json.dumps(_fit.load()["roster"], indent=1))


if __name__ == "__main__":
    import sys
    from pipeline import roster_fit as _rf     # run through the package so cached tables are shared
    if sys.argv[1:] == ["typical"]:             # only the typical-club averages (grade v2), nothing else refitted
        _rf.save_typical()
    elif sys.argv[1:] == ["newcomer"]:          # only the in-season newcomer margin (grade v2 review)
        _rf.save_newcomer()
    else:
        _rf.main()
