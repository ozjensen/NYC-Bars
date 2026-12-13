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
    """What a record holds, as yes / no (None = the question does not apply to this record)."""
    stats = s.era == "stats"
    full = [s.resolved, s.age_source in ("register", "mlb file"), s.bats is not None and s.throws is not None,
            s.role is not None, s.position is not None, s.draft_status in ("drafted", "not drafted", "not in the June lists")]
    return {
        "identified": s.resolved,
        "identity confirmed by a second source": s.resolved and s.identity.confirmed,
        "has an MLB id (needed for everything but age)": s.identity.mlbam is not None,
        "age from a full birth date": s.age_source in ("register", "mlb file"),
        "bats / throws on file": s.bats is not None and s.throws is not None,
        "pitcher or hitter known": s.role is not None,
        "position known (a pitcher counts)": s.position is not None,
        "role and position from before the date": s.role_source == "lines" and (s.position == "P" or s.position_source == "fielding"),
        "draft finding given (drafted, or in no list)": s.draft_status != "unknown",
        "in a June draft list": s.draft_status == "drafted",
        "first professional season known": s.first_pro_season is not None,
        "at least one completed-season line": (len(s.lines) > 0) if stats else None,
        "a line of any kind (completed or to date)": s.has_lines if stats else None,
        "to-date line given, where one is due": (bool(s.todate_ok) if s.current_due else None) if stats else None,
        "to-date line has games, where one is due": ((s.current is not None and s.current.games > 0)
                                                    if s.current_due else None) if stats else None,
        "FULL RECORD (all of: identified, age, bats/throws, role, position, draft finding"
        + (", a season line)" if stats else ")"): all(full) and (s.has_lines if stats else True),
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
    full_col = {e: next(c for c in cov.columns if c.startswith("FULL RECORD") and (", a season line" in c) == (e == "stats"))
                for e in ("stats", "pedigree")}
    full = np.where(era == "stats", cov[full_col["stats"]].fillna(False), cov[full_col["pedigree"]].fillna(False)).astype(bool)
    st = era == "stats"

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
      f"season line, {share(st, 'to-date line given, where one is due')} of in-season moves get a clean "
      f"this-season-to-date line, {share(st, 'age from a full birth date')} have an exact age, "
      f"{share(st, 'position known (a pitcher counts)')} a position, {share(st, 'draft finding given (drafted, or in no list)')} "
      f"a draft finding. **{pct(full[st].sum(), n_st)} have a full record.**")
    w(f"- **Before that (the \"pedigree era\", {n_pe:,} minor leaguers)** the source holds no usable seasons, so a "
      f"record is age, position, handedness and draft pedigree. Only **{pct(full[~st].sum(), n_pe)}** have all of "
      "those.")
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

    # ---------------------------------------------------------- 1. what a record holds
    w("## 1. What a record holds")
    w("")
    w("`state(name, pid, date, from_team)` returns what was on record on the morning of the decision:")
    w("")
    w("- **age** on the day (birth date from the Chadwick register; from MLB's file when the register has none);")
    w("- **pitcher or hitter, and position**: from his own playing record before the date where there is one "
      "(his lines say pitcher or hitter; games by position exist from 2005), otherwise from MLB's person file, "
      "shown only as catcher / infielder / outfielder (section 5 explains why not more exactly);")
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
    w("**This season to date** is the hard part, because the source has season totals per club, not per day. "
      "The rule: in the season of an in-season move, only his lines with affiliates of the organisation he is "
      "LEAVING are read; they were necessarily compiled before he left. His other lines that season (another "
      "organisation's clubs, or a club whose parent the club lists do not give) may date from after the move, "
      "so neither their numbers nor their existence may change the record. A to-date line is measured against "
      "the league's averages of the last completed season, because this season's averages were not known on "
      "the day. No to-date line is given in two cases: the club he left is not one of the thirty organisations, "
      "or the transaction file sends him back to that club before the season is over (his total with it then "
      "includes games after the move). The second is the one place the record-builder looks at a later row, "
      "and it can only take a line away.")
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
        if c.startswith("FULL RECORD") and ", a season line" not in c:
            continue
        v = cov.loc[st, c].dropna()
        rows.append([c, len(v), int(v.sum()), pct(int(v.sum()), len(v))])
    w(md(rows, ["", "Records it applies to", "Yes", "Share"]))
    w("")
    sts = [s for s in states if s.era == "stats" and s.resolved]
    src = pd.Series([f"{s.role_source or 'none'} / {s.position_source or 'none'}" for s in sts]).value_counts()
    w("Where role and position come from (role / position):")
    w("")
    w(md([[k, int(v), pct(v, len(sts))] for k, v in src.items()], ["Source", "Records", "Share"]))
    w("")
    w("\"lines\" = his own playing record before the date; \"fielding\" = games by position before the date "
      "(the source has them from 2005); \"primary position\" = MLB's person file, a whole-career label and the "
      "one documented exception to the no-future rule (\"a not-yet-debuted player's position\").")
    w("")
    due = [s for s in sts if s.current_due]
    unplaced = [(s.name, s.current.games, s.date.date()) for s in due
                if s.todate_ok and s.identity.mlbam is not None and P.unplaced_rows(s.identity.mlbam, s.season)]
    notes = pd.Series([("clean" + (", but short: he joined the club during the season" if s.todate_partial else "")
                        + (", no games with that club yet" if s.current is not None and s.current.games == 0 else ""))
                       if s.todate_ok else f"NOT GIVEN: {s.todate_note}" for s in due]).value_counts()
    w(f"**This season to date** is due for {len(due):,} in-season moves:")
    w("")
    w(md([[k, int(v), pct(v, len(due))] for k, v in notes.items()], ["Outcome", "Records", "Share"]))
    w("")
    w("A to-date line is withheld rather than guessed when it cannot be split cleanly. A clean line with no games "
      "means the source has no game of his that season with that organisation's clubs. Where a source hole "
      "touches that season the record carries the hole in `gaps`, and the empty line must not be read as "
      "\"did not play\".")
    w("")
    w(f"One known weakness of the rule, counted here with hindsight the record-builder does not use: "
      f"{len(unplaced)} of the {len(due):,} men also have a line that season with a club whose parent the club lists "
      f"do not give (co-op clubs, shared summer-league clubs). If those games came before the move, his to-date "
      f"line is short by them; for {sum(1 for x in unplaced if x[1] == 0)} of the {len(unplaced)} it is empty. "
      "The line is never wrong, only possibly incomplete: "
      + "; ".join(f"{nm} ({d})" for nm, _g, d in unplaced) + ".")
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
            if c.startswith("FULL RECORD") and c != full_col[e]:
                continue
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
        rows.append([label, int((m & made).sum()), pct(full[m & made].sum(), (m & made).sum()), int((m & ~made).sum()),
                     pct(full[m & ~made].sum(), (m & ~made).sum()), pct(ident[m & ~made].sum(), (m & ~made).sum())])
    for lo, hi, label in [(1990, 1999, "Nov 1990 to 1999"), (2000, 2009, "2000-09"), (2010, 2020, "2010-20")]:
        m = (year >= lo) & (year <= hi) & st
        rows.append([label, int((m & made).sum()), pct(full[m & made].sum(), (m & made).sum()), int((m & ~made).sum()),
                     pct(full[m & ~made].sum(), (m & ~made).sum()), pct(ident[m & ~made].sum(), (m & ~made).sum())])
    w(md(rows, ["Decisions", "Reached the majors", "of them, full record", "Never did", "of them, full record",
                "of them, identified"]))
    w("")
    w("### Put plainly")
    w("")
    w(f"- **Stats era: the gap is small.** {100 * gap['stats'][0]:.1f}% against {100 * gap['stats'][1]:.1f}% full "
      "records. What is left comes from a handful of names that could not be identified (only a never-made-it "
      "player can be unidentified, because an id is exact) and from men with no line on record. A card built "
      "from these records does not tell the two groups apart by its completeness.")
    w(f"- **Pedigree era: the gap is large and cannot be engineered away.** {100 * gap['pedigree'][0]:.1f}% against "
      f"{100 * gap['pedigree'][1]:.1f}%. The reason is in the sources, not in the code: MLB's files hold a full "
      "person record (position, bats, throws, birth date) for every man who reached the majors, but for a man "
      "who did not, and who played before the 1988 seasons the service holds, there is often only a draft-list "
      "stub (name and position) or nothing. If pedigree-era cards showed every field they have, a thin card "
      "would mean \"never made it\" almost every time.")
    w("- **A second leak was found in the labels themselves and closed.** MLB's person file gives the position "
      "of a man who reached the majors exactly (LF, CF, RF, DH) and of a man who did not often only as \"OF\" or "
      "\"IF\". Hitters on file who are professionals in the register:")
    w("")
    pl = position_labels()
    tot = pl.sum()
    keep = [k for k in ("OF", "IF", "LF", "CF", "RF", "DH", "X", "1B", "2B", "3B", "SS", "C") if k in pl.index]
    w(md([[k, f"{pct(pl.loc[k, 'reached'], tot['reached'])}", f"{pct(pl.loc[k, 'never'], tot['never'])}"] for k in keep],
         ["Label in the person file", f"of the {int(tot['reached']):,} who reached the majors",
          f"of the {int(tot['never']):,} who never did"]))
    w("")
    w("  So a position taken from the person file is shown only as C, IF or OF (`POS_GROUP`). A position taken "
      "from games actually played before the date (2005 on) is exact and is the same kind of fact for both groups.")
    nopos = {(e, m): sum(1 for s, mk in zip(states, made) if s.resolved and s.era == e and bool(mk) == m
                         and s.role == "hitter" and s.position is None)
             for e in ("stats", "pedigree") for m in (True, False)}
    w(f"  What is left of it: a man the person file calls a designated hitter (or a pitcher, when his lines say he "
      f"hit) has no group to be shown under, so he is a hitter with no position. Stats era: "
      f"{nopos[('stats', True)]} who reached the majors and {nopos[('stats', False)]} who did not. Pedigree era: "
      f"{nopos[('pedigree', True)]} and {nopos[('pedigree', False)]}.")
    w("- **What the next stage should do** (the owner's call where marked):")
    w("  1. Never put anything from `state.identity` on a card or into the rating: how a man was identified is "
      "itself the outcome.")
    w("  2. Show age in whole years (a few never-made-it players have only a birth year).")
    w("  3. Stats era: use the full record. The measured gap is above.")
    w("  4. Pedigree era (**owner's call**): either (a) keep trades with a minor leaguer before "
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
         "Before that a hitter's position comes from the person file and is shown only as C / IF / OF."],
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
         "A line with such a club is never part of a to-date line (it cannot be tied to the organisation he is "
         f"leaving), so the to-date line may be short: {len(unplaced)} in-season records, named in section 4. "
         "Completed seasons are not affected."],
        ["Season totals are per club, not per day",
         f"{int(sum(1 for s in due if 'returns him' in s.todate_note))} of {len(due):,} in-season moves cannot be "
         f"split cleanly (the man is traded back before the season ends); "
         f"{int(sum(1 for s in due if s.todate_partial))} are clean but short",
         "See section 4. A man the file sends back to the same club before that season is over gets no to-date "
         "line. A man who joined the club during the season gets a clean line marked `todate_partial`."],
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
         "The register is used first, MLB's file second; `age_source` says which."],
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

    # ---------------------------------------------------------- 9. draft check, judgement calls
    w("## 9. Other checks")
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
      "(lines, games by position, league totals, club lists, draft lists), that season's lines with any club "
      "other than the leaving organisation's deleted or overwritten with nonsense, and the register's later "
      "facts (last season, big-league seasons, a first season still ahead) scrambled. The records must come "
      "out identical. Identification is done before the wrecking and handed in: who a man is may be settled "
      "with later seasons (section 2); what was on record about him may not. The transaction file is left "
      "whole, because the one later row the builder may read (a return to the same club before the season "
      "ends) only ever removes a line.")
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
