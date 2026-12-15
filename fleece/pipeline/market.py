"""Money: free-agent contracts rebuilt from the record, and the going rate for a win.

The transaction file has no contract terms. A free-agent deal is rebuilt as:
  length   seasons from the signing to the next time the file shows the player
           granted free agency (or released, or out of the majors)
  dollars  his listed salaries over those seasons (Lahman 1985-2016; the salary
           column in the Baseball-Reference file elsewhere)

Known weakness (research/contracts.md; measured again against published reports in
research/contract_check/, December 2026): if a player signed an extension before his
deal ran out, or a club picked up an option year, the two look like one longer
contract. Rebuilt lengths over five seasons are checked for a pay reset (see
_split_at_reset) and flagged. A rebuilt length of two to five seasons matched the
contract reported at signing only about seven times in ten, so the question pool
uses a multi-year signing only when a published report confirms it
(pool.length_issue). The going rate below still uses every rebuilt deal: the
dollars per season are right either way, and it is the dollars that set the rate.

The going rate for a win, each winter, is what clubs actually paid: total dollars
committed to that winter's free agents divided by their total projected WAR.
"""
from __future__ import annotations

import functools

import numpy as np
import pandas as pd

from . import control, players, projection, seasons, service, sources, standings

FIRST_FA_SEASON = 1977
MAX_LEN = 10
LONG = 5                  # rebuilt lengths above this get the pay-reset check
RESET_JUMP = 1.35         # a raise this big ...
RESET_AFTER = 3           # ... in year 4 or later, after two flat years, reads as a new contract
FLAT = 1.12


@functools.lru_cache(maxsize=None)
def _events() -> dict:
    """pid -> chronological list of (timestamp, type, from_team, to_team, tid)."""
    t = sources.transactions()
    t = t[t.pid.notna() & (t.month > 0)]
    keep = t[t.type.isin(["Fg", "F", "R", "T", "P", "W", "D", "Dr", "X", "C", "Z", "Hv", "Fo", "Fa", "Da"])]
    out: dict = {}
    for r in keep.itertuples(index=False):
        d = pd.Timestamp(year=r.year, month=r.month, day=max(r.day, 1))
        out.setdefault(r.pid, []).append((d, r.type, r.from_team, r.to_team, r.tid, r.day > 0, r.time))
    for v in out.values():
        v.sort(key=lambda e: (e[0], {"Fg": 0, "R": 0}.get(e[1], 1), str(e[6])))
    return out


def league_minimum() -> dict:
    """Season -> an estimate of the minimum salary: the 2nd percentile of listed salaries."""
    idx = control._salary_index()
    by: dict = {}
    for (pid, year), v in idx.items():
        by.setdefault(year, []).append(v)
    return {y: float(np.percentile(v, 2)) for y, v in by.items() if len(v) >= 100}


def _split_at_reset(sal: list) -> int | None:
    """Index (0-based season of the deal) where pay resets like a new contract, else None."""
    for i in range(RESET_AFTER, len(sal)):
        a, b, c = sal[i - 2], sal[i - 1], sal[i]
        if a and b and c and b <= a * FLAT and a <= b * FLAT and c >= b * RESET_JUMP:
            return i
    return None


@functools.lru_cache(maxsize=None)
def fa_deals() -> pd.DataFrame:
    """Every free-agent signing that followed a grant of free agency, with rebuilt terms.

    Columns: tid, pid, date, date_exact, team, from_team, season (first season covered),
    years, years_raw, end_how, aav, first_salary, n_salary, salary_share (AAV as a share of
    the club's listed payroll the season BEFORE, the figure known on signing day), resigned,
    tags (set of warnings), minimum.
    """
    book = players.book()
    ev = _events()
    sal = control._salary_index()
    mins = league_minimum()
    pay = {}
    s = sources.salaries()
    for (y, team), v in s.groupby(["year", "team"]).salary.sum().items():
        pay[(int(y), team)] = float(v)
    rows = []
    for pid, lst in ev.items():
        for i, (d, typ, frm, to, tid, exact, _) in enumerate(lst):
            if typ != "F" or not to or d < pd.Timestamp("1976-11-01"):
                continue
            prev = lst[i - 1] if i > 0 else None
            if prev is None or prev[1] != "Fg" or (d - prev[0]).days > 330:
                continue            # only signings that follow a grant of free agency
            sp = seasons.locate(d)
            first = sp.season
            flags = set()
            if sp.in_season:
                flags.add("in_season")
            if not exact:
                flags.add("bad_date")
            # the end: the next grant, release, retirement or new signing
            end_how, last, end_date = "none", None, None
            for (d2, t2, f2, to2, _, _, _) in lst[i + 1:]:
                if t2 in ("Fg", "R", "Z", "Hv", "F"):
                    end_date = d2
                    # a deal that ends on or after Opening Day covered that season
                    last = d2.year if d2 >= seasons.season_bounds().get(d2.year, (pd.Timestamp(year=d2.year, month=4, day=1),))[0] else d2.year - 1
                    end_how = {"Fg": "free agency", "R": "released", "F": "signed again"}.get(t2, "retired")
                    break
            played = [y for y in book.years_played(pid) if y >= first]
            if last is None:
                last = max(played) if played else first - 1
                end_how = "last season played"
            if end_how in ("released", "signed again") and played:
                # a release ends his time with the club, not the club's obligation: the deal
                # ran at least that long. Treat as a lower bound.
                flags.add("lower_bound")
            years_raw = int(last - first + 1)
            if years_raw < 1:
                flags.add("never_played")
                years_raw = 1
            series = [sal.get((pid, first + k)) for k in range(min(years_raw, MAX_LEN))]
            years = min(years_raw, MAX_LEN)
            if years > LONG:
                cut = _split_at_reset(series)
                if cut is not None:
                    years = cut
                    flags.add("split_at_pay_reset")
                else:
                    flags.add("long_unverified")
            known = [v for v in series[:years] if v]
            first_salary = series[0] if series else None
            if not known or not first_salary:
                flags.add("no_salary")
            aav = float(np.mean(known)) if known else np.nan
            minimum = mins.get(first)
            if first_salary and minimum and first_salary <= 1.15 * minimum:
                flags.add("near_minimum")
            if first not in book.years_played(pid):
                flags.add("not_in_majors_year1")
            if end_how == "free agency" and end_date is not None:
                opening, closing, _ = seasons.season_bounds().get(end_date.year, (None, None, None))
                if opening is not None and opening <= end_date <= closing:
                    flags.add("midseason_grant")          # let go during a season: length is a lower bound
                if years >= 2 and end_date.month in (11, 12) and (end_date.month, end_date.day) >= (11, 21):
                    flags.add("late_grant")               # a December grant is a non-tender, not a contract running out
            if years >= 2:
                # a "multi-year deal" for a cheap or short-service player is usually club control, not a contract
                if (first_salary and minimum and first_salary <= 2.5 * minimum) or \
                        service.before_season(pid, first) + years < service.FA_YEARS - service.TOL:
                    flags.add("club_control_risk")
            # share of payroll: only LAST season's payroll was known on signing day
            prev_code = to if (first - 1, to) in pay else standings.franchise_prev().get((first, to))
            total_pay = pay.get((first - 1, prev_code)) if prev_code else None
            if prev_code and (first - 1, prev_code) not in standings.payroll_ranks():
                total_pay = None      # that club's salary list is too thin to trust (standings.payroll_table)
            rows.append(dict(tid=int(tid), pid=pid, date=d, date_exact=exact, team=to, from_team=prev[2],
                             season=first, years=int(years), years_raw=int(years_raw), end_how=end_how, aav=aav,
                             first_salary=first_salary if first_salary else np.nan, n_salary=len(known),
                             salary_share=(aav / total_pay) if (total_pay and known) else np.nan,
                             resigned=(prev[2] == to), tags=frozenset(flags), minimum=minimum if minimum else np.nan))
    return pd.DataFrame(rows).sort_values(["date", "tid"]).reset_index(drop=True)


# ------------------------------------------------------------------ the going rate
def price_per_win(season: int, consts: dict) -> float:
    """Dollars per projected WAR for free agents signed going into `season`."""
    table = consts["market"]["price"]
    years = sorted(int(y) for y in table)
    y = min(max(season, years[0]), years[-1])
    return float(table[str(y)])


def salary_to_wins(dollars: float, season: int, consts: dict) -> float:
    return float(dollars) / price_per_win(season, consts)


def today_season(consts: dict) -> int:
    """The latest season whose signing winter is complete in the data: the yardstick for "today's money"."""
    return int(consts["market"]["today"])


def todays_money(wins: float, consts: dict) -> float:
    """Pay worth `wins` at some winter's going rate, restated at the latest full winter's going rate.
    This is baseball inflation, not consumer prices: what the same share of the market costs now."""
    return float(wins) * price_per_win(today_season(consts), consts)


def money_text(dollars: float) -> str:
    """'$14 million', '$6.3 million', '$600,000'."""
    if dollars >= 9.95e6:
        return f"${dollars / 1e6:.0f} million"
    if dollars >= 1e6:
        return f"${dollars / 1e6:.1f} million"
    return f"${round(dollars, -5):,.0f}" if dollars >= 1e5 else f"${dollars:,.0f}"


# ------------------------------------------------------------------ Rule 5 helpers (constants fitted in fit_market)
R5_AGE_MID, R5_AGE_LO, R5_AGE_HI = 24, 20, 30


def rule5_features(pick: dict, st) -> dict:
    """What is known about a Rule 5 pick on draft day: age, pedigree, any big-league time, pitcher or not."""
    ped = pick.get("pedigree") or {}
    had_time = bool(st.debuted and (sum(l.pa for l in st.past) + sum(l.ipouts for l in st.past)
                                    + (st.career_war != 0.0)) > 0)
    return {"age": float(min(max(st.age, R5_AGE_LO), R5_AGE_HI) - R5_AGE_MID),
            "first_round": 1.0 if (ped.get("how") == "draft" and ped.get("round") == 1) else 0.0,
            "mlb_time": 1.0 if had_time else 0.0,
            "pitcher": 1.0 if st.pos in ("P", "SP", "RP") else 0.0}


def _lin(coef: dict, x: dict) -> float:
    return float(coef["const"] + sum(coef[k] * x[k] for k in coef if k != "const"))


def rule5_values(pick: dict, st, consts: dict, neutral_age: bool = False) -> tuple:
    """(WAR this season if he sticks, WAR over seasons 2-6 if he sticks, chance he sticks)."""
    r5 = consts["rule5"]
    x = rule5_features(pick, st)
    if neutral_age:
        x = dict(x, age=0.0)
    y1 = _lin(r5["year1"], x)
    later = max(_lin(r5["later"], x), r5["later_floor"])
    stick = min(max(_lin(r5["stick"], x), 0.3), 0.97)
    return y1, later, stick


# ------------------------------------------------------------------ Rule 5 picks
@functools.lru_cache(maxsize=None)
def rule5_picks() -> pd.DataFrame:
    """Every major-league-phase Rule 5 pick in the file.

    Columns: tid, pid, date, drafted_by, from_team, team (the club that carried him:
    the drafting club, or the club it traded/sold him to the same day), passed_on (bool),
    returned (bool: offered back within a year), returned_on, pedigree (dict), tags.
    """
    t = sources.transactions()
    ev = _events()
    picks = t[(t.type == "D") & t.pid.notna() & (t.month > 0) & (t.day > 0)]
    amateur = t[t.type.isin(["Da", "Fa", "Fo", "Fb"]) & t.pid.notna()]
    first_sign: dict = {}
    for r in amateur.sort_values("date").itertuples(index=False):
        if r.pid in first_sign:
            continue
        signed = r.date2 if (r.type == "Da" and len(r.date2) == 8 and r.date2[4:6] != "00") else r.date
        try:
            sd = pd.Timestamp(year=int(signed[:4]), month=max(int(signed[4:6]), 1), day=max(int(signed[6:8]), 1))
        except Exception:
            sd = pd.Timestamp(year=r.year, month=6, day=1)
        first_sign[r.pid] = dict(how="draft" if r.type == "Da" else "amateur free agent",
                                 round=(int(r.draft_round) if str(r.draft_round).isdigit() else None),
                                 pick=(int(r.pick) if str(r.pick).isdigit() else None),
                                 phase=r.draft_type, signed=sd)
    rows = []
    for r in picks.itertuples(index=False):
        d = pd.Timestamp(year=r.year, month=r.month, day=r.day)
        tags = set()
        team, passed = r.to_team, False
        returned, returned_on = False, None
        for (d2, t2, f2, to2, _, _, _) in ev.get(r.pid, []):
            if d2 == d and t2 in ("T", "P") and f2 == r.to_team and to2:
                team, passed = to2, True
            if t2 == "Dr" and d < d2 <= d + pd.Timedelta(days=400):
                returned, returned_on = True, d2
        ped = first_sign.get(r.pid)
        if ped is None:
            tags.add("no_pedigree")
        rows.append(dict(tid=int(r.tid), pid=r.pid, date=d, drafted_by=r.to_team, from_team=r.from_team, team=team,
                         passed_on=passed, returned=returned, returned_on=returned_on, pedigree=ped,
                         tags=frozenset(tags)))
    return pd.DataFrame(rows).sort_values(["date", "tid"]).reset_index(drop=True)
