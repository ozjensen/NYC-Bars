"""The famous-moves report: process grade next to what actually happened.

Run:  python -m pipeline.famous      -> reports/famous_moves.md (and prints it)

Which moves count as "famous" is an editorial pick: the list below names players and
a year, nothing else. Every fact printed (clubs, dates, who went where, ages, stats,
contract terms, results) is looked up in the data. A move the data cannot build is
listed as such rather than filled in from memory.
"""
from __future__ import annotations

import pandas as pd

from . import explain, fit, grade, market, moves, players, pool, realized, reveal, seasons, sources

OUT = sources.ROOT / "reports" / "famous_moves.md"

# (kind, calendar year of the move, player names).  Trades: any two players who moved in it.
FAMOUS = [
    ("trade", 1971, ["Nolan Ryan", "Jim Fregosi"]),
    ("trade", 1990, ["Jeff Bagwell", "Larry Andersen"]),
    ("trade", 1987, ["John Smoltz", "Doyle Alexander"]),
    ("trade", 2016, ["Aroldis Chapman", "Gleyber Torres"]),
    ("trade", 1971, ["Joe Morgan", "Lee May"]),
    ("trade", 1972, ["Steve Carlton", "Rick Wise"]),
    ("trade", 1976, ["Reggie Jackson", "Don Baylor"]),
    ("trade", 1977, ["Tom Seaver", "Pat Zachry"]),
    ("trade", 1982, ["Ryne Sandberg", "Larry Bowa"]),
    ("trade", 1983, ["Keith Hernandez", "Neil Allen"]),
    ("trade", 1988, ["Jay Buhner", "Ken Phelps"]),
    ("trade", 1989, ["Mark Langston", "Randy Johnson"]),
    ("trade", 1990, ["Roberto Alomar", "Fred McGriff"]),
    ("trade", 1991, ["Glenn Davis", "Curt Schilling"]),
    ("trade", 1992, ["Sammy Sosa", "George Bell"]),
    ("trade", 1993, ["Pedro Martinez", "Delino DeShields"]),
    ("trade", 1997, ["Mark McGwire", "T. J. Mathews"]),
    ("trade", 1997, ["Jason Varitek", "Heathcliff Slocumb"]),
    ("trade", 1998, ["Randy Johnson", "Freddy Garcia"]),
    ("trade", 2002, ["Bartolo Colon", "Cliff Lee"]),
    ("trade", 2004, ["Scott Kazmir", "Victor Zambrano"]),
    ("trade", 2007, ["Miguel Cabrera", "Dontrelle Willis"]),
    ("trade", 2007, ["Mark Teixeira", "Elvis Andrus"]),
    ("trade", 2012, ["James Shields", "Wil Myers"]),
    ("trade", 2014, ["Josh Donaldson", "Brett Lawrie"]),
    ("fa", 1992, ["Greg Maddux"]),
    ("fa", 2000, ["Mike Hampton"]),
    ("fa", 2006, ["Barry Zito"]),
    ("fa", 1992, ["Barry Bonds"]),
    ("fa", 1998, ["Kevin Brown"]),
    ("fa", 1998, ["Randy Johnson"]),
    ("fa", 2000, ["Alex Rodriguez"]),
    ("fa", 2001, ["Chan Ho Park"]),
    ("fa", 2001, ["Jason Giambi"]),
    ("fa", 2004, ["Carl Pavano"]),
    ("fa", 2004, ["Vladimir Guerrero"]),
    ("fa", 2011, ["Adrian Beltre"]),
    ("fa", 2012, ["Josh Hamilton"]),
    ("rule5", 1980, ["George Bell"]),
    ("rule5", 1999, ["Johan Santana"]),
    ("rule5", 2006, ["Josh Hamilton"]),
    ("rule5", 1985, ["Bobby Bonilla"]),
    ("rule5", 2005, ["Dan Uggla"]),
    ("rule5", 2006, ["Joakim Soria"]),
]


def find_pids(name: str) -> list:
    """Every player in the people table with this name."""
    p = sources.people()
    hits = p[p.name.str.lower() == name.lower()]
    if hits.empty:
        squash = lambda x: x.lower().replace(".", "").replace(" ", "").replace("'", "")
        hits = p[p.name.map(squash) == squash(name)]
    return list(hits.pid)


def find_pid(name: str, year: int) -> str | None:
    """If several players share the name: the one who played nearest `year`."""
    book = players.book()
    best, gap = None, 999
    for pid in find_pids(name):
        ys = book.years_played(pid) or [9999]
        g = min(abs(y - year) for y in ys)
        if g < gap:
            best, gap = pid, g
    return best


def find_trade(names: list, year: int):
    """The trade in `year` that includes a player of each name (names can be shared by several players)."""
    import itertools
    cands = [find_pids(n) for n in names]
    if any(not c for c in cands):
        return None, "player not found in the people table"
    for combo in itertools.product(*cands):
        found = moves.trade_by_players(list(combo), year)
        if found:
            return found[0], None
    return None, f"no trade with these players in {year}"


def _date(d: pd.Timestamp) -> str:
    return f"{d.day} {d.strftime('%b %Y')}"


def _asset_names(avs) -> str:
    out = []
    for av in avs:
        if av.kind == "mlb":
            out.append(f"{av.asset.name} ({av.state.age}, {av.state.pos})")
        elif av.kind == "minor":
            out.append(f"{av.asset.name} (minor leaguer)")
        else:
            out.append("a player to be named" + (f" ({av.asset.name})" if av.asset.name and av.asset.pid else ""))
    return ", ".join(out)


def _happened_trade(res: dict) -> str:
    got = sum(x["war_window"] for x in res["gets"])
    gave = sum(x["war_window"] for x in res["gives"])
    return f"got {got:.1f} WAR, gave up {gave:.1f}; {res['net']:+.1f} wins"


def build(consts: dict | None = None) -> list:
    """Resolve and grade every entry. Returns a list of dict blocks (see render())."""
    consts = consts or fit.load()
    book = players.book()
    fa = market.fa_deals()
    r5 = market.rule5_picks()
    blocks = []
    for kind, year, names in FAMOUS:
        label = " / ".join(names)
        if kind == "trade":
            tr, why = find_trade(names, year)
            if tr is None:
                blocks.append({"kind": kind, "title": label, "missing": why})
                continue
            if len(tr.teams) != 2:
                blocks.append({"kind": kind, "title": label, "missing": "more than two clubs: not graded"})
                continue
            rows = []
            pool.attach_identities(tr)          # grade v2: minor leaguers are identified once, as the pool does
            for side in tr.teams:
                g = grade.grade_trade(tr, side, consts)
                res = realized.trade_result(g, consts)
                happened = _happened_trade(res)
                if g.club.in_season:
                    fin = reveal.finish_line(side, g.club.season)
                    happened += f"; club {fin}" if fin else ""
                rows.append({"chair": explain.team_name(side, tr.date.year), "g": g, "res": res, "happened": happened})
            g0 = rows[0]["g"]
            title = (f"{_date(tr.date)}: {rows[0]['chair']} get {_asset_names(g0.gets)}; "
                     f"{rows[1]['chair']} get {_asset_names(g0.gives)}")
            notes = sorted(set(pool.trade_issues(tr, g0)) | (tr.flags & {"cash", "ptbnl", "other_consid"}))
            blocks.append({"kind": kind, "title": title, "rows": rows, "notes": notes})
        elif kind == "fa":
            pids = [find_pid(names[0], year)]
            if pids[0] is None:
                blocks.append({"kind": kind, "title": label, "missing": "player not found in the people table"})
                continue
            # the signing dated in `year`, or failing that the one before the next season
            d = fa[(fa.pid == pids[0]) & (fa.date.dt.year == year)]
            if d.empty:
                d = fa[(fa.pid == pids[0]) & (fa.season == year + 1)]
            if d.empty:
                blocks.append({"kind": kind, "title": label, "missing": f"no free-agent signing found in {year}"})
                continue
            d = d.sort_values("date", ascending=False)
            deal = d.iloc[0].to_dict()
            if not pd.notna(deal["aav"]):
                blocks.append({"kind": kind, "title": f"{label} to {explain.team_name(deal['team'], deal['season'])}",
                               "missing": "no salary data for this deal"})
                continue
            g = grade.grade_fa(deal, consts)
            res = realized.fa_result(g, consts)
            st = g.gets[0].state
            got = res["gets"][0]
            title = (f"{_date(deal['date'])}: {explain.team_name(deal['team'], deal['season'])} sign {book.name(deal['pid'])} "
                     f"({st.age}, {st.pos}): {deal['years']} years at ${deal['aav'] / 1e6:.1f}M a year (rebuilt)")
            rows = [{"chair": explain.team_name(deal["team"], deal["season"]), "g": g, "res": res,
                     "happened": f"{got['war_window']:.1f} WAR over the deal vs {g.extra['paid_wins'] * deal['years']:.1f} paid for; {res['net']:+.1f} wins"}]
            shaky = sorted(deal["tags"] & {"long_unverified", "split_at_pay_reset", "lower_bound", "midseason_grant",
                                           "late_grant", "club_control_risk"})
            blocks.append({"kind": kind, "title": title, "rows": rows, "notes": sorted(deal["tags"]),
                           "warn": ("The contract length here is a reconstruction the data cannot vouch for "
                                    "(see the contract note in the checkpoint report); if the length is wrong, so is the grade.")
                           if shaky else None})
        else:
            pids = [p for p in find_pids(names[0]) if ((r5.pid == p) & (r5.date.dt.year == year)).any()] or [None]
            d = r5[(r5.pid == pids[0]) & (r5.date.dt.year == year)]
            if d.empty:
                blocks.append({"kind": kind, "title": label, "missing": f"no Rule 5 pick found in {year}"})
                continue
            pick = pool.attach_pick_identity(d.iloc[0].to_dict())     # grade v2: the pick's identity
            g = grade.grade_rule5(pick, consts)
            res = realized.rule5_result(g, pick, consts)
            st = g.gets[0].state
            got = res["gets"][0]
            carried = explain.team_name(pick["team"], pick["date"].year + 1)
            via = "" if not pick["passed_on"] else f" (drafted by {explain.team_name(pick['drafted_by'], pick['date'].year + 1)} and moved the same day)"
            title = (f"{_date(pick['date'])}: {carried} take {book.name(pick['pid'])} ({st.age}, {st.pos}) "
                     f"from {explain.team_name(pick['from_team'], pick['date'].year)} in the Rule 5 draft{via}")
            happened = ("offered back" if pick["returned"] else
                        f"stuck; {got['war_window']:.1f} WAR over the next six seasons; {res['net']:+.1f} wins")
            blocks.append({"kind": kind, "title": title, "notes": sorted(pick["tags"]),
                           "rows": [{"chair": carried, "g": g, "res": res, "happened": happened}]})
    return blocks


def render(blocks: list) -> str:
    lines = ["# FLEECED: famous moves, process grade vs what happened", "",
             "Process grade = what the model says a sharp front office would have decided with only that day's "
             "information. Result = what the same players actually did over the same seasons, in the same units "
             "(wins of surplus to that club). The grade never sees the result.", "",
             "Every name, club, date and number below is looked up in the data; nothing is written from memory. "
             "Free-agent contract terms are rebuilt from salary records (see the contract notes in the checkpoint report).", ""]
    heads = {"trade": "Trades (graded from each club's chair)", "fa": "Free-agent signings", "rule5": "Rule 5 picks"}
    n = 0
    for kind in ("trade", "fa", "rule5"):
        lines += [f"## {heads[kind]}", ""]
        for b in [x for x in blocks if x["kind"] == kind]:
            n += 1
            if "missing" in b:
                lines += [f"**{n}. {b['title']}**: not graded ({b['missing']}).", ""]
                continue
            lines += [f"**{n}. {b['title']}**", ""]
            if b.get("notes"):
                lines += [f"_Data flags (why this would not be a daily question as is): {', '.join(b['notes'])}_", ""]
            if b.get("warn"):
                lines += [f"_Warning: {b['warn']}_", ""]
            lines += ["| In the chair | Process grade | What actually happened | Tag |", "|---|---|---|---|"]
            for r in b["rows"]:
                g, res = r["g"], r["res"]
                lines.append(f"| {r['chair']} | **{grade.VERDICTS[g.verdict]}** ({g.net:+.1f}) | {r['happened']} | "
                             f"{explain.tag(g.verdict, res['sign'])} |")
            lines.append("")
            for r in b["rows"]:
                lines.append(f"- {r['chair']}: {explain.one_line(r['g'])}")
            lines.append("")
    return "\n".join(lines)


def main() -> None:
    text = render(build())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(text)


if __name__ == "__main__":
    from pipeline import famous as _f
    _f.main()
