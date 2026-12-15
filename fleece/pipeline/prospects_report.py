"""Write reports/prospects_data.md: what the prospect data layer can and cannot say.

Run:  python -m pipeline.prospects        (or python -m pipeline.prospects_report)

Every number in the report is computed here, from the same functions the game will use
(pipeline/prospects.py). Unlike the record-building code, this report IS allowed to know
how careers turned out: it uses one outcome fact, whether the transaction file gives a
player an id (he later reached the majors) or only a name (he never did), to measure
whether the records give that away.
"""
from __future__ import annotations

import random
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import prospects as P
from . import seasons as calendar
from . import sources

OUT = sources.ROOT / "reports" / "prospects_data.md"
EXAMPLE_SEED = 20261213
N_EXAMPLES = 20
PERIODS = [(1969, 1979, "1969-79"), (1980, 1989, "1980-89"), (1990, 1999, "1990-99"), (2000, 2009, "2000-09"),
           (2010, 2020, "2010-20")]
HOWS = ["pid", "register+affiliate", "register+draft", "affiliate", "draft", "register", "unresolved"]
FULL = {"stats": "FULL RECORD (identified, age, bats/throws, pitcher or hitter, draft finding, and EITHER a season "
                  "line with a hitter's position from 2005 on OR the fixed record \"has not played yet\")",
        "pedigree": "FULL RECORD (identified, age, bats/throws, pitcher or hitter, draft finding)"}
WITH_LINES = "... of which: with a season line"
NOT_YET = "... of which: \"has not played yet\" (no game before the date)"
FIRST_YEAR = ("full record, counting also \"first season under way\" (moved during his first season, before 2005: "
              "no dated games)")
FIVE_YEARS = [(pd.Timestamp(1990, 11, 1), "Nov 1990 to 1994"), (pd.Timestamp(1995, 1, 1), "1995-99"),
              (pd.Timestamp(2000, 1, 1), "2000-04"), (pd.Timestamp(2005, 1, 1), "2005-09"),
              (pd.Timestamp(2010, 1, 1), "2010-14"), (pd.Timestamp(2015, 1, 1), "2015 to Oct 2019"),
              (pd.Timestamp(2019, 11, 1), "Nov 2019 on")]
HOW_HEAD = {"pid": "id in the file", "register+affiliate": "name + clubs he played for",
            "register+draft": "name + club that drafted him", "affiliate": "found on the clubs' affiliates",
            "draft": "found in the club's draft list", "register": "name only, unconfirmed",
            "unresolved": "NOT identified"}


# ------------------------------------------------------------------ small helpers
def pct(num, den, digits: int = 1) -> str:
    return "n/a" if not den else f"{100 * num / den:.{digits}f}%"


def md(rows: list, head: list) -> str:
    """A markdown table from a list of rows."""
    out = ["| " + " | ".join(str(h) for h in head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def period_of(year: int) -> str:
    return next(label for lo, hi, label in PERIODS if lo <= year <= hi)


# ------------------------------------------------------------------ the measurements
def coverage(s: P.ProspectState) -> dict:
    """What a record holds, as yes / no (None = the question does not apply to this record).

    A FULL RECORD is everything a card of that date can hold: identified, an age (whole years),
    bats and throws, pitcher or hitter, a draft finding; in the stats era also EITHER a season
    line, with a hitter's position where games by position can be on record on that date (2005
    on: P.position_on_record), OR the record of its own kind "has not played yet" (no game
    before the date: true on the day, with one fixed wording). What a date cannot hold is not
    counted against anyone."""
    stats = s.era == "stats"
    pos_due = stats and P.position_on_record(s.date)
    core = [s.resolved, s.age is not None, s.bats is not None and s.throws is not None,
            s.role is not None, s.draft_status in ("drafted", "not drafted", "not in the June lists")]
    with_lines = all(core) and (s.has_lines if stats else True) and (s.position is not None if pos_due else True)
    not_yet = stats and all(core) and s.record_kind == "has not played yet"
    full = with_lines or not_yet
    first_year = stats and all(core) and s.record_kind == "first season under way"
    dated = s.current_due and s.season >= P.FIRST_GAMELOG
    return {
        "identified": s.resolved,
        "identity confirmed by a second source": s.resolved and s.identity.confirmed,
        "has an MLB id (needed for everything but age)": s.identity.mlbam is not None,
        "age known (shown in whole years)": s.age is not None,
        "... from a full birth date, not a birth year alone": s.age_source in ("register", "mlb file"),
        "bats / throws on file": s.bats is not None and s.throws is not None,
        "pitcher or hitter known": s.role is not None,
        "pitcher or hitter from his own playing record": (s.role_source == "lines") if stats else None,
        "a hitter's position, where one can be on record (2005 on)": (s.position is not None)
        if (pos_due and s.role == "hitter") else None,
        "draft finding given (drafted, or in no list)": s.draft_status != "unknown",
        "in a June draft list": s.draft_status == "drafted",
        "first professional season known": s.first_pro_season is not None,
        "at least one completed-season line": (len(s.lines) > 0) if stats else None,
        "a line of any kind (completed or to date)": s.has_lines if stats else None,
        "this season to date given, where games are dated (2005 on)": bool(s.todate_ok) if dated else None,
        "... and it has games": (s.current is not None and s.current.games > 0) if dated else None,
        FULL["stats"]: full if stats else None,
        WITH_LINES: with_lines if stats else None,
        NOT_YET: not_yet if stats else None,
        FULL["pedigree"]: None if stats else full,
        FIRST_YEAR: (full or first_year) if stats else None,
    }


def compare(a: P.ProspectState, b: P.ProspectState) -> list:
    """Every way two records of the same player differ (state() against league_state())."""
    diffs = []
    for f in ("season_age", "role", "position", "position_source", "bats", "throws", "draft", "draft_status",
              "first_pro_season", "pro_seasons", "seasons_played", "last_played", "career_top_level"):
        if getattr(a, f) != getattr(b, f):
            diffs.append(f.replace("_", " "))
    if [x.season for x in a.lines] != [x.season for x in b.lines]:
        return diffs + ["which seasons have a line"]
    for x, y in zip(a.lines, b.lines):
        if x.age != y.age:
            diffs.append("season age on a line")
        if [p.level for p in x.parts] != [p.level for p in y.parts]:
            diffs.append("levels played at")
            continue
        if x.top_level != y.top_level or x.main_level != y.main_level:
            diffs.append("top / main level")
        for px, py in zip(x.parts, y.parts):
            if (px.pa, px.ab, px.outs, px.bf) != (py.pa, py.ab, py.outs, py.bf):
                diffs.append("playing time (PA, AB, outs, batters faced)")
            elif any(getattr(px, c) != getattr(py, c) for c in ("h", "d2", "d3", "hr", "bb", "so", "hbp", "sf", "sb",
                                                                 "gs", "ph", "r", "er", "pbb", "pso", "phr")):
                diffs.append("a counting stat")
            if (px.g, px.pg) != (py.g, py.pg):
                diffs.append("games played")
            if px.leagues != py.leagues or px.clubs != py.clubs:
                diffs.append("leagues / number of clubs")
        for f in ("ops_index", "k_index", "bb_index", "ra_index", "era_index", "pk_index", "pbb_index"):
            u, v = getattr(x.total, f), getattr(y.total, f)
            if (u is None) != (v is None) or (u is not None and abs(u - v) > 0.11):
                diffs.append("an index")
    return sorted(set(diffs))


def identity_audit(u: pd.DataFrame) -> pd.DataFrame:
    """Run the NAME-ONLY method on the players whose id the file gives, and see who it finds."""
    rows = []
    for r in u[u.how == "pid"].itertuples(index=False):
        got = P.resolve(r.name, None, r.date, r.from_team, r.to_team)
        rows.append((r.name, r.date, r.from_team, r.to_team, int(r.mlbam), got.mlbam, got.how, got.note))
    a = pd.DataFrame(rows, columns=["name", "date", "from_team", "to_team", "truth", "got", "how", "note"])
    a["right"] = a.got == a.truth
    return a


def draft_check(u: pd.DataFrame, states: list) -> pd.DataFrame:
    """Draft findings against the transaction file's draft rows (which exist only for men who
    reached the majors, and so can check the finding but never feed it)."""
    t = sources.transactions()
    d = t[t.type.isin(["Da", "Dn"]) & t.pid.notna() & (t.year >= 1965)]
    june = d[d.month.isin([6, 7]) & (d.draft_type == "")]
    by_pid = {pid: g for pid, g in june.groupby("pid")}
    rows = []
    for s, r in zip(states, u.itertuples(index=False)):
        if not isinstance(r.pid, str) or not s.resolved:
            continue
        g = by_pid.get(r.pid)
        g = g[g.date < r.date.strftime("%Y%m%d")] if g is not None else None
        theirs = None if g is None or g.empty else g.sort_values("date").iloc[-1]
        rows.append((r.name, r.date.year, s.draft is not None, None if s.draft is None else s.draft.year,
                     None if s.draft is None else str(s.draft.round), theirs is not None,
                     None if theirs is None else int(theirs.year), None if theirs is None else str(theirs.draft_round)))
    return pd.DataFrame(rows, columns=["name", "year", "ours", "our_year", "our_round", "theirs", "their_year",
                                       "their_round"])


def line_crosscheck() -> dict:
    """The three copies of the season totals against one another."""
    cols = P.STAT_COLS
    lg, lv, pl = P.league_lines(), P.level_lines(), P.player_lines()
    key = ["mlbam", "season", "sport", "group"]
    a, b = lg.groupby(key)[cols].sum(), lv.groupby(key)[cols].sum()
    j = a.join(b, lsuffix="_a", rsuffix="_b", how="outer")
    out = {"level_rows": len(b), "league_rows": len(lg), "same_keys": bool(a.index.equals(b.index)),
           "level_diff": {c: int((j[c + "_a"] != j[c + "_b"]).sum()) for c in cols},
           "multi_league": int((lg.groupby(key).league.nunique() > 1).sum())}
    # one-player files against the league files, where both cover a season
    key = ["mlbam", "season", "level", "league", "group"]
    pl = pl[(pl.season >= P.FIRST_STATS) & (pl.season <= P.LAST_STATS)]
    a = pl.groupby(key)[cols].sum()
    b = lg[lg.mlbam.isin(set(pl.mlbam))].groupby(key)[cols].sum()
    j = a.join(b, lsuffix="_a", rsuffix="_b", how="outer", sort=True)
    both = j[j.pa_a.notna() & j.pa_b.notna()]
    only_player = j[j.pa_b.isna()].reset_index()
    only_league = j[j.pa_a.isna()].reset_index()
    names = P.affiliates().drop_duplicates("league").set_index("league").league_name.to_dict()
    out.update({
        "player_rows": len(a), "both": len(both),
        "player_diff": {c: int((both[c + "_a"] != both[c + "_b"]).sum()) for c in cols},
        "only_player": len(only_player), "only_league": len(only_league),
        "only_player_where": (only_player.assign(league_name=only_player.league.map(names).fillna("?"))
                              .groupby("league_name").size().sort_values(ascending=False).to_dict()),
        "only_player_2018_mex": int(((only_player.league == P.LEAGUE_MEXICAN) & (only_player.season == 2018)).sum()),
    })
    return out


def baseline_drift() -> dict:
    """How far a league's averages move from one season to the next, in index points: the
    price of measuring a to-date line against last season's league."""
    b = P.league_baselines().sort_values(["league", "level", "season"])
    prev = b.groupby(["league", "level"])[["season", "obp", "slg", "ra9"]].shift()
    ok = (prev.season == b.season - 1) & (b.obp > 0) & (prev.obp > 0) & (b.ra9 > 0) & (prev.ra9 > 0)
    hit = (100 * (b.obp / prev.obp + b.slg / prev.slg - 1) - 100)[ok].abs()
    pit = (100 * b.ra9 / prev.ra9 - 100)[ok].abs()
    return {"n": int(ok.sum()), "hit_median": float(hit.median()), "hit_p90": float(hit.quantile(0.9)),
            "pit_median": float(pit.median()), "pit_p90": float(pit.quantile(0.9))}


def school_check() -> dict:
    """How well the rule that reads a school's kind works, checked on the picks whose kind the
    list itself states (the rule is run on them as if the list had not said)."""
    d = P.draft_picks()
    known = d[d.class_kind.notna() & (d.class_kind != "unknown")]
    by_name = known.school.map(P._name_kind)
    by_rule = pd.Series([P.school_kind(s, a)[0] for s, a in zip(known.school, known.age)], index=known.index)
    med = d.age.groupby(d.school_kind).median().to_dict()
    return {"picks": len(d), "by_source": d.kind_source.value_counts().to_dict(),
            "by_kind": d.school_kind.value_counts().to_dict(), "checked": len(known),
            "name_agree": int((by_name == known.class_kind).sum()), "agree": int((by_rule == known.class_kind).sum()),
            "by_kind_agree": {k: (int((by_rule[g.index] == k).sum()), len(g)) for k, g in known.groupby("class_kind")},
            "median_age": {k: float(v) for k, v in med.items() if not pd.isna(v)},
            "age_known": float(d.age.notna().mean()),
            "age_known_early": float(d.age[d.year < 1980].notna().mean()),
            "first_class_year": int(known.year.min()), "last_class_year": int(known.year.max())}


def birth_check() -> dict:
    """The two sources of a birth date against each other."""
    r = P.register().dropna(subset=["mlbam", "birth_year", "birth_month", "birth_day"]).drop_duplicates("mlbam")
    reg = pd.to_datetime(dict(year=r.birth_year, month=r.birth_month, day=r.birth_day), errors="coerce")
    reg.index = r.mlbam.astype(int)
    p = P.persons().set_index("mlbam").birth_date.dropna()
    both = reg.dropna().index.intersection(p.index)
    same = int((reg[both] == p[both]).sum())
    same_year = int((reg[both].dt.year == p[both].dt.year).sum())
    return {"both": len(both), "same": same, "same_year": same_year}


def position_labels() -> pd.DataFrame:
    """The person file's position label, for every hitter on file, by whether the register
    shows him reaching the majors: the measured reason for POS_GROUP."""
    p, r = P.persons(), P.register()
    mlb = set(r[r.mlb_first.notna()].mlbam.dropna().astype(int))
    pro = set(r[r.pro_first.notna()].mlbam.dropna().astype(int))
    p = p[p.mlbam.isin(pro) & (p.pos != "P")]
    made = p.mlbam.isin(mlb)
    t = pd.crosstab(p.pos.fillna("none"), made)
    t.columns = ["never", "reached"]
    return t


def label_check() -> dict:
    """The person file's position label against what a man was actually playing, season by
    season, split by whether the register shows him reaching the majors. The measured reason a
    hitter's position is taken from games played and from nothing else, and the measured
    ground for the one thing the label is still read for (pitcher or not)."""
    ll, lf, r = P.league_lines(), P.league_fielding(), P.register()
    label = P.persons().set_index("mlbam").pos
    made = set(r[r.mlb_first.notna()].mlbam.dropna().astype(int))
    t = ll.groupby(["mlbam", "season"])[["pa", "outs"]].sum().reset_index()
    t["label"] = t.mlbam.map(label)
    t["made"] = t.mlbam.isin(made)
    out: dict = {}
    # a hitter's position: seasons with games by position, real playing time, not a pitcher that season
    f = lf[(lf.season >= P.FIRST_FIELDING) & lf.pos.isin(list(P.POS_GROUP))]
    g = f.groupby(["mlbam", "season", "pos"]).g.sum().reset_index().sort_values("g")
    most = g.drop_duplicates(["mlbam", "season"], keep="last").set_index(["mlbam", "season"]).pos
    h = t[(t.season >= P.FIRST_FIELDING) & (t.pa >= 100) & (t.outs <= P.PITCHER_SHARE * t.pa)]
    h = h.join(most.rename("played"), on=["mlbam", "season"], how="inner")
    h = h[h.label.isin(list(P.POS_GROUP))]
    h = h.assign(lg=h.label.map(P.POS_GROUP), pg=h.played.map(P.POS_GROUP))
    for key, m in (("made", h.made), ("never", ~h.made)):
        d = h[m]
        out[key] = {
            "n": len(d), "group": (int((d.lg == d.pg).sum()), len(d)),
            "of": (int(((d.lg == "OF") & (d.pg == "OF")).sum()), int((d.lg == "OF").sum())),
            "c_given_label": (int(((d.lg == "C") & (d.pg == "C")).sum()), int((d.lg == "C").sum())),
            "label_given_c": (int(((d.lg == "C") & (d.pg == "C")).sum()), int((d.pg == "C").sum())),
        }
    # pitcher or not: each man's FIRST season on record, with some playing time
    first = t.sort_values("season").drop_duplicates("mlbam")
    first = first[(first.pa + first.outs >= 30) & first.label.notna() & ~first.label.isin(["", "X", "PH", "PR", "UT", "TWP"])]
    agree = (first.label == "P") == (first.outs > P.PITCHER_SHARE * first.pa)
    for key, m in (("made", first.made), ("never", ~first.made)):
        out[key]["pitcher"] = (int(agree[m].sum()), int(m.sum()))
    return out


def gamelog_check(recs: list, states: list) -> dict:
    """The game-by-game files: do they add up to the season totals, what the first design's
    to-date line would have held (seen with hindsight the record-builder does not use), and how
    much of a man's eventual season a to-date line holds."""
    gl, pl, files = P.game_lines(), P.player_lines(), P.game_files()
    cols = [c for c in P.STAT_COLS if c != "g"]
    wanted = files[(files.group != "fielding") & (files.season >= P.FIRST_GAMELOG)][["mlbam", "season"]].drop_duplicates()
    g = gl.groupby(["mlbam", "season", "group"])[P.STAT_COLS].sum()
    t = pl.merge(wanted, on=["mlbam", "season"]).groupby(["mlbam", "season", "group"])[P.STAT_COLS].sum()
    both = g.join(t, lsuffix="_g", rsuffix="_t", how="outer")
    one_sided = int(both.isna().any(axis=1).sum())
    both = both.dropna()
    same = (both[[c + "_g" for c in cols]].to_numpy() == both[[c + "_t" for c in cols]].to_numpy()).all(axis=1)
    short = both[both.g_g != both.g_t]
    per = files[files.group != "fielding"].groupby(["mlbam", "season"]).games.sum()
    dated = per[per.index.get_level_values("season") >= P.FIRST_GAMELOG]
    early = per[per.index.get_level_values("season") < P.FIRST_GAMELOG]
    out = {"files": len(files), "player_seasons": len(per), "both": len(both), "same": int(same.sum()),
           "one_sided": one_sided, "g_short": len(short), "g_short_hitting": int((short.reset_index().group == "hitting").sum()),
           "g_more": int((short.g_g > short.g_t).sum()),
           "dated_seasons": len(dated), "dated_with_games": int((dated > 0).sum()),
           "early_seasons": len(early), "early_with_games": int((early > 0).sum()),
           "first_day": gl.date.min().date(), "last_day": gl.date.max().date(),
           "game_types": sorted(gl.game_type.unique())}
    by_key = {k: v for k, v in gl.groupby(["mlbam", "season"])}
    orgs = P._club_org()
    weight = P.REAL_PA / P.REAL_OUTS
    after, on_day, missed, n, size = [], [], [], 0, []
    for r, s in zip(recs, states):
        if not (s.current_due and s.season >= P.FIRST_GAMELOG and s.identity.mlbam is not None):
            continue
        rows = by_key.get((s.identity.mlbam, s.season))
        if rows is None:
            continue
        n += 1
        day = np.datetime64(s.date.date())
        own = rows.club.map(lambda c: orgs.get((s.season, c))) == P.org_id(r["from_team"])
        label = f"{s.name} ({s.date.date()})"
        if not P.returned_later(r["name"], r["pid"], s.date, r["from_team"]):
            if (own & (rows.date > day)).any():
                after.append(label)
            if (own & (rows.date == day)).any():
                on_day.append(label)
        if (~own & (rows.date < day)).any():
            missed.append(label)
        whole = float(rows.pa.sum() + rows.outs.sum() * weight)
        if s.current is not None and s.current.games > 0 and whole > 0:
            size.append((s.current.main_level, s.season_share, P._playing_time(s.current.total) / whole))
    out.update({"checked": n, "after": after, "on_day": on_day, "missed": missed,
                "size": pd.DataFrame(size, columns=["level", "share", "held"])})
    return out


def undated_check(recs: list, states: list) -> dict:
    """What UNDATED_TODATE would add: the in-season records of seasons with no game dates,
    rebuilt with the switch on (and the switch put back)."""
    idx = [i for i, s in enumerate(states) if s.current_due and s.season < P.FIRST_GAMELOG and s.identity.mlbam is not None]
    keep = P.UNDATED_TODATE
    P.UNDATED_TODATE = True
    try:
        on = [P.record(states[i].identity, recs[i]["name"], recs[i]["pid"], recs[i]["date"], recs[i]["from_team"])
              for i in idx]
    finally:
        P.UNDATED_TODATE = keep
    off = [states[i] for i in idx]
    given = [s for s in on if s.todate_ok]
    why = pd.Series([s.todate_note for s in on if not s.todate_ok]).value_counts().to_dict()
    return {"n": len(idx), "given": len(given), "with_games": sum(1 for s in given if s.current.games > 0),
            "short": sum(1 for s in given if s.todate_partial), "withheld": why,
            "back": sum(1 for i in idx if P.returned_later(recs[i]["name"], recs[i]["pid"], recs[i]["date"], recs[i]["from_team"])),
            "calendar": [f"{s.name} ({s.date.date()})" for s in on if "calendar" in s.todate_note or "more games" in s.todate_note],
            "no_line_off": sum(1 for s in off if not s.has_lines), "no_line_on": sum(1 for s in on if not s.has_lines),
            "label_role_off": sum(1 for s in off if s.role_source == "primary position"),
            "label_role_on": sum(1 for s in on if s.role_source == "primary position")}


def elsewhere_check(recs: list, states: list) -> dict:
    """In-season records from FIRST_GAMELOG on with a game dated before the day: whose clubs
    were those games for? (The to-date line holds only the leaving organisation's.)"""
    games, org_col = P._game_rows(), P._C["org"]
    out = {"n": 0, "joining": [], "third": [], "no_parent": [], "none_for_leaving": []}
    for r, s in zip(recs, states):
        if not (s.current_due and s.season >= P.FIRST_GAMELOG and s.identity.mlbam is not None):
            continue
        org = games._dated(s.identity.mlbam, s.season, s.date)[:, org_col]
        if not len(org):
            continue
        out["n"] += 1
        a = P.org_id(r["from_team"])
        b = P.org_id(r["to_team"]) if isinstance(r["to_team"], str) else None
        label = f"{s.name} ({s.date.date()})"
        if not (org == a).any():
            out["none_for_leaving"].append(label)
            continue
        if b is not None and (org == b).any():
            out["joining"].append(label)
        if (~np.isnan(org) & (org != a) & (org != (-1 if b is None else b))).any():
            out["third"].append(label)
        if np.isnan(org).any():
            out["no_parent"].append(label)
    return out


def row_position_check() -> dict:
    """Is the position printed on a season row that season's position (a dated source), or not?
    Hitting rows with 50+ plate appearances whose row position is not pitcher, split by whether
    the register shows a big-league season for the man. From 2005: against the position he
    played most by games (20+ games there). Before 2005: what the row says at all."""
    d = P.season_row_positions()
    reg = P.register()
    reached = set(reg.mlbam[reg.mlb_first.notna() & reg.mlbam.notna()].astype(int))
    h = d[(d.pa >= 50) & (d.pos != "P") & (d.pos != "")].copy()
    h["made"] = h.mlbam.isin(reached)
    f = P.league_fielding()
    f = f[~f.pos.isin(["P", "DH", "PH", "PR"])]
    g = f.groupby(["mlbam", "season", "pos"], as_index=False).g.sum().sort_values("g", ascending=False)
    top = g.drop_duplicates(["mlbam", "season"]).rename(columns={"pos": "played"})
    x = h.sort_values("pa", ascending=False).drop_duplicates(["mlbam", "season"]).merge(
        top[["mlbam", "season", "played", "g"]], on=["mlbam", "season"])
    x = x[x.g >= 20]
    out = {"late": {}, "early": {}}
    early = h[h.season < P.FIRST_FIELDING]
    for m in (True, False):
        part = x[x.made == m]
        out["late"][m] = {"n": len(part), "same": int((part.pos == part.played).sum()),
                          "group": int((part.pos.map(P.POS_GROUP) == part.played.map(P.POS_GROUP)).sum())}
        e = early[early.made == m]
        out["early"][m] = {"n": len(e), "dh": int((e.pos == "DH").sum()), "fielding": int(e.pos.isin(P.POS_GROUP).sum())}
    return out


def index_hazards(states: list) -> dict:
    """How often an index on a record rests on almost nothing (for whoever reads the indexes)."""
    lines = [x for s in states if s.era == "stats" for x in list(s.lines) + ([s.current] if s.current else [])]
    hit = [x for x in lines if x.total.ops_index is not None]
    pit = [x for x in lines if x.total.ra_index is not None]
    feats = [P.features(s) for s in states if s.era == "stats" and s.resolved]
    masked = sum(1 for f in feats for k in range(P.SEASONS_SHOWN + 1)
                 if f[f"s{k}_pitcher"] == 1.0 and not np.isnan(f[f"s{k}_ops_index"]))
    return {"lines": len(lines), "hit": len(hit), "hit_under_20": sum(1 for x in hit if x.total.pa < 20),
            "hit_under_50": sum(1 for x in hit if x.total.pa < P.REAL_PA),
            "pitcher_with_bat": sum(1 for x in hit if x.is_pitcher),
            "pit": len(pit), "pit_under_15": sum(1 for x in pit if x.total.outs < 15),
            "pit_under_45": sum(1 for x in pit if x.total.outs < P.REAL_OUTS),
            "capped": sum(1 for x in pit if x.total.ra_index >= P.INDEX_CAP),
            "off_ladder": sum(1 for x in lines if x.top_level is None and x.games > 0),
            "masked_leak": masked}


def birthday_check(states: list, made: np.ndarray) -> dict:
    """1 January as a birth date: a placeholder for "year only", or a birthday like any other?"""
    r = P.register().dropna(subset=["birth_year", "birth_month", "birth_day"])
    r = r[r.pro_first.notna()]
    day = lambda m, d: int(((r.birth_month == m) & (r.birth_day == d)).sum())
    mine = {True: [0, 0], False: [0, 0]}
    for s, mk in zip(states, made):
        if s.era != "stats" or not s.resolved:
            continue
        if s.age is not None:                                       # 1 January is read as a year: age_source says so
            mine[bool(mk)][1] += 1
            mine[bool(mk)][0] += int("1 January" in s.age_source)
    return {"register": len(r), "jan1": day(1, 1), "jan2": day(1, 2), "jul1": day(7, 1), "mine": mine}


def split_ids(u: pd.DataFrame) -> dict:
    """Two person-file ids with the same name and the same birth date, both with minor-league
    lines: a career the service has filed in two places."""
    p = P.persons().dropna(subset=["birth_date"])
    p = p[p.mlbam.isin(set(P.league_lines().mlbam) | set(P.player_lines().mlbam))]
    p = p.assign(k=p["name"].map(P.name_key))
    dup = p[p.duplicated(["k", "birth_date"], keep=False)]
    return {"names": int(dup.k.nunique()), "mine": int(dup.mlbam.isin(set(u.mlbam.dropna().astype(int))).sum())}


def period_of_date(date: pd.Timestamp) -> str:
    return [label for start, label in FIVE_YEARS if date >= start][-1]


# ------------------------------------------------------------------ the report
def build() -> str:
    t0 = time.time()
    u = P.universe().reset_index(drop=True)
    recs = u.to_dict("records")
    states = [P.record(P.Identity(r["name"], None if pd.isna(r["mlbam"]) else int(r["mlbam"]), r["how"],
                                  bool(r["confirmed"]), r["register_key"], r["note"], int(r["n_candidates"])),
                       r["name"], r["pid"], r["date"], r["from_team"]) for r in recs]
    made = u.pid.notna().to_numpy()
    year = u.date.dt.year.to_numpy()
    era = np.array([s.era for s in states])
    n = len(u)
    L = []
    w = L.append

    # ---------------------------------------------------------- numbers used in the summary
    ident = np.array([s.resolved for s in states])
    cov = pd.DataFrame([coverage(s) for s in states])
    full_col = FULL
    st = era == "stats"
    full = np.where(st, cov[FULL["stats"]].fillna(False), cov[FULL["pedigree"]].fillna(False)).astype(bool)
    first_year = cov[FIRST_YEAR].fillna(False).to_numpy().astype(bool)
    period = np.array([period_of_date(d) if e == "stats" else "" for d, e in zip(u.date, era)])
    due = [x for x in states if x.current_due]
    due_new = [x for x in due if x.season >= P.FIRST_GAMELOG]
    due_old = [x for x in due if x.season < P.FIRST_GAMELOG]
    given_new = [x for x in due_new if x.todate_ok]
    empty_new = sum(1 for x in given_new if x.current.games == 0)
    gc = gamelog_check(recs, states)
    und = undated_check(recs, states)
    lab = label_check()
    haz = index_hazards(states)
    bday = birthday_check(states, made)
    split = split_ids(u)
    conflict = [x for x in states if x.era == "stats" and x.age_conflict is not None]
    turned = u[u.direction_suspect.astype(bool)]
    turned_st = turned[turned.date >= P.STATS_ERA_START]
    else_ = elsewhere_check(recs, states)
    rowpos = row_position_check()
    hitter_pos = "a hitter's position, where one can be on record (2005 on)"

    def share(mask, col) -> str:
        v = cov.loc[mask, col].dropna()
        return pct(int(v.sum()), len(v))

    audit = identity_audit(u)
    by_name = audit[audit.how != "unresolved"]
    checkable = by_name[by_name.how != "register"]
    agree_rows, agree_n, agree_same = [], 0, 0
    kinds: dict = {}
    for s in states:
        if not (s.era == "stats" and not s.in_season and s.resolved and s.identity.mlbam):
            continue
        agree_n += 1
        d = compare(s, P.league_state(s.identity.mlbam, s.season - 1))
        if not d:
            agree_same += 1
        for k in d:
            kinds.setdefault(k, []).append(f"{s.name} ({s.date.date()})")
    xc = line_crosscheck()
    drift = baseline_drift()
    sch = school_check()
    born = birth_check()
    dc = draft_check(u, states)
    links = P.draft_links()
    picks = P.draft_picks()
    reg = P.register()
    orphans = int((~picks.mlbam.isin(set(reg.mlbam.dropna().astype(int)))).sum())

    w("# Minor leaguers: the data layer")
    w("")
    w("*Written by `python -m pipeline.prospects`. Every number below is computed by that run from the files in "
      "`data/raw`; nothing is typed in by hand. The layer itself is `pipeline/prospects.py`.*")
    w("")
    w("The owner's rule: **\"Minor leaguers cannot be unknowns.\"** This report says how far the data can honour "
      "that, where it cannot, and whether a record gives away how a career turned out.")
    w("")
    w("## The short version")
    w("")
    n_st, n_pe = int(st.sum()), int((~st).sum())
    w(f"- The game can ask about **{n:,} minor leaguers**: {int((u.kind == 'trade').sum()):,} in trades and "
      f"{int((u.kind == 'rule 5').sum()):,} Rule 5 picks. **{int(ident.sum()):,} are identified ({pct(ident.sum(), n)})**; "
      f"{int((~ident).sum())} stay unknown, each with a stated reason. "
      f"{int((u.how == 'register').sum())} of the identified rest on a name alone and are marked unconfirmed.")
    w(f"- The method that puts a name to a player was tested on the {len(audit):,} players whose identity is certain "
      f"(the file gives their id): pretending it had only their names, it named {len(checkable):,} of them through "
      f"the clubs they played for or the club that drafted them, and was **right {int(checkable.right.sum()):,} times "
      f"out of {len(checkable):,} ({pct(checkable.right.sum(), len(checkable), 2)})**.")
    w(f"- **From {P.STATS_ERA_START.strftime('%-d %B %Y')} on (the \"stats era\", {n_st:,} minor leaguers)** a record "
      f"has real minor-league seasons: {share(st, 'at least one completed-season line')} have at least one completed "
      f"season line, {share(st, 'age known (shown in whole years)')} an age (shown in whole years), "
      f"{share(st, 'draft finding given (drafted, or in no list)')} a draft finding, and "
      f"{share(st, 'pitcher or hitter from his own playing record')} are called a pitcher or a hitter from their own "
      f"playing record. **{pct(full[st].sum(), n_st)} have a full record**; that counts the "
      f"{int(cov.loc[st, NOT_YET].fillna(False).sum())} men who had not played a professional game on the day, whose "
      "record says exactly that in one fixed wording.")
    w(f"- **This season to date** (for a move made during a season). From the {P.FIRST_GAMELOG} season on the source "
      "dates every game, so the line is his games dated before the decision day for the clubs of the organisation "
      f"he is leaving: {len(given_new):,} of the {len(due_new):,} such records have it ({empty_new} of them empty: no "
      f"game of his for those clubs is dated before the day; {sum(1 for x in given_new if x.todate_partial)} say he "
      f"also has games before the day for another club, which are not on the line). Before {P.FIRST_GAMELOG} the source has only season totals, and "
      f"a total cannot be cut at a date, so **the {len(due_old):,} in-season records of 1991-{P.FIRST_GAMELOG - 1} show "
      "completed seasons only**, every one of them alike. Section 4 has the alternative and what it risks (the "
      "owner's call).")
    w(f"- **A hitter's position** is shown only from games by position played before the date, which the source "
      f"has from {P.FIRST_FIELDING}: {share(st, hitter_pos)} of the hitters at dates where that is possible. At earlier "
      "dates no hitter has a position, whoever he is. MLB's whole-career position label is no longer used for it "
      "(section 5).")
    w(f"- **Before that (the \"pedigree era\", {n_pe:,} minor leaguers)** the source holds no usable seasons, so a "
      f"record is age, handedness, pitcher or hitter and draft pedigree. Only **{pct(full[~st].sum(), n_pe)}** have "
      "all of those.")
    gap = {}
    for e, mask in (("stats", st), ("pedigree", ~st)):
        a_, b_ = full[mask & made], full[mask & ~made]
        gap[e] = (a_.mean() if len(a_) else float("nan"), b_.mean() if len(b_) else float("nan"), len(a_), len(b_))
    w(f"- **Outcome-blindness.** In the stats era a full record goes to {100 * gap['stats'][0]:.1f}% of the players who "
      f"later reached the majors and {100 * gap['stats'][1]:.1f}% of those who never did: a gap of "
      f"{100 * (gap['stats'][0] - gap['stats'][1]):.1f} points. In the pedigree era it is "
      f"{100 * gap['pedigree'][0]:.1f}% against {100 * gap['pedigree'][1]:.1f}%: a gap of "
      f"**{100 * (gap['pedigree'][0] - gap['pedigree'][1]):.1f} points**. Before the stats era a thin card would tell "
      "the player the man never made it. Section 5 has every number and what to do about it.")
    w(f"- The two ways of building a record (by club for traded players, by league for every minor leaguer) "
      f"**agree on everything compared in {agree_same:,} of {agree_n:,} cases ({pct(agree_same, agree_n, 2)})**.")
    w("- Not park-adjusted. Every index compares a player with his own league in his own season (a to-date line: "
      "with that league's last completed season), never with his home park.")
    w("")
    w("### What the independent review changed")
    w("")
    w("An independent reviewer rebuilt the records from the raw files and downloaded the dated games for itself. "
      "What it found, and what this build does about each:")
    w("")
    w(f"1. **Games from after the decision could reach a card.** The first design showed, for a move during a "
      "season, the man's season total with the clubs of the organisation he was leaving, reasoning that such a "
      "total must have been compiled before he left. It is not always so: the transaction file's date is "
      "sometimes weeks before the man actually changed clubs. Measured in this run against the dated games: of "
      f"the {gc['checked']:,} in-season records from {P.FIRST_GAMELOG} on, that total held a game played AFTER the "
      f"day for {len(gc['after'])} ({'; '.join(gc['after']) or 'none'}), a game played ON the day for "
      f"{len(gc['on_day'])}, and it left out games already played for another organisation's clubs for "
      f"{len(gc['missed'])}. **Now:** from {P.FIRST_GAMELOG} the line is built from dated games and holds exactly his "
      f"games before the day for the clubs of the organisation he is leaving; before {P.FIRST_GAMELOG}, where no game "
      "is dated, no this-season line is shown at all. The trade-back guard of the first design is gone with it: "
      "no record reads a row of the transaction file dated after the day.")
    w("2. **The position label gave the outcome away even when shown only as catcher / infielder / outfielder.** "
      "The label is one position for a whole career, and how well it fits the position a man was playing at the "
      "time differs between those who reached the majors and those who never did. **Now:** a hitter's position comes only from games played before the date. Section 5 has "
      "the measurement.")
    w(f"3. **Smaller things, now on the record instead of hidden in it:** `age_conflict` (the two sources of a "
      f"birth date disagree: {len(conflict)} stats-era records, {sum(1 for x in conflict if x.age_conflict > 0.5)} by "
      f"more than half a year); `Identity.direction_suspect` (he played for the club he is said to leave only in "
      f"the season after the move, so the file may have the move the wrong way round, or it did not stick: {len(turned)} "
      f"in all, {int((turned.date >= P.STATS_ERA_START).sum())} in the stats era; the pool stage should drop them); "
      "ages in whole years, with a 1 January birth date read as a birth year; \"has not played yet\" as a record "
      "of its own kind; a legend in every printed record saying which way each index points; `season_share` (how much of the season had gone by, so a part-season line is not read as "
      "a short season); and the numbers handed to the rating no longer include a pitcher's batting line or any "
      "flag that describes the source and not the player. Section 9 is written for whoever builds the rating.")
    w("")

    # ---------------------------------------------------------- 1. what a record holds
    w("## 1. What a record holds")
    w("")
    w("`state(name, pid, date, from_team)` returns what was on record on the morning of the decision:")
    w("")
    w("- **age** on the day, in whole years (birth date from the Chadwick register; from MLB's file when the "
      "register has none; a birth date of 1 January is the sources' placeholder and is read as a birth year, and "
      "`age_source` says so);")
    w("- **pitcher or hitter**: from his own playing record before the date. Only a man with no playing time on "
      "record before the date is called one or the other by MLB's person file, and then only by whether that "
      "file calls him a pitcher or something else; when it gives no position he has no role (section 5 has "
      "the measurement that allows this one exception);")
    w(f"- **position**: a pitcher is a pitcher. A hitter's position is the one he played most in the latest season "
      f"on the record, from games by position before the date. The source has those from {P.FIRST_FIELDING}; at "
      "earlier dates no hitter has a position, and a card should leave the line out for everyone "
      "(`position_on_record(date)` says which dates);")
    w("- **bats / throws**;")
    w("- **draft pedigree**: year, round, overall pick, school kind, age at the draft, or the finding that he is "
      "in no June draft list. Taken only from MLB's draft lists, the same way for everyone;")
    w("- **experience**: first professional season, seasons since. A first season that was not yet over on the "
      "day is given only when games of his that season are on record before the date (the register knows the "
      "year a man first played even when that was still ahead of him);")
    w(f"- **his minor-league seasons** (stats era only): each of the last {P.SEASONS_SHOWN} completed seasons he "
      "played in, by level and combined, and for an in-season move his season to date. Hitters: G, PA, AB, H, 2B, "
      "3B, HR, BB, SO, HBP, SF, SB. Pitchers: G, GS, outs, H, R, ER, BB, SO, HR. Plus the same thing measured "
      "against his league (100 = league average): an OPS index for hitters, a run-prevention index for pitchers, "
      "strikeout and walk rates and their indexes.")
    w("")
    w(f"**This season to date**, for a move made during a season. From the {P.FIRST_GAMELOG} season on the source "
      "lists every game with its date. The line is the sum of his games dated before the decision day (not on "
      "it: the record is that morning's) for the clubs of the organisation he is leaving, measured against each "
      "league's averages of the last completed season, because this season's averages were not known on the day.")
    w("")
    w(f"Why only the leaving organisation's clubs. The day in the transaction file is sometimes a day or more "
      f"late. Measured in this run: of the {else_['n']:,} such records with a game before the day, "
      f"**{len(else_['joining'])} already have a game for a club of the organisation the man is joining dated before "
      f"the day in the file**, after games for the club he is leaving ({'; '.join(else_['joining'])}). Those games "
      "were played after he really moved: they are the future of the decision, and they are left out. The price "
      "is that a few men's earlier games that season for a third organisation are left out too "
      f"({len(else_['third'])}: {'; '.join(else_['third']) or 'none'}), and games for a club with no parent in the "
      f"club lists ({len(else_['no_parent'])}: {'; '.join(else_['no_parent']) or 'none'}). "
      f"{len(else_['none_for_leaving'])} more have games before the day but none for the club they are leaving "
      f"({'; '.join(else_['none_for_leaving']) or 'none'}): men moved twice within days, whose line is empty. In "
      "every such case the record says so (`todate_partial`, with the number of days in `todate_note`), "
      "from the dated games themselves. **For the pool stage:** a move whose record is `todate_partial` is best "
      "left out of the questions, since its this-season line is not the whole of what was known.")
    w("")
    w(f"Before {P.FIRST_GAMELOG} the source has only a season total per club, and a total cannot be cut at a date. "
      "For a move during one of those seasons the record shows his completed seasons and no this-season line, "
      "for every player alike: it depends on the date and on nothing else. `UNDATED_TODATE` in "
      "`pipeline/prospects.py` switches the first design's lines back on; section 4 measures both sides of that "
      "choice.")
    w("")
    w("`season_share` says how much of the major-league season's calendar had gone by on the day (the "
      "minor-league calendar is not in the data), so a to-date line can be read for what it is: part of a season.")
    w("")

    # ---------------------------------------------------------- 2. identification
    w("## 2. Who was identified, and on what evidence")
    w("")
    w("The transaction file gives an id for a player who later reached the majors and only a name for one who "
      "never did. An id is followed through the register to MLB's id: exact. A bare name is looked up in the "
      "register (professionals of that name that year with no big-league time yet) and then **checked against the "
      "clubs of the move**: did this man play for an affiliate of the club he left or the club he joined in the "
      "seasons around the move (possible from 1988), or was he drafted by the club he left in the previous "
      f"{P.DRAFT_LOOKBACK} drafts? A candidate who demonstrably played those seasons for another organisation is "
      "rejected, not accepted. When the register cannot settle a name, the players of the clubs' affiliates and "
      "the club's draft lists are searched directly. Nothing is ever guessed.")
    w("")
    rows = []
    for lo, hi, label in PERIODS + [(1969, 2020, "**All**")]:
        m = (year >= lo) & (year <= hi)
        c = u.how[m].value_counts()
        rows.append([label, int(m.sum())] + [int(c.get(h, 0)) for h in HOWS] + [pct(ident[m].sum(), m.sum())])
    w(md(rows, ["Decision years", "Minor leaguers"] + [HOW_HEAD[h] for h in HOWS] + ["identified"]))
    w("")
    rows = []
    for k in ("trade", "rule 5"):
        m = (u.kind == k).to_numpy()
        rows.append([k, int(m.sum()), int(made[m].sum()), int((~made[m]).sum()), pct(ident[m].sum(), m.sum())])
    w(md(rows, ["Kind", "Minor leaguers", "id in the file (later reached the majors)", "name only (never did)",
                "identified"]))
    w("")
    w(f"Distinct people identified: {u.mlbam.dropna().nunique():,} with an MLB id, plus "
      f"{int(((u.how != 'unresolved') & u.mlbam.isna()).sum())} entries identified in the register only (the register "
      "knows the man but has no MLB id for him, so nothing but his birth date and first season can be looked up).")
    w("")
    w("**The ones left unknown** (they stay unknown; the reason is recorded on the record):")
    w("")
    un = u[u.how == "unresolved"]
    w(md([[r.name, r.date.date(), f"{r.from_team} to {r.to_team}", r.note] for r in un.itertuples()],
         ["Name in the file", "Date", "Move", "Why not identified"]))
    w("")
    vets = int(un.note.str.contains("already played in the majors").sum())
    w(f"{vets} of these are a separate finding: the only professional of that name had ALREADY played in the "
      "majors. The transaction file names him instead of giving his id, so the pipeline counts him as a minor "
      "leaguer when he probably was not. That is a matter for `pipeline/moves.py`, not for this layer.")
    w("")
    w("### How often is a name matched to the right man?")
    w("")
    w(f"A test with a known answer. The {len(audit):,} players whose id the file gives were put through the "
      "name-only method as if the file had given only their names. (For such a player the name-only method is "
      "handicapped on purpose: a bare name normally means the man never reached the majors, so a register entry "
      "of a later big leaguer is accepted only when the clubs confirm it.)")
    w("")
    rows = []
    for h in HOWS[1:]:
        g = audit[audit.how == h]
        if len(g):
            rows.append([HOW_HEAD[h], len(g), "" if h == "unresolved" else int(g.right.sum()),
                         "" if h == "unresolved" else int((~g.right).sum()),
                         "" if h == "unresolved" else pct(g.right.sum(), len(g), 2)])
    w(md(rows, ["Evidence the name-only method ended on", "Players", "Right man", "Wrong man", "Right"]))
    w("")
    wrong = by_name[~by_name.right]
    w(f"- Confirmed by clubs or draft: {int(checkable.right.sum()):,} right, {int((~checkable.right).sum())} wrong.")
    reg_wrong = audit[audit.how == "register"]
    w(f"- \"Name only, unconfirmed\": {len(reg_wrong)} cases, all wrong **by construction of this test** (the right "
      "man is the later big leaguer the method was told to set aside, so whoever else carries the name is wrong). "
      "What they show is real, though: when the true man is not among the candidates, a lone namesake gets "
      f"accepted. That is why the {int((u.how == 'register').sum())} real records of this kind carry "
      "`identity.confirmed = False`; almost all are from before 1988, when there are no club records to check a "
      "name against.")
    if len(wrong[wrong.how != "register"]):
        w("- The wrong matches among the confirmed kinds:")
        w("")
        w(md([[r.name, r.date.date(), f"{r.from_team} to {r.to_team}", HOW_HEAD[r.how], r.note]
              for r in wrong[wrong.how != "register"].itertuples()],
             ["Name", "Date", "Move", "Evidence", "What was found"]))
    w("")

    # ---------------------------------------------------------- 3. the era cut-off
    w("## 3. Where the stats era starts")
    w("")
    w(f"`STATS_ERA_START = {P.STATS_ERA_START.date()}`. Decisions on or after that day show season lines; earlier "
      "ones show age and pedigree only. The rule depends on the date and nothing else, so it cannot hint at "
      "an outcome.")
    w("")
    w("The source holds minor-league seasons from 1988 only, and 1989 is incomplete. Rows on record (hitting "
      "lines, one per player, level and league):")
    w("")
    ll = P.league_lines()
    hit = ll[ll.group == "hitting"]
    seasons_tab = pd.crosstab(hit.season, hit.level)
    cols = [c for c in (11, 12, 13, 14, 15, 16, 17, 19) if c in seasons_tab.columns]
    w(md([[y] + [int(seasons_tab.loc[y, c]) for c in cols] for y in range(1988, 1994)],
         ["Season"] + [P.LEVEL_NAME[c] for c in cols]))
    w("")
    w("What a record would hold if the stats era began earlier, measured on the minor leaguers actually moved "
      "(each row: decisions from 1 November of that year to the end of the next season):")
    w("")
    rows = []
    for last in range(1987, 1993):
        idx = [i for i, s in enumerate(states) if s.season - 1 == last and s.resolved]
        forced = [P.record(states[i].identity, recs[i]["name"], recs[i]["pid"], recs[i]["date"], recs[i]["from_team"],
                           era="stats") for i in idx]
        if not forced:
            continue
        k = len(forced)
        rows.append([f"after the {last} season", k,
                     pct(sum(any(x.season == last for x in s.lines) for s in forced), k),
                     pct(sum(len(s.lines) > 0 for s in forced), k),
                     f"{np.mean([len(s.lines) for s in forced]):.2f}",
                     pct(sum(len(s.lines) == 0 and s.seasons_played == 0 for s in forced), k)])
    w(md(rows, ["Decisions", "Identified minor leaguers", "with a line for that last season",
                "with any completed-season line", "lines per record", "no line at all"]))
    w("")
    w("Why 1 November 1990 and not 1 November 1989: after the 1989 season the most recent season on record is the "
      "incomplete one. The source has no 1989 lines at all for short-season, Rookie or South Atlantic League "
      "clubs, which is where the youngest prospects play, so a record would say \"did not play last season\" "
      "about men who did. After the 1990 season the most recent season is complete at every level. The cost of "
      f"the later date is the {int(((u.date >= pd.Timestamp(1989, 11, 1)) & (u.date < P.STATS_ERA_START)).sum())} "
      "minor leaguers moved between the two dates, who get a pedigree record. It is one constant; the owner "
      "can move it.")
    w("")

    # ---------------------------------------------------------- 4. coverage in the stats era
    w("## 4. What the stats era records hold")
    w("")
    w(f"All {n_st:,} minor leaguers in decisions from {P.STATS_ERA_START.date()} on "
      f"({int((st & ~np.array([s.in_season for s in states])).sum()):,} offseason, "
      f"{int((st & np.array([s.in_season for s in states])).sum()):,} in season).")
    w("")
    rows = []
    for c in cov.columns:
        v = cov.loc[st, c].dropna()
        if len(v):
            rows.append([c, len(v), int(v.sum()), pct(int(v.sum()), len(v))])
    w(md(rows, ["", "Records it applies to", "Yes", "Share"]))
    w("")
    sts = [s for s in states if s.era == "stats" and s.resolved]
    src = pd.Series([s.role_source or "not known" for s in sts]).value_counts()
    w("Where \"pitcher or hitter\" comes from:")
    w("")
    w(md([[k, int(v), pct(v, len(sts))] for k, v in src.items()], ["Source", "Records", "Share"]))
    w("")
    w("\"lines\" = his own playing time before the date. \"primary position\" = he has no playing time on record "
      "before the date, so the record takes whether MLB's person file calls him a pitcher or something else "
      "(a man the file gives no position stays without a role): the one documented exception to the "
      "no-future rule (measured in section 5).")
    w("")
    hitters = [s for s in sts if s.role == "hitter"]
    can = [s for s in hitters if P.position_on_record(s.date)]
    without = [s for s in can if s.position is None]
    early_pos = sum(1 for s in hitters if not P.position_on_record(s.date) and s.position is not None)
    w(f"**A hitter's position.** {len(can):,} of the {len(hitters):,} hitters are at a date where games by position "
      f"can be on record (the {P.FIRST_FIELDING} season or later); {len(can) - len(without):,} of them have a position "
      f"from those games and {len(without)} do not"
      + (" (" + "; ".join(f"{s.name}, {s.date.date()}: {s.note}" for s in without) + ")" if without else "")
      + f". The other {len(hitters) - len(can):,} are at earlier dates and {early_pos or 'none'} of them has a "
      "position: a card of such a date has no position line for any hitter.")
    w("")

    def todate_outcome(s) -> str:
        if s.todate_ok and s.season < P.FIRST_GAMELOG:
            return "his season total with the clubs he is leaving (only with the owner's switch on)"
        if s.todate_ok:
            extra = "; he also has games before the day for another club, not on the line" if s.todate_partial else ""
            return ("his games dated before the day for the clubs of the organisation he is leaving" if s.current.games > 0
                    else "given and empty: no game of his for those clubs is dated before the day") + extra
        return f"NOT SHOWN: {s.todate_note}"

    notes = pd.Series([todate_outcome(s) for s in due]).value_counts()
    w(f"**This season to date** is due for {len(due):,} in-season moves ({len(due_new):,} in seasons from "
      f"{P.FIRST_GAMELOG}, {len(due_old):,} earlier):")
    w("")
    w(md([[k, int(v), pct(v, len(due))] for k, v in notes.items()], ["Outcome", "Records", "Share"]))
    w("")
    empty = [x for x in given_new if x.current.games == 0]
    w(f"An empty line is a true statement about the day, not missing data: {sum(1 for x in empty if x.season == 2020)} "
      f"of the {len(empty)} are from 2020, when no minor-league season was played, and "
      f"{sum(1 for x in empty if x.season != 2020 and x.date.month <= 6)} of the other "
      f"{sum(1 for x in empty if x.season != 2020)} are dated before July (the major-league season, which decides "
      "\"in season\" here, opens before the minor leagues do, and short-season and Rookie leagues start in "
      "mid-June). Where a source hole touches the season the record says so in `gaps`.")
    w("")
    w(f"**The game-by-game files.** {gc['files']:,} files were downloaded for {gc['player_seasons']:,} player-seasons: "
      "every identified minor leaguer moved during a season, for that season (hitting and pitching; games by "
      f"position from {P.FIRST_GAMELOG}). The service returns dated games for {gc['early_with_games']} of the "
      f"{gc['early_seasons']:,} player-seasons before {P.FIRST_GAMELOG} and for {gc['dated_with_games']:,} of the "
      f"{gc['dated_seasons']:,} from {P.FIRST_GAMELOG} on (2020 had no season). The dated games run from "
      f"{gc['first_day']} to {gc['last_day']}; every one is a regular-season game (types on file: "
      f"{', '.join(gc['game_types'])}). Added up over a whole season, the dated games equal the season total the "
      f"service gives for the same man in **{gc['same']:,} of {gc['both']:,}** cases, on every one of the "
      f"{len(P.STAT_COLS) - 1} counting numbers but games played (hitting and pitching separately; from "
      f"{P.FIRST_GAMELOG} on, a season total with no dated games behind it, or the reverse: {gc['one_sided']}). So a to-date line is the same kind of "
      "number as a completed season's line, stopped at a date. The games column is the one exception: in "
      f"{gc['g_short']} of the {gc['both']:,} (batting lines: {gc['g_short_hitting']}) the dated file has fewer "
      f"games than the season total (more: {gc['g_more']}), because it lists only the games in which a man came "
      "to bat. Most are pitchers. A to-date line's count of games as a hitter can therefore be a game or two "
      "short; games are shown, never used in an index.")
    w("")
    sz = gc["size"]
    groups = [("Triple-A to Single-A (full-season leagues)", sz.level.isin([11, 12, 13, 14])),
              ("Short-season A, Rookie, foreign rookie", sz.level.isin([15, 16, 17])),
              ("All", pd.Series(True, index=sz.index))]
    w("**How much of a season a to-date line holds** (seen with hindsight the record-builder does not use: his "
      "playing time before the day as a share of his whole season in the dated games):")
    w("")
    w(md([[k, int(m.sum()), f"{100 * sz.share[m].median():.0f}%", f"{100 * sz.held[m].median():.0f}%",
           f"{100 * sz.held[m].quantile(0.25):.0f}% to {100 * sz.held[m].quantile(0.75):.0f}%"] for k, m in groups if m.sum()],
         ["Level he mostly played at", "Lines with games", "`season_share` (median)",
          "share of his season on the line (median)", "middle half"]))
    w("")
    w("`season_share` follows the major-league calendar, which starts with the full-season minor leagues and "
      "ends about four weeks after them; short-season and Rookie leagues start in mid-June. Whoever scales a "
      "to-date line to a whole season should use the measured column, not `season_share` alone.")
    w("")
    back = und["back"]
    other = {k: v for k, v in und["withheld"].items() if "more games" not in k}
    w(f"**The owner's call: a move during a season before {P.FIRST_GAMELOG}** ({und['n']:,} identified records).")
    w("")
    w(f"- *As built* (`UNDATED_TODATE = False`): completed seasons only. {und['n'] - und['no_line_off']:,} of the "
      f"{und['n']:,} have at least one; {und['no_line_off']} have none and show age and pedigree alone "
      f"({und['label_role_off']} of them are called a pitcher or a hitter by the label). Nothing on these cards "
      "can come from after the day, and how complete one is depends only on its date.")
    w(f"- *With the switch on*: {und['given']:,} would also show his season total with the clubs of the "
      f"organisation he was leaving ({und['with_games']:,} with games; {und['short']} marked short because the "
      f"file shows him joining that club during the season). {sum(und['withheld'].values())} would still show none: "
      f"{len(und['calendar'])} because the total holds more games than had been played by that date"
      + (f" ({'; '.join(und['calendar'])})" if und["calendar"] else "")
      + (", " + ", ".join(f"{v}: {k}" for k, v in other.items()) if other else "") + ".")
    w(f"- *What the switch risks.* The total is right only if the man really left on the day the transaction "
      f"file gives. Where that can be checked ({P.FIRST_GAMELOG} on) {len(gc['after'])} of {gc['checked']:,} totals "
      f"held games from after the day and {len(gc['on_day'])} a game on the day. Before {P.FIRST_GAMELOG} the "
      f"calendar proves {len(und['calendar'])} impossible, and the rest cannot be checked by anything in the "
      "sources: a total that holds a week of later games looks like any other. That is a piece of the future on "
      f"a card (rule 1), rarely. And with the switch on, the {back} trades that send a man back to the same club "
      "later that season (`returned_later()`) must be kept out of the question pool by the pool stage: their "
      "totals certainly hold later games, and the record-builder no longer looks at later trade rows to withhold "
      "them.")
    w("")
    nol = pd.Series([s.note for s in sts if not s.has_lines]).value_counts()
    w("Identified, in the stats era, and no line at all (a real state, not missing data, unless a hole is listed):")
    w("")
    w(md([[k, int(v)] for k, v in nol.items()], ["Record note", "Records"]))
    w("")
    ds = pd.Series([s.draft_status for s in sts]).value_counts()
    w("Draft finding in the stats era: " + "; ".join(f"{k}: {int(v)} ({pct(v, len(sts))})" for k, v in ds.items()) + ".")
    w("")

    # ---------------------------------------------------------- 5. outcome-blindness
    w("## 5. The outcome-blindness table")
    w("")
    w("The rule that still stands from the first design: **missing data must never hint at how a career turned "
      "out.** So every coverage number is split here by the one outcome fact the files carry: did the player "
      "later reach the majors (the file gives his id) or never (name only)? If the two columns differ, a player "
      "of the game could learn something from how complete a card is.")
    w("")
    for e, mask, title in (("stats", st, f"Stats era (decisions from {P.STATS_ERA_START.date()})"),
                           ("pedigree", ~st, f"Pedigree era (decisions before {P.STATS_ERA_START.date()})")):
        a_, b_ = mask & made, mask & ~made
        w(f"### {title}")
        w("")
        rows = []
        for c in cov.columns:
            x, y = cov.loc[a_, c].dropna(), cov.loc[b_, c].dropna()
            if not len(x) and not len(y):
                continue
            g = (x.mean() - y.mean()) * 100 if len(x) and len(y) else float("nan")
            rows.append([c, f"{pct(int(x.sum()), len(x))} of {len(x):,}", f"{pct(int(y.sum()), len(y))} of {len(y):,}",
                         "n/a" if np.isnan(g) else f"{g:+.1f}"])
        w(md(rows, ["", "Later reached the majors", "Never did", "Gap (points)"]))
        w("")
        f_ = full[mask]
        m_ = made[mask]
        thin_never = int((~f_ & ~m_).sum())
        thin = int((~f_).sum())
        w(f"What a player of the game could infer in this era: {pct(m_.sum(), len(m_))} of these minor leaguers "
          f"later reached the majors. Among the {int(f_.sum()):,} with a full record it is "
          f"{pct((f_ & m_).sum(), f_.sum())}; among the {thin:,} without one it is {pct((~f_ & m_).sum(), thin)} "
          f"({thin_never:,} of the {thin:,} never made it).")
        w("")
    w("### By period")
    w("")
    rows = []
    for lo, hi, label in [(1969, 1979, "1969-79"), (1980, 1987, "1980-87"), (1988, 1990, "1988 to Oct 1990")]:
        m = (year >= lo) & (year <= hi) & ~st
        rows.append([label, int((m & made).sum()), pct(full[m & made].sum(), (m & made).sum()), "n/a",
                     int((m & ~made).sum()), pct(full[m & ~made].sum(), (m & ~made).sum()), "n/a",
                     pct(ident[m & ~made].sum(), (m & ~made).sum())])
    for _start, label in FIVE_YEARS:
        m = period == label
        a_, b_ = m & made, m & ~made
        rows.append([label, int(a_.sum()), pct(full[a_].sum(), a_.sum()), pct(first_year[a_].sum(), a_.sum()),
                     int(b_.sum()), pct(full[b_].sum(), b_.sum()), pct(first_year[b_].sum(), b_.sum()),
                     pct(ident[b_].sum(), b_.sum())])
    w(md(rows, ["Decisions", "Reached the majors", "full record", "full, or first season under way", "Never did",
                "full record", "full, or first season under way", "of them, identified"]))
    w("")
    w("A full record includes \"has not played yet\" (see below). \"First season under way\" is the one kind "
      f"left over: a man moved DURING his first professional season before {P.FIRST_GAMELOG}, when the source dates "
      "no games. He has no completed season and his games that summer cannot be shown, so his record is age, "
      "hand, pitcher-or-hitter and draft, and it cannot say \"has not played yet\" because he may have. "
      f"There are {int((first_year & ~full & st).sum())} such records "
      f"({int((first_year & ~full & st & made).sum())} of men who reached the majors, "
      f"{int((first_year & ~full & st & ~made).sum())} of men who did not); the second column counts them as full.")
    w("")
    w("### Put plainly")
    w("")
    def thin_cause(x) -> str:
        if not x.resolved:
            return "not identified"
        if x.identity.mlbam is None:
            return "identified in the register only (no MLB id)"
        if x.record_kind == "has not played yet":
            return "has not played yet, and a personal detail is missing (no position label to say pitcher or hitter, or no bats / throws)"
        if not x.has_lines:
            return x.record_kind + ": " + x.note
        if P.position_on_record(x.date) and x.position is None and x.role == "hitter":
            return "a hitter whose lines on the record have no games by position"
        return "a personal detail missing (age, bats / throws, pitcher-or-hitter or the draft finding)"

    thin = pd.DataFrame([(thin_cause(x), bool(mk)) for x, mk, f_ in zip(states, made, full) if x.era == "stats" and not f_],
                        columns=["cause", "made"])
    w(f"- **Stats era: the gap is small.** {100 * gap['stats'][0]:.1f}% against {100 * gap['stats'][1]:.1f}% full "
      f"records. Every one of the {len(thin)} records that fall short, by cause:")
    w("")
    w(md([[k, int((g.made).sum()), int((~g.made).sum())] for k, g in sorted(thin.groupby("cause"), key=lambda kv: -len(kv[1]))],
         ["Why the record is not full", "Later reached the majors", "Never did"]))
    w("")
    w("  A name that could not be identified is always a man who never made it (an id is exact), which is why "
      "nothing from `identity` may reach a card. The other causes are states of the day, not missing data.")
    ny = [(x, bool(mk)) for x, mk in zip(states, made) if x.era == "stats" and x.record_kind == "has not played yet"]
    ny_late = [(x, mk) for x, mk in ny if x.date >= FIVE_YEARS[-1][0]]
    w(f"- **\"Has not played yet\" is a full record of its own kind.** {len(ny)} stats-era men had no game on record "
      f"before the date ({sum(1 for _x, mk in ny if mk)} later reached the majors, {sum(1 for _x, mk in ny if not mk)} did "
      f"not). Their record is age, hand, pitcher or hitter, draft, and one fixed sentence: \"{P.NOT_PLAYED_NOTE}\". "
      "That was true on the day, so it is not missing data and is counted as full; a card for it must be laid out "
      f"as its own kind, never as a thin version of the usual one. {len(ny_late)} of them are dated from "
      f"{FIVE_YEARS[-1][0].strftime('%-d %B %Y')} on ("
      + "; ".join(f"{x.name} ({x.date.date()})" for x, _mk in sorted(ny_late, key=lambda xm: xm[0].date))
      + f"), {sum(1 for _x, mk in ny_late if not mk)} of those men who never reached the majors: 2019 and 2020 "
      "draftees and signings, moved when no minor-league season was being played. \"Never reached the majors\" "
      "here only means \"not by February 2022\", when the transaction file ends. The rating must give such a man "
      "a sensible value from age and pedigree alone.")
    w(f"- **Pedigree era: the gap is large and cannot be engineered away.** {100 * gap['pedigree'][0]:.1f}% against "
      f"{100 * gap['pedigree'][1]:.1f}%. The reason is in the sources, not in the code: MLB's files hold a full "
      "person record (bats, throws, birth date) for every man who reached the majors, but for a man who did "
      "not, and who played before the 1988 seasons the service holds, there is often only a draft-list stub or "
      "nothing. If pedigree-era cards showed every field they have, a thin card would mean \"never made it\" "
      "almost every time.")
    w("- **MLB's position label is a whole-career label, and a hitter's position is no longer taken from it.** "
      "The first version of this report said a leak in the labels had been closed by showing the label only as "
      "catcher / infielder / outfielder. The independent review showed that was not enough, and this run "
      f"measures it on every minor-league hitter-season {P.FIRST_FIELDING}-{P.LAST_STATS} with 100 or more plate "
      "appearances: the label against the position the man actually played most that season.")
    w("")
    a_, b_ = lab["made"], lab["never"]
    w(md([["hitter-seasons", f"{a_['n']:,}", f"{b_['n']:,}"]]
         + [[text, pct(*a_[k]), pct(*b_[k])] for k, text in (
             ("group", "the label's group (catcher / infield / outfield) is the one he played most"),
             ("of", "label says outfielder: he played the outfield most"),
             ("c_given_label", "label says catcher: he caught most"),
             ("label_given_c", "he caught most: the label says catcher"))],
         ["", "Later reached the majors", "Never did"]))
    w("")
    w("  The label is one position for a whole career, and it fits the two groups differently: for a man it "
      "calls an outfielder it is right more often when he never made it, for a man it calls a catcher more "
      "often when he did. Either way the same label is a different fact for the two groups. The exact labels "
      "differ even more; hitters on file who are professionals in the register:")
    w("")
    pl = position_labels()
    tot = pl.sum()
    keep = [k for k in ("OF", "IF", "LF", "CF", "RF", "DH", "X", "1B", "2B", "3B", "SS", "C") if k in pl.index]
    w(md([[k, f"{pct(pl.loc[k, 'reached'], tot['reached'])}", f"{pct(pl.loc[k, 'never'], tot['never'])}"] for k in keep],
         ["Label in the person file", f"of the {int(tot['reached']):,} who reached the majors",
          f"of the {int(tot['never']):,} who never did"]))
    w("")
    w(f"  So a hitter's position comes from games by position played before the date ({P.FIRST_FIELDING} on) and "
      "from nothing else. At earlier dates no hitter has one: that is a fact about the date, the same for "
      "everybody.")
    w("")
    ra, rb = rowpos["late"][True], rowpos["late"][False]
    rc, rd = rowpos["early"][True], rowpos["early"][False]
    w("  **One more source was tested and turned down: the position printed on each SEASON ROW** of the season "
      "files (the reviewer's idea: it might be that season's position, and so a dated source for the years "
      f"before {P.FIRST_FIELDING}). Measured on every hitting row with 50 or more plate appearances whose row "
      "position is not pitcher:")
    w("")
    w(md([[f"{P.FIRST_FIELDING}-{P.LAST_STATS}: rows with 20 or more games at one position", f"{ra['n']:,}", f"{rb['n']:,}"],
          ["... the row's position is the one he played most that season", pct(ra["same"], ra["n"]), pct(rb["same"], rb["n"])],
          ["... same catcher / infield / outfield group", pct(ra["group"], ra["n"]), pct(rb["group"], rb["n"])],
          [f"{P.FIRST_STATS}-{P.FIRST_FIELDING - 1}: rows", f"{rc['n']:,}", f"{rd['n']:,}"],
          ["... the row says \"DH\"", pct(rc["dh"], rc["n"]), pct(rd["dh"], rd["n"])],
          ["... the row names a fielding position (catcher, an infield or an outfield spot)", pct(rc["fielding"], rc["n"]),
           pct(rd["fielding"], rd["n"])]],
         ["", "Later reached the majors", "Never did"]))
    w("")
    w(f"  From {P.FIRST_FIELDING} the row position is that season's position, the same for both groups, but it is "
      "worked out from the same games by position a record already uses, so it adds nothing. Before "
      f"{P.FIRST_FIELDING}, where a dated source is missing, it is a placeholder: \"DH\" on most rows, a real "
      "fielding position on few, and on those few more often for men who reached the majors. It is therefore "
      "not used. `position_source` is \"fielding\" for every hitter who has a position.")
    by_label = {(e, m): sum(1 for x, mk in zip(states, made) if x.resolved and x.era == e and bool(mk) == m
                            and x.role_source == "primary position")
                for e in ("stats", "pedigree") for m in (True, False)}
    no_role = {(e, m): sum(1 for x, mk in zip(states, made) if x.resolved and x.identity.mlbam is not None and x.era == e
                           and bool(mk) == m and x.role is None)
               for e in ("stats", "pedigree") for m in (True, False)}
    w(f"- **What is still read from the label: pitcher or not, and only for a man with no playing time on record "
      f"before the date.** Measured on every minor leaguer's first season on record (30 or more plate appearances "
      f"and outs together): the label's \"pitcher or not\" is what he did that season for "
      f"{pct(*a_['pitcher'], 2)} of the {a_['pitcher'][1]:,} who later reached the majors and "
      f"{pct(*b_['pitcher'], 2)} of the {b_['pitcher'][1]:,} who never did. It is used for "
      f"{by_label[('stats', True)] + by_label[('stats', False)]} stats-era records ({by_label[('stats', True)]} who "
      f"reached the majors, {by_label[('stats', False)]} who did not) and for every pedigree-era record, where "
      "there are no lines to go by. When the file gives no position at all the man has no role: that happens "
      f"to {no_role[('stats', True)]} and {no_role[('stats', False)]} identified stats-era records with an MLB id "
      f"(reached / never), and to {no_role[('pedigree', True)]} and {no_role[('pedigree', False)]} in the pedigree "
      "era, where it is part of the gap already shown.")
    w("- **What the next stage should do** (the owner's call where marked):")
    w("  1. Never put anything from `state.identity` on a card or into the rating: how a man was identified is "
      "itself the outcome.")
    w(f"  2. Ages are whole years already (a few never-made-it players have only a birth year; for "
      f"{len(conflict)} stats-era records the two sources of a birth date disagree: `age_conflict`).")
    w("  3. Stats era: use the full record. Leave the position line out for every hitter at a date where "
      "`position_on_record(date)` is False, and lay out `record_kind == \"has not played yet\"` as a card of its "
      "own kind with its fixed wording. Never show an index without the playing time under it: "
      "`index_reading(line, name)` hands over the value, the playing time and which way the index points.")
    w("  4. Resolve each name once, when the pool is built, and call `record()` with the stored identity from "
      f"then on. Drop the {len(turned_st)} stats-era move(s) whose identity is `direction_suspect`"
      + (" (" + "; ".join(f"{r.name}, {r.date.date()}, listed {r.from_team} to {r.to_team}" for r in turned_st.itertuples()) + ")"
         if len(turned_st) else "") + ", and consider dropping moves whose record is `todate_partial`.")
    w("  5. Pedigree era (**owner's call**): either (a) keep trades with a minor leaguer before "
      f"{P.STATS_ERA_START.date()} out of the question pool, as is already done for other data that cannot be "
      "trusted, or (b) show such a man with a fixed short card that every identified player can fill (see the "
      "single-field rows above for which fields come closest), accepting the gap printed here. What must not "
      "happen is a card whose completeness varies from man to man.")
    from . import moves
    all_trades = moves.trades()
    early = [t for t in all_trades if t.date < P.STATS_ERA_START]
    tid_early = {x for x, d in zip(u.why, u.date) if x.startswith("trade") and d < P.STATS_ERA_START}
    tid_late = {x for x, d in zip(u.why, u.date) if x.startswith("trade") and d >= P.STATS_ERA_START}
    r5_early = int(((u.kind == "rule 5") & (u.date < P.STATS_ERA_START)).sum())
    w(f"     What (a) would cost: {len(tid_early):,} of the {len(early):,} trades dated before "
      f"{P.STATS_ERA_START.date()} include at least one minor leaguer ({pct(len(tid_early), len(early))}); in the "
      f"stats era it is {len(tid_late):,} of {len(all_trades) - len(early):,} "
      f"({pct(len(tid_late), len(all_trades) - len(early))}). {r5_early} Rule 5 picks are dated before it too. "
      "(All trades in the transaction file, before any other reason for keeping one out of the pool.)")
    w("")

    # ---------------------------------------------------------- 6. agreement of the two routes
    w("## 6. Do the two routes describe a player the same way?")
    w("")
    w("The rating will be fitted on every minor leaguer through `league_state(mlbam, season)` (season files, one "
      "row per player, level and league) and applied to traded players through `state()` (one-player files, one "
      "row per club). Both end in the same function, `build_state()`. For a traded player at an offseason date "
      "both routes exist, so they can be compared field by field: season age, role, position and its source, "
      "bats/throws, draft finding, experience, which seasons have a line, the levels in each, playing time and "
      "every counting stat at each level, leagues, number of clubs, and every index.")
    w("")
    w(f"**{agree_same:,} of {agree_n:,} records agree on all of it ({pct(agree_same, agree_n, 2)}).**")
    w("")
    if kinds:
        w(md([[k, len(v), "; ".join(v[:4]) + (" ..." if len(v) > 4 else "")] for k, v in sorted(kinds.items())],
             ["What differs", "Records", "Which"]))
        w("")
        w("Explanation of each kind:")
        w("")
        notes_ = {
            "games played": "the service's own games column is not consistent between its two answers for a few "
                            "player-seasons (see the cross-check below); every other number on those lines agrees. "
                            "Games are shown, never used in an index.",
        }
        for k in sorted(kinds):
            w(f"- **{k}**: {notes_.get(k, 'not yet explained: look at the records named above.')}")
        w("")
    w("This agreement was not free. Asked for a whole level at once, the service adds a player's clubs at that "
      "level together even when they were in different leagues and files the sum under one of them: "
      f"{xc['multi_league']:,} of {xc['level_rows']:,} player-season-level rows ({pct(xc['multi_league'], xc['level_rows'])}). "
      "That would have measured part of a man's season against the wrong league and bent the league averages "
      "themselves. The season files are therefore fetched one league at a time, where each row is exact.")
    w("")
    w("### The three copies of the season totals, against one another")
    w("")
    bad = {c: v for c, v in xc["level_diff"].items() if v}
    w(f"- League-by-league files against whole-level files: the same {xc['level_rows']:,} player-season-level rows "
      f"in both ({'yes' if xc['same_keys'] else 'NO'}); every counting stat adds up to the same total in every row"
      + (", except: " + ", ".join(f"{c} in {v} rows" for c, v in bad.items()) if bad else "") + ".")
    bad = {c: v for c, v in xc["player_diff"].items() if v}
    w(f"- One-player files against league-by-league files, seasons {P.FIRST_STATS}-{P.LAST_STATS}: {xc['both']:,} "
      "player-season-level-league rows are in both; they differ in: "
      + (", ".join(f"{c} in {v} rows" for c, v in bad.items()) if bad else "nothing") + ".")
    w(f"- Rows only in the one-player files: {xc['only_player']} ("
      + ", ".join(f"{k}: {v}" for k, v in xc["only_player_where"].items()) + f"; {xc['only_player_2018_mex']} of them "
      "are the 2018 Mexican League, which the service files as two half-seasons and leaves out of its season "
      f"answer). Rows only in the league files: {xc['only_league']}.")
    w("  A record built by club therefore occasionally holds a line the league route does not. The Mexican League "
      "is independent and is kept off the ladder of levels in both routes.")
    w("")

    # ---------------------------------------------------------- 7. holes
    w("## 7. Known holes in the sources, and what the layer does about each")
    w("")
    pl_ = P.player_lines()
    lf = P.league_fielding()
    by_lg = pd.crosstab(hit.league, hit.season)
    names = P.affiliates().drop_duplicates("league").set_index("league").league_name.to_dict()
    missing = []
    for lg in by_lg.index:
        have = [y for y in by_lg.columns if by_lg.loc[lg, y] > 0]
        gone = [int(y) for y in range(min(have), max(have) + 1) if by_lg.loc[lg, y] == 0]
        missing.append((names.get(lg, str(lg)), min(have), max(have), gone))
    aff = P.affiliates()
    a88 = aff[(aff.season >= P.FIRST_STATS) & (aff.season <= P.LAST_STATS) & aff.level.between(11, 16)]
    rows = [
        ["No minor-league season before 1988",
         f"first season in the league files: {int(ll.season.min())}; in the one-player files: {int(pl_.season.min())}",
         "Decisions before the stats era show age and pedigree only. `seasons_played` counts seasons on record, "
         "not seasons played: for a man who turned professional before 1988 it undercounts, and "
         "`pro_seasons` (from his first professional season) is the honest number."],
        ["1989: no short-season A, Rookie or South Atlantic League lines",
         "see the table in section 3",
         "The stats era starts after the 1990 season. A record whose seasons include 1989 carries the hole in "
         "`gaps`."],
        ["1992: no Carolina League or Florida State League lines",
         f"High-A hitting rows: {int(seasons_tab.loc[1991, 13])} in 1991, {int(seasons_tab.loc[1992, 13])} in 1992, "
         f"{int(seasons_tab.loc[1993, 13])} in 1993",
         "Listed in `gaps` on every record whose seasons include 1992; a missing 1992 line on such a record must "
         "not be read as \"did not play\"."],
        ["Foreign and independent leagues start late",
         "; ".join(f"{nm}: {lo}-{hi}" + (f" (missing {', '.join(map(str, gone))})" if gone else "")
                   for nm, lo, hi, gone in missing if lo > 1988 or hi < 2019 or (gone and nm == "Mexican League")),
         "Dominican and Venezuelan Summer League lines are a level of their own (\"Foreign rookie\", below "
         "Rookie); the Mexican League is kept off the ladder. A man who was in a summer league before it is on "
         "record shows no line, and `gaps` says so."],
        ["No games by position before 2005",
         f"first season with fielding rows: {int(lf.season.min())}",
         "At a date before them no hitter has a position on a record (`position_on_record(date)` is False), for "
         "every player alike. The person file's label is not used."],
        ["No 2020 minor-league season", f"rows for 2020: {int((ll.season == 2020).sum())}",
         "Decisions in the 2020-21 offseason show 2019 and earlier; `gaps` says why 2020 is empty."],
        ["The draft lists hold the regular June draft only",
         f"{len(picks):,} picks, {picks.year.min()}-{picks.year.max()}, phase codes present: "
         + ", ".join(sorted(picks.phase.dropna().unique())),
         "The January drafts and secondary phases (held through 1986) are not there. A man who turned "
         f"professional by {P.DRAFT_PHASES_LAST + 1} and is in no June list gets \"not in the June lists\", never "
         "\"not drafted\". There is no signing bonus and no position recorded at the draft (the pick's position is "
         "the same whole-career label as the person file's)."],
        ["Some picks are filed under an id of their own",
         f"{orphans:,} of {len(picks):,} picks ({pct(orphans, len(picks))}) carry an id the register does not know",
         f"{len(links)} of them are given to the registered player they belong to (same name, first professional "
         "season in the draft year or the next, no pick of his own that year, age fits the school kind, and "
         "unique both ways). The rest stay unlinked: such a man reads \"not drafted\" although he was."],
        ["School kind is mostly not in the lists",
         f"the list states a school class for {sch['by_source'].get('class', 0):,} of {sch['picks']:,} picks "
         f"({sch['first_class_year']}-{sch['last_class_year']} only). For the rest it is worked out: "
         + ", ".join(f"{k}: {v:,}" for k, v in sch["by_source"].items() if k != "class"),
         "The kind is read from the school's name (\"HS\", \"CC\" ...), from the same school being marked a "
         "junior college on another pick, and, where the name says nothing, from the pick's age at the draft "
         f"(under {P.SCHOOL_AGE_HS} a high school, under {P.SCHOOL_AGE_JC} a junior college). Run on the "
         f"{sch['checked']:,} picks whose kind the list states, the name alone is right {pct(sch['name_agree'], sch['checked'])} "
         f"of the time and name plus age {pct(sch['agree'], sch['checked'])} ("
         + "; ".join(f"{k}: {pct(a, b)}" for k, (a, b) in sch["by_kind_agree"].items())
         + f"). Junior colleges are the weak spot. An age is on file for {100 * sch['age_known']:.0f}% of all picks "
         f"but only {100 * sch['age_known_early']:.0f}% of those before 1980, and the check itself covers recent "
         "drafts only: treat the kind as reliable for high school against college, less so for junior college "
         "against four-year. Median age at the draft by kind: "
         + ", ".join(f"{k} {v:.1f}" for k, v in sorted(sch["median_age"].items())) + "."],
        ["Some clubs have no known parent",
         f"{pct(a88.org.isna().sum(), len(a88))} of minor-league club-seasons {P.FIRST_STATS}-{P.LAST_STATS} "
         "(co-op and independent clubs; all Mexican League clubs)",
         "Does not touch a record as built: a dated to-date line counts every game before the day, whatever the "
         "club. It would matter only with `UNDATED_TODATE` on (a line with such a club cannot be tied to the "
         "organisation he is leaving). Completed seasons are not affected."],
        [f"Games are dated only from the {P.FIRST_GAMELOG} season",
         f"dated games for {gc['early_with_games']} of {gc['early_seasons']:,} player-seasons before "
         f"{P.FIRST_GAMELOG}; for {gc['dated_with_games']:,} of {gc['dated_seasons']:,} from {P.FIRST_GAMELOG} on",
         f"From {P.FIRST_GAMELOG} a to-date line is his games dated before the day. Before it none is shown: "
         f"{len(due_old):,} in-season records show completed seasons only (section 4; the owner's call)."],
        ["A league's averages are not known until the season ends",
         f"from one season to the next a league's hitting baseline moves by a median of {drift['hit_median']:.1f} "
         f"index points (9 in 10 moves are under {drift['hit_p90']:.1f}); its run baseline by {drift['pit_median']:.1f} "
         f"({drift['pit_p90']:.1f})",
         "A to-date line is measured against the league's last completed season "
         f"(up to {P.BASELINE_LOOKBACK} seasons back for a league with a gap). That is the price of not using "
         "the future."],
        ["Two sources of a birth date",
         f"{born['both']:,} players have one in both; identical for {pct(born['same'], born['both'])}, same year "
         f"for {pct(born['same_year'], born['both'])}",
         "The register is used first, MLB's file second; `age_source` says which. When both exist and differ the "
         f"record says by how much (`age_conflict`, in years): {len(conflict)} stats-era records, "
         f"{sum(1 for x in conflict if x.age_conflict > 0.5)} by more than half a year. Nothing in the sources says "
         "which of the two is right."],
        ["The same man could be filed under two ids",
         f"same name and same birth date under two ids, both with minor-league lines: {split['names']} names in the "
         f"whole person file, {split['mine']} among the players moved",
         "Not repaired (nothing to repair among the players moved). A career split under two ids whose birth "
         "dates also differ could not be told from two men of the same name, and is not looked for."],
        ["Not park-adjusted", "no park data in the sources",
         "Every index compares a man with his league, not with his home park. Said wherever an index is described."],
    ]
    w(md(rows, ["Hole", "Measured", "What the layer does"]))
    w("")

    # ---------------------------------------------------------- 8. examples
    w(f"## 8. Twenty records, picked by a fixed random seed ({EXAMPLE_SEED})")
    w("")
    w("Printed in full for a human to check against any reference. Real names appear here because this is an "
      "internal report; on a card the name and the identity line are sealed until the answer.")
    w("")
    rng = random.Random(EXAMPLE_SEED)
    for i in sorted(rng.sample(range(n), N_EXAMPLES)):
        r = recs[i]
        outcome = "later reached the majors" if isinstance(r["pid"], str) else "never reached the majors"
        w("```")
        w(f"[{r['kind']}: {r['from_team']} to {r['to_team']}; {outcome}]")
        w(P.describe(states[i]))
        w("```")
        w("")

    # ---------------------------------------------------------- 9. for the rating and the cards
    w("## 9. For whoever builds the rating and the cards")
    w("")
    w(f"Things in a record that are easy to misread. The counts are over the {haz['lines']:,} season lines on the "
      "stats-era records of this report.")
    w("")
    w("- **The indexes do not all point the same way.** Higher is better for the player on `ops_index`, "
      "`bb_index` (a hitter's walks), `ra_index`, `era_index` and `pk_index` (a pitcher's strikeouts). Higher is "
      "WORSE on `k_index` (a hitter's strikeouts) and `pbb_index` (a pitcher's walks).")
    w(f"- **An index is only as good as the playing time under it.** {haz['hit_under_20']:,} of the {haz['hit']:,} "
      f"lines with a hitting index rest on fewer than 20 plate appearances ({haz['hit_under_50']:,} on fewer than "
      f"{P.REAL_PA}); {haz['pit_under_15']:,} of the {haz['pit']:,} with a pitching index rest on fewer than five "
      f"innings ({haz['pit_under_45']:,} on fewer than {P.REAL_OUTS // 3}). {haz['capped']} pitching lines allowed "
      f"no run at all and carry the cap, {P.INDEX_CAP:.0f}. Weight or shrink every index by `pa` or `outs`, and "
      "never show one without them.")
    w(f"- **A pitcher's batting line is not a hitter's line.** {haz['pitcher_with_bat']:,} pitcher-seasons carry a "
      "hitting index from a handful of plate appearances. The record keeps the numbers, because they are true. "
      "`features()` gives each season one side of the ball (`s1_pitcher` says which) and blanks the other; "
      f"pitcher-seasons that still carry a batting index in `features()`: {haz['masked_leak']}.")
    w(f"- **The Mexican League is off the ladder of levels.** {haz['off_ladder']} lines are entirely in it: "
      "`top_level` and the `*_rank` features are empty for them, which means \"not on the ladder\", not "
      "\"level unknown\".")
    w("- **A to-date line is part of a season.** `league_state()`, the route the rating is fitted on, never "
      "produces one, so a rating fitted there has never seen a part-season. After `fold_current()` the line sits "
      "where last season would, still marked `to_date`, with `season_share` beside it. Its counting numbers "
      "(games, plate appearances, home runs, innings) are for part of a season and will read as a short season "
      "unless they are scaled (section 4 has the measured sizes) or left out in favour of rates and indexes. "
      "`fold_current()` also moves the age to 1 November of that season, where `league_state()` measures it.")
    w("- **Flags that describe the source and the date, not the player, stay out of the rating**: `current_due`, "
      "`todate_ok`, `todate_partial`, `gaps`, `note`, and everything in `identity`. `features()` leaves them out.")
    w("- **\"Never reached the majors\" in this report means \"not by February 2022\"**, when the transaction "
      "file ends. That is good enough to measure outcome-blindness. It is not an outcome to fit a rating on: "
      "outcomes belong to the value files, reached through `register().bbref`.")
    a_, b_ = bday["mine"][True], bday["mine"][False]
    w(f"- **Ages.** `age`, the age on each season line and the age at the draft are whole years. A birth date of "
      "1 January is read as a birth YEAR (the project lead's decision; `age_source` then says \"year only: "
      "1 January is a placeholder\"). Because ages are whole years, this changes no number on any record: a man "
      "born on 1 January has the same whole-year age all year as a man of whom only the year is known. For the "
      f"record, the measurement: of the {bday['register']:,} professionals with a full birth date in the register, "
      f"{bday['jan1']} were born on 1 January ({pct(bday['jan1'], bday['register'], 2)}), against {bday['jan2']} on "
      f"2 January and {bday['jul1']} on 1 July; one day in a year is {100 / 365.25:.2f}%. Among the stats-era records "
      f"here it is {a_[0]} of {a_[1]:,} who reached the majors and {b_[0]} of {b_[1]:,} who did not. From a birth "
      "year alone an age can be one year out. Where the two sources disagree, `age_conflict` says so.")
    w("")

    # ---------------------------------------------------------- 10. draft check, judgement calls
    w("## 10. Other checks")
    w("")
    both = dc[dc.ours & dc.theirs]
    w("**Draft findings against the transaction file.** The transaction file has draft rows only for men who "
      "reached the majors, so it cannot feed a record, but it can check one. Of the "
      f"{int(dc.theirs.sum()):,} such players it shows drafted in a regular June draft before the move, the layer "
      f"finds a June pick for {int((dc.ours & dc.theirs).sum()):,} ({pct((dc.ours & dc.theirs).sum(), dc.theirs.sum())}); "
      f"the same year in {pct((both.our_year == both.their_year).sum(), len(both))} of those and the same round in "
      f"{pct((both.our_round == both.their_round).sum(), len(both))}. It finds a pick the transaction file does not "
      f"have for {int((dc.ours & ~dc.theirs).sum())} players.")
    w("")
    b = P.league_baselines()
    w(f"**League averages.** {len(b):,} league-seasons. Non-pitchers' on-base average runs from {b.obp.min():.3f} to "
      f"{b.obp.max():.3f} (median {b.obp.median():.3f}), slugging from {b.slg.min():.3f} to {b.slg.max():.3f} "
      f"(median {b.slg.median():.3f}), runs per nine innings from {b.ra9.min():.2f} to {b.ra9.max():.2f} "
      f"(median {b.ra9.median():.2f}). By construction a league's own combined line scores exactly 100 on every "
      "index (tested in `tests/test_prospects.py`).")
    w("")
    w("**The time machine.** `tests/test_prospects.py` rebuilds a sample of records inside a copy of the data in "
      "which everything dated after the decision has been destroyed: later seasons deleted from every table "
      "(lines, games by position, league totals, club lists, draft lists); every season total of the season in "
      "progress deleted or overwritten with nonsense; every dated game played on the day or after it deleted or "
      "overwritten; the register's later facts (last season, big-league seasons, a first season still ahead) "
      "removed or scrambled; every hitter's position label in the person file swapped for another at random; "
      "and the transaction file set to fail if it is opened at all. The record, the numbers handed to the "
      "rating and the printed record must all come out identical. Identification is done before the wrecking "
      "and handed in: who a man is may be settled with later seasons (section 2); what was on record about him "
      "may not. A second test points the machine at records that DO need the destroyed years and checks that it "
      "notices. With `UNDATED_TODATE` on, a machine of its own spares what that mode needs: the man's totals "
      "with the club he is leaving, and the transaction file.")
    w("")
    w(f"**A move the transaction file may have the wrong way round.** `Identity.direction_suspect` (and the "
      "column of the same name in `universe()`) is True when the man played for the club the file says he LEFT "
      "only in the season AFTER the move: in the last completed season before it he has lines, none with that "
      "organisation, and in the first whole season after it he has a line with it and none with the club the "
      f"file says he joined. The same test for every traded player, id or name: {len(turned)} of {n:,} "
      f"({int(turned.pid.notna().sum())} who reached the majors, {int(turned.pid.isna().sum())} who did not; "
      f"{len(turned_st)} in the stats era"
      + (": " + "; ".join(f"{r.name}, {r.date.date()}, listed {r.from_team} to {r.to_team}" for r in turned_st.itertuples())
         if len(turned_st) else "")
      + f"). A stricter form, `universe().reversed`, also requires that he WAS with the joining club before the "
      f"move: {int(u.reversed.astype(bool).sum())}. Not every flagged move is a reversed one (a man sent back "
      "after a move that did not stick looks the same), so nothing is turned round here: the pool stage "
      "should drop these moves. Rule 5 picks are not tested.")
    w("")
    w(f"*Built in {time.time() - t0:.0f} seconds.*")
    w("")
    return "\n".join(L)


def main() -> None:
    text = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT} ({len(text.splitlines())} lines)")


if __name__ == "__main__":
    main()
