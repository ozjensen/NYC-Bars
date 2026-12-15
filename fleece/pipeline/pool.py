"""Grade every move in the data and decide which ones are fit to be game questions.

Run:  python -m pipeline.pool      -> data/derived/pool.pkl  (+ prints the counts, and refits the verdict bars)

A record per decision: the process grade (grade.py), the actual result (realized.py), and `ok` /
`why_not` saying whether it qualifies for the daily game.

Minor leaguers (grade v2). Each one in a trade or a Rule 5 pick is IDENTIFIED once, here, with
prospects.universe() (identity work may look at later seasons on purpose: it is how a bare name in the
transaction file is tied to a man). The Identity is stored on the move (Asset.identity, pick["identity"]);
the grade and everything after it call prospects.record(identity, ...) with the real decision date, so
nothing from identity or name reaches the rating or a card. The same pass stores two more identity-like
flags that read later rows of the transaction file: returned_later() and looks_reversed(). Cached in
data/derived/prospect_identity.pkl (the universe takes about half a minute).

Which trades are questions (grade v2):
  * it still has an established big leaguer in it (FRINGE), and the old size, contract, season and age rules;
  * at most ONE player to be named;
  * no minor leaguer before the minor-league record begins (prospects.STATS_ERA_START, 1 November 1990):
    back then a full record exists for nearly every minor leaguer who later reached the majors and for about
    a quarter of those who never did, so a card would give the outcome away;
  * from then on, every minor leaguer in it is identified with confirmation, his record is complete enough
    to show (record_gap(), one function, decision-day fields only), the file does not have his direction
    wrong, he was not traded back within the season, he had no earlier big-league time, and both clubs are
    major-league organisations;
  * no in-season decision of a season cut short by a stoppage that had not happened yet (found from the game
    logs: stoppages()).
The old rules "mostly minor leaguers" and "too many minor leaguers" are gone: with real records the veteran-
for-prospects deal is a fair question.
"""
from __future__ import annotations

import functools
import hashlib
import json
import pickle
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import control, fit, grade, market, moves, players, prospects, realized, seasons, sources

OUT = sources.DERIVED / "pool.pkl"
V1 = sources.DERIVED / "pool_v1.pkl"
IDENT = sources.DERIVED / "prospect_identity.pkl"
IDENT_VERSION = 1

TRADE_BLOCKERS = {"multi_team", "void", "cash", "other_consid", "ptbnl_open", "bad_date", "one_sided",
                  "no_players_one_way", "unmapped"}
MIN_TRADE_SCALE = 1.5          # wins of total value changing hands: below this nobody would care
MAX_ASSETS = 7
MAX_PTBNL = 1
# note: "did not play in year one" is deliberately NOT a blocker: that would be choosing questions by how
# they turned out
FA_BLOCKERS = {"no_salary", "never_played", "bad_date", "in_season", "lower_bound", "long_unverified",
               "split_at_pay_reset", "near_minimum", "midseason_grant", "late_grant", "club_control_risk"}
MIN_FA_PAID_WINS = 0.75        # paid like at least a three-quarter-win player
MIN_TRACK = 0.30               # at least this much big-league playing time (full seasons) in the last three

# Record checks (pass 5). These keep a decision out of the game because something PRINTED on its card could not be
# confirmed, not because of what the decision is. They are applied after everything else, and a decision that
# fails only these still counts when the verdict bars are fitted (Decision.bar_ok), so checking more contracts
# later brings questions back without moving anybody's grade.
WALK_UNCONFIRMED = "walk year rests on estimated service (no free agency that autumn on record)"
CONTROL_CONTRADICTED = "record contradicts the estimated seasons of control"
LENGTH_UNCHECKED = "multi-year contract length not checked against a published report"
LENGTH_DIFFERS = "published report gives a different contract length"
DOLLARS_DIFFER = "published report gives different contract dollars"
CHECK_REASONS = {WALK_UNCONFIRMED, CONTROL_CONTRADICTED, LENGTH_UNCHECKED, LENGTH_DIFFERS, DOLLARS_DIFFER}
DOLLARS_TOL = 0.15             # rebuilt total within 15% of the reported total (where a report gives one)
FA_CHECKED = Path(__file__).with_name("fa_checked.json")

PEDIGREE_ERA = "minor leaguer before the minor-league record begins"
STOPPED = "season cut short by a stoppage that had not happened yet"
MINOR_REASONS = (PEDIGREE_ERA, "minor leaguer not identified", "minor leaguer identified without confirmation",
                 "minor leaguer listed on the wrong side of the trade", "minor leaguer traded back within the season",
                 "minor leaguer had earlier big-league time", "minor leaguer's club is not a major-league organisation")
RECORD_PREFIX = "minor leaguer's record: "


@dataclass
class Decision:
    id: str
    kind: str                 # trade / fa / rule5
    date: pd.Timestamp
    team: str
    grade: grade.Grade
    result: dict
    ok: bool
    why_not: list = field(default_factory=list)
    source: object = None     # the Trade, or the deal / pick dict
    interest: float = 0.0     # used to order the pool: bigger, clearer decisions first
    bar_ok: bool = False      # fit to be a question apart from the record checks (CHECK_REASONS): fits the bars


def side_for(tid: int) -> int:
    """Which club the player is put in charge of: fixed per trade, effectively random."""
    return int(hashlib.sha256(f"side-{tid}".encode()).hexdigest(), 16) % 2


# A question should be about somebody. A trade qualifies as "established" when at least one man in it either
# had a 2-WAR season in the last three (a solid regular) or projects for 1.5 WAR in a full season.
MIN_RECENT_WAR = 2.0
MIN_HEADLINE_PROJ = 1.5
FRINGE = "no established player in the deal"


def substance(g) -> dict:
    """How much of a 'name' the best player in the decision is, from what was known on the day:
    his best season of the last three, his career, and his best projected full season."""
    from . import projection
    recent, career, proj = 0.0, 0.0, 0.0
    for v in g.gets + g.gives:
        st = v.state
        if st is None or not st.debuted:
            continue
        recent = max([recent] + [projection.war162(l) for l in st.past if l.played])
        career = max(career, st.career_war)
        if v.proj:
            left = max(1.0 - st.frac_played, 0.15) if st.in_season else 1.0
            proj = max([proj, v.proj[0] / left] + list(v.proj[1:]))
    return {"recent": float(recent), "career": float(career), "proj": float(proj)}


def interest_of(g) -> float:
    """Used to spread the big decisions evenly through the calendar: recent form plus a little for the career."""
    s = substance(g)
    return s["recent"] + s["career"] / 10.0 + s["proj"]


def _track(st) -> float:
    from . import projection
    return sum(projection.playing_time(l, st.kind) for l in st.past) + (
        projection.playing_time(st.current, st.kind) if st.current is not None else 0.0)


# ------------------------------------------------------------------ who the minor leaguers were (identity work)
def identities(refresh: bool = False) -> dict:
    """(kind, tid, name, from_team, to_team) -> {"identity", "returned_later", "reversed"} for every minor
    leaguer in a trade ("trade") and every Rule 5 pick ("rule 5"). Built from prospects.universe() and cached."""
    if IDENT.exists() and not refresh:
        with open(IDENT, "rb") as fh:
            got = pickle.load(fh)
        if got.get("version") == IDENT_VERSION:
            return got["rows"]
    u = prospects.universe()
    rows = {}
    for r in u.itertuples(index=False):
        kind, tid = r.why.rsplit(" ", 1)
        ident = prospects.Identity(r.name, None if pd.isna(r.mlbam) else int(r.mlbam), r.how, bool(r.confirmed),
                                   None if pd.isna(r.register_key) else r.register_key, r.note,
                                   int(r.n_candidates), bool(r.direction_suspect))
        pid = r.pid if isinstance(r.pid, str) and r.pid else None
        back = bool(prospects.returned_later(r.name, pid, pd.Timestamp(r.date), r.from_team)) if kind == "trade" else False
        rows[(kind, int(tid), r.name, r.from_team, r.to_team or "")] = {
            "identity": ident, "returned_later": back, "reversed": bool(r.reversed)}
    sources.DERIVED.mkdir(parents=True, exist_ok=True)
    with open(IDENT, "wb") as fh:
        pickle.dump({"version": IDENT_VERSION, "rows": rows}, fh)
    return rows


def attach_identities(tr, rows: dict | None = None) -> None:
    """Store each minor leaguer's Identity (and the two identity-like flags) on the trade's assets."""
    rows = identities() if rows is None else rows
    for a in tr.assets:
        if a.kind != "minor":
            continue
        got = rows.get(("trade", tr.tid, a.name, a.from_team, a.to_team or ""))
        if got is not None:
            a.identity, a.returned_later, a.reversed = got["identity"], got["returned_later"], got["reversed"]


def attach_pick_identity(pick: dict, rows: dict | None = None) -> dict:
    rows = identities() if rows is None else rows
    book = players.book()
    name = book.name(pick["pid"])
    got = rows.get(("rule 5", int(pick["tid"]), name, pick["from_team"], pick["team"] or ""))
    return dict(pick, identity=got["identity"] if got else None, name=name)


def record_gap(st) -> str:
    """'' when a minor leaguer's record is complete enough to show on a card; otherwise why not.
    THE one definition, from decision-day fields of the record only:
      complete   "season lines" (before 2005 an in-season record holds completed seasons only: complete,
                 the card says this season's games are not on dated record) or "has not played yet";
      not        any other record kind (first season under way, no line on record, pedigree era, no MLB id,
                 not identified); a this-season line marked todate_partial (it leaves out games before the
                 day for another club); no age; a hitter with no position where positions are on record."""
    if st is None:
        return "not identified"
    kind = st.record_kind
    if kind not in ("season lines", prospects.RECORD_KINDS[1]):
        return kind
    if st.todate_partial:
        return "this season's line leaves out games for another club"
    if st.age is None or st.age < 14:
        return "no age on record"
    if kind == "season lines" and st.role is None:
        return "no role on record"
    if kind == "season lines" and st.role == "hitter" and prospects.position_on_record(st.date) and st.position is None:
        return "no position on record"
    return ""


def _had_mlb_time(ident, date: pd.Timestamp) -> bool:
    """A 'minor leaguer' the register shows in the majors before this season (the transaction file named a
    veteran instead of giving his id). Identity work: the register's big-league seasons are a later fact."""
    if ident is None or not ident.register_key:
        return False
    reg = _register_first()
    first = reg.get(ident.register_key)
    return first is not None and first < seasons.locate(date).season


_REG_FIRST: dict = {}


def _register_first() -> dict:
    if not _REG_FIRST:
        r = prospects.register()
        _REG_FIRST.update({k: int(v) for k, v in zip(r.key, r.mlb_first) if not pd.isna(v)})
    return _REG_FIRST


def minor_issues(tr, av) -> list:
    """Every reason one minor leaguer keeps a trade out of the pool (empty = he can be shown)."""
    a = av.asset
    if tr.date < prospects.STATS_ERA_START:
        return [PEDIGREE_ERA]
    ident = a.identity
    if ident is None or not ident.resolved:
        return ["minor leaguer not identified"]
    why = []
    if not ident.confirmed:
        why.append("minor leaguer identified without confirmation")
    if ident.direction_suspect:
        why.append("minor leaguer listed on the wrong side of the trade")
    if a.returned_later:
        why.append("minor leaguer traded back within the season")
    if _had_mlb_time(ident, tr.date):
        why.append("minor leaguer had earlier big-league time")
    if prospects.org_id(a.from_team) is None or prospects.org_id(a.to_team) is None:
        why.append("minor leaguer's club is not a major-league organisation")
    gap = record_gap(av.prospect)
    if gap:
        why.append(RECORD_PREFIX + gap)
    return why


# ------------------------------------------------------------------ seasons cut short by a stoppage
STOP_SHORT = 0.97        # a season whose clubs played fewer than this share of 162 games
STOP_GAP_DAYS = 14       # a break in play longer than this inside a season (the All-Star break is 3-4 days)
STOP_EARLY_DAYS = 14     # a season that ended more than this many days before the usual last day


def stoppages() -> dict:
    """season -> what the game logs show about a season that was cut short, and the dates in-season decisions
    are kept out between (inclusive start, exclusive end). Seasons that BEGAN late with the shorter schedule
    already known (no break in play after Opening Day, a normal last day) are listed with keep_out None."""
    g = sources.games()
    b = seasons.season_bounds()
    rows = {}
    usual_start = np.median([b[y][0].dayofyear for y in b])
    usual_end = np.median([b[y][1].dayofyear for y in b])
    for year, grp in g.groupby("year"):
        y = int(year)
        start, end, per_club = b[y]
        if per_club >= STOP_SHORT * 162:
            continue
        days = np.sort(grp.date.unique())
        gaps = np.diff(days).astype("timedelta64[D]").astype(int)
        i = int(np.argmax(gaps)) if len(gaps) else 0
        gap = (pd.Timestamp(days[i]), pd.Timestamp(days[i + 1]), int(gaps[i])) if len(gaps) and gaps[i] > STOP_GAP_DAYS else None
        early = end.dayofyear < usual_end - STOP_EARLY_DAYS
        late_start = start.dayofyear > usual_start + 7
        usual_last = pd.Timestamp(year=y, month=1, day=1) + pd.Timedelta(days=int(usual_end) - 1)
        if gap is not None:
            how, keep_out = "stopped and resumed", (start, gap[1])
        elif early:
            how, keep_out = "stopped and never resumed", (start, usual_last + pd.Timedelta(days=1))
        else:
            how, keep_out = ("began late, shorter schedule known from Opening Day" if late_start else "short"), None
        rows[y] = {"games_per_club": int(per_club), "first_game": start, "last_game": end, "longest_break": gap,
                   "usual_last_day": usual_last, "how": how, "keep_out": keep_out}
    return rows


def stopped_on(date: pd.Timestamp, stops: dict | None = None) -> bool:
    stops = stoppages() if stops is None else stops
    s = stops.get(date.year)
    return bool(s and s["keep_out"] and s["keep_out"][0] <= date < s["keep_out"][1])


# ------------------------------------------------------------------ record checks
def _grant_window(d: pd.Timestamp) -> str:
    """When in the year a grant of free agency fell: 'autumn' (the end-of-season class), 'late' (21 November to
    January: a player let go unsigned, i.e. non-tendered) or 'midyear'. Same split as market.fa_deals()."""
    md = (d.month, d.day)
    if (10, 1) <= md <= (11, 20):
        return "autumn"
    return "late" if md >= (11, 21) or md <= (1, 31) else "midyear"


def control_line_issue(v, date: pd.Timestamp) -> str:
    """'' when the file's record of free-agency grants is consistent with a control line that rests on ESTIMATED
    service time (no source lists service time; research/control.md puts the estimate a season out for a quarter
    to a third of players near a boundary). Otherwise why the trade is kept out:

      * the card would say his club control ends after this season, and the record does not show him granted
        free agency that autumn (the same rule a veteran's contract already has to meet);
      * the card would say he has one more season, and the record shows him a free agent this very autumn;
      * he was let go unsigned in December at or after the season the card calls his last: a club can only
        do that to a player still under its control, so he had less service than estimated.

    Like a veteran's contract end, this reads a later row of the file to check a fact of the day. It never
    changes a card or a grade; it only decides whether the trade is used."""
    c = v.ctrl
    if c is None or c.basis not in ("pre_arb", "arb"):
        return ""
    last = v.state.season + c.seasons_after                       # the last season the card says he is controlled
    nxt = next(((x, t) for x, t in control._fa_grants().get(v.asset.pid, []) if x > date), None)
    if nxt is None:
        return WALK_UNCONFIRMED if c.seasons_after == 0 else ""
    x, typ = nxt
    after = x.year if x.month >= 4 else x.year - 1                # the season the grant followed
    win = _grant_window(x)
    if typ == "Fg" and win == "late" and after >= last:
        return CONTROL_CONTRADICTED
    if c.seasons_after == 0:
        return "" if (typ == "Fg" and win == "autumn" and after == last) else WALK_UNCONFIRMED
    if c.seasons_after == 1 and typ == "Fg" and win == "autumn" and after < last:
        return CONTROL_CONTRADICTED
    return ""


@functools.lru_cache(maxsize=None)
def fa_checked() -> dict:
    """Multi-year signings looked up in published reports: "tid:pid" -> the entry ({"years": guaranteed years
    reported, "total_musd": guaranteed dollars reported or null, "confidence": high / medium / low, "sources":
    [...]}; built by research/contract_check/build_checked.py). The file is a FILTER: nothing in it is ever
    shown. The record cannot tell a contract from a contract plus an exercised option year or a later
    extension (a rebuilt two-to-five-year length matched the report 39 times in 56), so a multi-year signing
    is a question only when a report gives the same number of guaranteed years and, where it gives dollars,
    about the same dollars."""
    if not FA_CHECKED.exists():
        return {}
    with open(FA_CHECKED) as fh:
        return dict(json.load(fh).get("deals", {}))


def length_issue(deal: dict) -> str:
    """'' for a one-year signing, or a multi-year one whose rebuilt terms a published report confirms."""
    years = int(deal["years"])
    if years < 2:
        return ""
    chk = fa_checked().get(f"{deal['tid']}:{deal['pid']}")
    if chk is None or chk.get("years") is None or chk.get("confidence") not in ("high", "medium"):
        return LENGTH_UNCHECKED
    if int(chk["years"]) != years:
        return LENGTH_DIFFERS
    total = chk.get("total_musd")
    if total and abs(deal["aav"] * years / 1e6 / float(total) - 1.0) > DOLLARS_TOL:
        return DOLLARS_DIFFER
    return ""


def core(why: list) -> list:
    """The reasons that are about the decision itself (everything but the record checks)."""
    return [w for w in why if w not in CHECK_REASONS]


# ------------------------------------------------------------------ trades
def trade_issues(tr, g, stops: dict | None = None) -> list:
    """Every reason this trade, from this chair, is NOT fit to be a game question (empty = fit)."""
    why = sorted(tr.flags & TRADE_BLOCKERS)
    vals = g.gets + g.gives
    mlb = [v for v in vals if v.kind == "mlb"]
    minors = [v for v in vals if v.kind == "minor"]
    pids = [v.asset.pid for v in vals if v.asset.pid]
    if len(pids) != len(set(pids)):
        why.append("same player on both sides")       # sent over, then sent back as the player to be named
    if not g.gets or not g.gives:
        why.append("one club gave nothing")
    if g.scale < MIN_TRADE_SCALE:
        why.append("too small")
    if len(vals) > MAX_ASSETS:
        why.append("too many players")
    if any(v.state.age < 17 or v.state.age > 48 for v in mlb):
        why.append("age unknown")
    if g.club.odd_season:
        why.append("odd season (standings not comparable)")
    if stopped_on(tr.date, stops):
        why.append(STOPPED)
    if any(v.state.in_season and not v.state.todate_ok for v in mlb):
        why.append("this-season stats cannot be split at the trade date")
    if any(v.ctrl.basis == "contract" and v.ctrl.seasons_after >= 2 for v in mlb):
        # the end of a veteran's contract is read from his next free agency; when that says two
        # or more seasons away it is wrong (a later extension) 20-40% of the time
        why.append("veteran contract length uncertain")
    if any(v.ctrl.basis in ("contract", "rental") and v.ctrl.end_evidence in ("next release", "last season played", "none")
           for v in mlb):
        # a contract's end is only known when the record shows a normal grant of free agency. A release or
        # the end of his career is how things TURNED OUT, not what the contract said on the day
        why.append("veteran contract end not on record")
    if sum(1 for v in vals if v.kind == "ptbnl") > MAX_PTBNL:
        why.append("several players to be named")
    for v in minors:
        for w in minor_issues(tr, v):
            if w not in why:
                why.append(w)
    sub = substance(g)
    if sub["recent"] < MIN_RECENT_WAR and sub["proj"] < MIN_HEADLINE_PROJ:
        why.append(FRINGE)
    for v in mlb:                                     # record checks last (see CHECK_REASONS)
        w = control_line_issue(v, tr.date)
        if w and w not in why:
            why.append(w)
    return why


def build_trades(consts: dict, both_sides: bool = False, verbose: bool = False) -> list:
    out = []
    rows = identities()
    stops = stoppages()
    trades = moves.trades()
    for i, tr in enumerate(trades):
        if verbose and i % 500 == 0:
            print(f"  trades {i}/{len(trades)}", flush=True)
        if len(tr.teams) != 2:
            continue
        attach_identities(tr, rows)
        sides = tr.teams if both_sides else (tr.teams[side_for(tr.tid)],)
        for side in sides:
            try:
                g = grade.grade_trade(tr, side, consts, need=False)
            except Exception as exc:            # missing ages etc.
                out.append(Decision(f"T{tr.tid}-{side}", "trade", tr.date, side, None, None, False,
                                    [f"ungradable: {type(exc).__name__}"], tr))
                continue
            why = trade_issues(tr, g, stops)
            if not core(why):
                g = grade.grade_trade(tr, side, consts, need=True)       # a question: draw the depth chart
            res = realized.trade_result(g, consts)
            out.append(Decision(f"T{tr.tid}-{side}", "trade", tr.date, side, g, res, not why, why, tr,
                                interest=interest_of(g), bar_ok=not core(why)))
    return out


# ------------------------------------------------------------------ signings and Rule 5
def build_fa(consts: dict) -> list:
    book = players.book()
    deals = market.fa_deals()
    deals = deals[(deals.date.dt.year >= sources.FIRST_YEAR) & (deals.date.dt.year <= sources.LAST_YEAR)]
    out = []
    for r in deals.itertuples(index=False):
        deal = r._asdict()
        why = sorted(deal["tags"] & FA_BLOCKERS)
        if not np.isfinite(deal["aav"]) or str(deal["season"]) not in consts["market"]["price"]:
            if "no_salary" not in why:
                why.append("no price for that winter")
            out.append(Decision(f"F{deal['tid']}", "fa", deal["date"], deal["team"], None, None, False, why, deal))
            continue
        st = book.state(deal["pid"], deal["date"], None, deal["team"])
        if not st.debuted:
            out.append(Decision(f"F{deal['tid']}", "fa", deal["date"], deal["team"], None, None, False,
                                why + ["no big-league record"], deal))
            continue
        g = grade.grade_fa(deal, consts, need=False)
        if deal["end_how"] != "free agency":
            # the length is only solid when the deal ran out in a normal grant of free agency; "he never
            # played again" is an outcome, and reading the length from it would both leak and mislead
            why.append("contract end not on record")
        if g.extra["paid_wins"] < MIN_FA_PAID_WINS:
            why.append("too small")
        if _track(st) < MIN_TRACK:
            why.append("thin track record")
        if not np.isfinite(deal["salary_share"]):
            why.append("no club payroll")
        if st.age < 17 or st.age > 48:
            why.append("age unknown")
        fit_apart_from_checks = not why
        if fit_apart_from_checks:
            g = grade.grade_fa(deal, consts, need=True)
        w = length_issue(deal)                            # record check last (see CHECK_REASONS)
        if w:
            why.append(w)
        res = realized.fa_result(g, consts)
        out.append(Decision(f"F{deal['tid']}", "fa", deal["date"], deal["team"], g, res, not why, why, deal,
                            interest=interest_of(g), bar_ok=fit_apart_from_checks))
    return out


def build_rule5(consts: dict) -> list:
    picks = market.rule5_picks()
    picks = picks[(picks.date.dt.year >= sources.FIRST_YEAR) & (picks.date.dt.year <= sources.LAST_YEAR)]
    rows = identities()
    out = []
    for r in picks.itertuples(index=False):
        pick = attach_pick_identity(r._asdict(), rows)
        why = sorted(pick["tags"])
        try:
            g = grade.grade_rule5(pick, consts)
        except Exception as exc:
            out.append(Decision(f"D{pick['tid']}", "rule5", pick["date"], pick["team"], None, None, False,
                                [f"ungradable: {type(exc).__name__}"], pick))
            continue
        st = g.gets[0].state
        if st.age < 17 or st.age > 40:
            why.append("age unknown")
        res = realized.rule5_result(g, pick, consts)
        out.append(Decision(f"D{pick['tid']}", "rule5", pick["date"], pick["team"], g, res, not why, why, pick,
                            interest=interest_of(g), bar_ok=not why))
    return out


def unique_ids(pool: list) -> list:
    """Decision.id must be unique. Five free-agent transaction ids occur twice in the file for different deals:
    the first keeps its id, the second (in pool order, which is the file's date order) gets '-2', and so on."""
    seen = Counter()
    for d in pool:
        seen[d.id] += 1
        if seen[d.id] > 1:
            d.id = f"{d.id}-{seen[d.id]}"
    ids = [d.id for d in pool]
    assert len(ids) == len(set(ids)), "decision ids are not unique"
    return pool


def build(consts: dict | None = None, verbose: bool = False) -> list:
    consts = consts or fit.load()
    return unique_ids(build_trades(consts, verbose=verbose) + build_fa(consts) + build_rule5(consts))


def restamp(pool: list, consts: dict) -> None:
    """Recompute every verdict, what-if verdict, hinge, key input and chip set from the stored nets with the
    bars in `consts` (after the bars are refitted). Nothing else in a grade depends on the bars."""
    for d in pool:
        g = d.grade
        if g is None:
            continue
        size = g.extra["spread"] if g.kind == "trade" else g.scale
        g.verdict = grade.verdict_from(g.net, size, consts, g.kind)
        g.what_if = {f: grade.verdict_from(g.net - dv, size, consts, g.kind) for f, dv in g.deltas.items()}
        g.hinges = [f for f, _ in sorted(g.deltas.items(), key=lambda kv: -abs(kv[1])) if g.what_if[f] != g.verdict]
        # the key input is chosen by how far it moves the verdict, so it and the chips follow the bars too
        factors = {"trade": grade.TRADE_FACTORS, "fa": grade.FA_FACTORS, "rule5": grade.R5_FACTORS}[g.kind]
        g.key = grade.key_factors(g.deltas, g.verdict, g.what_if)
        g.chips = grade.pick_chips(g.deltas, g.key, factors, seed=int(g.extra.get("tid", 0) or 0))


def load(path=OUT) -> list:
    with open(path, "rb") as fh:
        return pickle.load(fh)


def summary(pool: list) -> pd.DataFrame:
    rows = []
    for d in pool:
        rows.append(dict(kind=d.kind, ok=d.ok, graded=d.grade is not None,
                         verdict=d.grade.verdict if d.grade is not None else None,
                         why="; ".join(d.why_not)))
    return pd.DataFrame(rows)


def why_counts(pool: list, kind: str = "trade") -> Counter:
    c = Counter()
    for d in pool:
        if d.kind == kind:
            for w in d.why_not:
                c[w.split(":")[0] + (":" + w.split(":")[1] if w.startswith(RECORD_PREFIX) else "")] += 1
    return c


SELECTION_ALARM = 3.0     # percentage points: a bigger gap between made-it and never-made-it is flagged


def selection(pool: list) -> pd.DataFrame:
    """Does the rule that lets a minor leaguer onto a card depend on how his career turned out? For every minor
    leaguer in a two-club trade from the start of the record on, by five-year period: the share whose
    minor_issues() is empty ("shown") and the share with a complete record (record_gap() empty), for those who
    later reached the majors and for those who never did. Reaching the majors is an OUTCOME: it is read here
    only to check the rule, never by the rule (realized.career_pid)."""
    rows = []
    for d in pool:
        if d.kind != "trade" or d.grade is None or d.date < prospects.STATS_ERA_START:
            continue
        for v in d.grade.gets + d.grade.gives:
            if v.kind != "minor":
                continue
            ident = v.asset.identity
            if ident is not None and ident.resolved and _had_mlb_time(ident, d.date):
                continue                                  # a misfiled veteran, not a minor leaguer
            y = d.date.year if d.date.month >= 3 else d.date.year - 1
            rows.append(dict(period=f"{y - (y - 1990) % 5}-{y - (y - 1990) % 5 + 4}",
                             arrived=realized.career_pid(v.asset) is not None,
                             shown=not minor_issues(d.source, v), complete=record_gap(v.prospect) == ""))
    df = pd.DataFrame(rows)
    out = []
    for per, grp in list(df.groupby("period")) + [("all", df)]:
        made, never = grp[grp.arrived], grp[~grp.arrived]
        r = dict(period=per, n_made=len(made), n_never=len(never),
                 shown_made=100 * made.shown.mean(), shown_never=100 * never.shown.mean(),
                 complete_made=100 * made.complete.mean(), complete_never=100 * never.complete.mean())
        r["gap_shown"] = r["shown_made"] - r["shown_never"]
        r["gap_complete"] = r["complete_made"] - r["complete_never"]
        r["alarm"] = max(abs(r["gap_shown"]), abs(r["gap_complete"])) > SELECTION_ALARM
        out.append(r)
    return pd.DataFrame(out)


def print_selection(pool: list) -> pd.DataFrame:
    sel = selection(pool)
    print("minor leaguers in trades since the record begins: share SHOWN (and share with a COMPLETE record),\n"
          "for those who later reached the majors vs those who never did")
    for r in sel.itertuples(index=False):
        flag = "   <<<<<< GAP OVER 3 POINTS: the rule may hint at the outcome" if r.alarm else ""
        print(f"  {r.period:>9}: made it {r.shown_made:5.1f}% shown ({r.complete_made:5.1f}% complete) of {r.n_made:4d}; "
              f"never {r.shown_never:5.1f}% ({r.complete_never:5.1f}%) of {r.n_never:4d}; "
              f"gap {r.gap_shown:+5.1f} ({r.gap_complete:+5.1f}){flag}")
    return sel


def print_report(pool: list, consts: dict) -> None:
    print_selection(pool)
    s = summary(pool)
    print(s.groupby("kind").agg(all=("ok", "size"), graded=("graded", "sum"), qualify=("ok", "sum")))
    for kind in ("trade", "fa", "rule5"):
        x = s[(s.kind == kind) & s.ok]
        print(kind, "verdicts among qualifiers:", x.verdict.value_counts().sort_index().to_dict())
    if V1.exists():
        old = load(V1)
        for kind in ("trade", "fa", "rule5"):
            print(f"{kind}: qualified before (v1) {sum(1 for d in old if d.kind == kind and d.ok)}, "
                  f"after {sum(1 for d in pool if d.kind == kind and d.ok)}")
    print("trades: why the rest are out (a trade can have several reasons)")
    for w, n in why_counts(pool).most_common():
        print(f"  {n:6d}  {w}")
    stops = stoppages()
    print("seasons cut short (from the game logs):")
    for y, s_ in sorted(stops.items()):
        gap = s_["longest_break"]
        print(f"  {y}: {s_['games_per_club']} games a club, first game {s_['first_game'].date()}, last "
              f"{s_['last_game'].date()}, usual last day {s_['usual_last_day'].date()}, longest break "
              f"{(str(gap[0].date()) + ' to ' + str(gap[1].date()) + f' ({gap[2]} days)') if gap else 'none over 14 days'}"
              f" -> {s_['how']}; kept out: "
              f"{(str(s_['keep_out'][0].date()) + ' to ' + str((s_['keep_out'][1] - pd.Timedelta(days=1)).date())) if s_['keep_out'] else 'nothing'}")


def main() -> None:
    import time
    t0 = time.time()
    consts = fit.load()
    pool = build(consts, verbose=True)
    print(f"built in {time.time() - t0:.0f} s; refitting the verdict bars ...")
    consts = fit.save(fit.fit_verdict_bars(pool, consts))
    restamp(pool, consts)
    sources.DERIVED.mkdir(parents=True, exist_ok=True)
    with open(OUT, "wb") as fh:
        pickle.dump(pool, fh)
    print_report(pool, consts)
    print(f"python -m pipeline.pool: {time.time() - t0:.0f} s in all")


if __name__ == "__main__":
    # run through the package so pickled records are pipeline.pool.Decision, not __main__.Decision
    from pipeline import pool as _pool
    _pool.main()
