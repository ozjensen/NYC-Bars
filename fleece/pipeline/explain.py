"""Plain-English wording for a grade: the situation line, the reasons, a one-line summary.

Everything said here is computed from the Grade (which only knows the decision day)
or, for the "what happened" half, from the result record. No sentence is hand-written
about any particular move.
"""
from __future__ import annotations

import functools

from . import grade, sources

VERDICTS = grade.VERDICTS
TAGS = {(True, 1): "good call that worked", (True, -1): "good call, bad beat",
        (False, 1): "bad call that got away with it", (False, -1): "bad call that burned",
        (True, 0): "good call, roughly a wash", (False, 0): "bad call, roughly a wash"}


# ------------------------------------------------------------------ names
@functools.lru_cache(maxsize=None)
def _team_names() -> dict:
    t = sources.teams()
    return {(int(r.year), r.team): r.name for r in t.itertuples(index=False)}


def team_name(code: str, year: int) -> str:
    names = _team_names()
    for y in (year, year - 1, year + 1, year - 2, year + 2):
        if (y, code) in names:
            return names[(y, code)]
    return code


def ordinal(n: int) -> str:
    n = int(n)
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th') }"


def games(x: float) -> str:
    x = abs(float(x))
    whole, half = int(x), (x - int(x)) >= 0.5
    if whole == 0 and half:
        return "half a game"
    s = f"{whole}{'½' if half else ''}"
    return f"{s} game{'s' if (whole != 1 or half) else ''}"


# ------------------------------------------------------------------ my club's situation (shown before the answer)
def situation(club) -> str:
    """The standings line on the card. No club name, no year."""
    if club.in_season and club.sit is not None:
        s = club.sit
        place = f"{ordinal(s.div_place)} of {s.div_size} in the division"
        if s.div_place == 1:
            gap = "tied for first" if s.div_margin <= 0 else f"{games(s.div_margin)} up"
        else:
            gap = f"{games(s.div_margin)} back"
        wc = ""
        if s.wc_margin is not None and s.div_place != 1:
            wc = (f"; {games(s.wc_margin)} out of a wild card" if s.wc_margin < 0
                  else "; holding a wild card" if s.wc_margin == 0 else f"; {games(s.wc_margin)} clear for a wild card")
        return f"{s.w}-{s.l}, {place}, {gap}{wc}. {s.games_left} games left."
    last = club.last
    if last is None:
        return "A new club: no last season to go on."
    finish = f"{ordinal(last['rank'])} of {last['div_size']}"
    known = last.get("october_known", True)      # False while that October is still being played
    extra = (" and won the World Series" if (last["title"] and known) else " and won the pennant" if (last["pennant"] and known)
             else " and made the postseason" if last["playoffs"] else "")
    return f"Last season: {last['w']}-{last['l']}, {finish} in the division{extra}."


def payroll_line(club) -> str | None:
    if club.payroll is None:
        return None
    rank, n, _dollars, _year = club.payroll
    return f"Payroll rank: {ordinal(rank)} of {n}"


def odds_phrase(club) -> str:
    p = club.odds_now
    m = club.multiplier(0)
    when = "this season" if club.in_season else "next season"
    if p < 0.03:
        odds = "under 3%"
    elif p > 0.97:
        odds = "over 97%"
    else:
        odds = f"about {round(p * 100):d}%"
    if m >= 1.25:
        tone = f"so each win {when} was worth about {m:.1f} times a normal win"
    elif m <= 0.8:
        tone = f"so a win {when} was worth only about {m:.1f} of a normal win"
    else:
        tone = f"so a win {when} was worth about what it is to an average club"
    return f"playoff odds {when} were {odds}, {tone}"


# ------------------------------------------------------------------ pieces
def _war(av) -> float:
    return float(sum(av.proj)) if av.proj else 0.0


def _n(av) -> int:
    return len(av.proj)


def describe_asset(av, named: bool = True) -> str:
    """'29-year-old SS (projected 12.3 WAR over 6 seasons)' or 'a minor leaguer'."""
    who = av.asset.name if named else ""
    if av.kind == "minor":
        return f"{who + ', ' if named else ''}a minor leaguer".strip()
    if av.kind == "ptbnl":
        return f"a player to be named{' (' + who + ')' if named and who and who != 'PTBNL' else ''}"
    st = av.state
    n = _n(av)
    span = "the rest of the season" if (n == 1 and st.in_season) else f"{n} season{'s' if n != 1 else ''}"
    body = f"{st.age}-year-old {st.pos}, projected {_war(av):.1f} WAR over {span}"
    return f"{who} ({body})" if named else body


def _avg_age(avs) -> float | None:
    ages = [(av.state.age, max(abs(av.value), 0.1)) for av in avs if av.kind == "mlb"]
    if not ages:
        return None
    return sum(a * w for a, w in ages) / sum(w for _, w in ages)


def factor_sentence(g: grade.Grade, f: str) -> str:
    """One sentence on how factor `f` moved this decision. Positive delta = pushed toward yes."""
    d = g.deltas.get(f, 0.0)
    toward = "toward yes" if d > 0 else "toward no"
    size = f"{abs(d):.1f} win{'s' if abs(round(d, 1)) != 1.0 else ''}"
    if f == "race":
        return f"Your place in the race: {odds_phrase(g.club)}. That moved the answer {size} {toward}."
    if f == "talent":
        return (f"The talent changing hands: with every player in the deal made an ordinary one of his kind, the "
                f"answer would move {size} {'toward no' if d > 0 else 'toward yes'}.")
    if f == "need":
        return (f"Your roster: measured against a typical club's needs, where these players would fit on your depth "
                f"chart moved the answer {size} {toward}.")
    if f == "money":
        return (f"The money: if nobody in the deal cost anything, the answer would move {size} "
                f"{'toward no' if d > 0 else 'toward yes'}.")
    if f == "age":
        if g.kind == "trade":
            a_in, a_out = _avg_age(g.gets), _avg_age(g.gives)
            if a_in is not None and a_out is not None:
                return (f"Age: you were getting players around {a_in:.0f} and giving up players around {a_out:.0f}. "
                        f"Aging curves moved the answer {size} {toward}.")
            return f"Age: where these players sat on the aging curve moved the answer {size} {toward}."
        st = g.gets[0].state
        return f"His age: at {st.age}, the aging curve moved the answer {size} {toward}."
    if f == "control":
        yrs_in = sum(_n(av) for av in g.gets if av.kind == "mlb")
        yrs_out = sum(_n(av) for av in g.gives if av.kind == "mlb")
        aside = " (minor leaguers aside)" if any(av.kind != "mlb" for av in list(g.gets) + list(g.gives)) else ""
        return (f"Years of control: the big-leaguers you were getting came with {_count(yrs_in, 'season')} of club "
                f"control in all, the ones you were giving up with {yrs_out}{aside}. Measured against every player "
                f"coming with the same {grade.NEUTRAL_CONTROL + 1} seasons, that moved the answer {size} {toward}.")
    if f == "length":
        return (f"Contract length: {g.extra['years']} year{'s' if g.extra['years'] != 1 else ''}. Compared with a one-year "
                f"deal at the same salary, the extra years moved the answer {size} {toward}.")
    if f == "risk":
        if g.kind == "rule5":
            return (f"Risk: about {round(g.extra['stick'] * 100)}% of picks like him stay the whole season. "
                    f"If he were certain to stick, the answer would move {size} {'toward no' if d > 0 else 'toward yes'}.")
        return (f"Risk: the projection discounts thin or uneven track records. Taking every stat line at face value "
                f"would move the answer {size} {'toward no' if d > 0 else 'toward yes'}.")
    if f == "roster":
        return (f"The roster spot: carrying him all season costs about {g.extra['roster_cost']:.1f} wins of bench "
                f"production at your club's win value.")
    if f == "price":
        if g.kind == "fa":
            return (f"The price: paid like a {g.extra['paid_wins']:.1f}-win player. In a vacuum (one year, no aging, "
                    f"an average club, his record at face value) that salary against that player comes to {d:+.1f} wins.")
        return ""
    return ""


def reasons(g: grade.Grade, n: int = 3) -> list:
    """The two or three biggest factors, biggest first, as sentences."""
    ranked = sorted(g.deltas.items(), key=lambda kv: -abs(kv[1]))
    out = []
    for f, d in ranked:
        if len(out) >= n or (out and abs(d) < 0.05):
            break
        s = factor_sentence(g, f)
        if s:
            out.append(s)
    return out


FACTOR_SHORT = {"race": "the club's place in the race", "age": "age", "control": "years of control",
                "length": "contract length", "price": "the price", "risk": "risk", "roster": "the roster spot",
                "talent": "the talent changing hands", "need": "the club's needs", "money": "the money"}


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n != 1 else ''}"


def _side(avs) -> str:
    war = sum(_war(av) for av in avs if av.kind == "mlb")
    minors = sum(1 for av in avs if av.kind == "minor")
    named = sum(1 for av in avs if av.kind == "ptbnl")
    parts = [f"{war:.1f} projected WAR"] if any(av.kind == "mlb" for av in avs) else []
    if minors:
        parts.append(_count(minors, "minor leaguer"))
    if named:
        parts.append(_count(named, "player") + " to be named")
    return " + ".join(parts) if parts else "nothing"


def win_value_phrase(club) -> str:
    m = club.multiplier(0)
    when = "now" if club.in_season else "next season"
    p = club.odds_now
    odds = f"{round(p * 100)}%" if 0.005 <= p <= 0.995 else ("under 1%" if p < 0.5 else "over 99%")
    return f"a win {when} worth {m:.1f}x normal to this club (playoff odds {odds})"


def one_line(g: grade.Grade) -> str:
    """One line for reports: the numbers behind the verdict and the factor that decided it."""
    key = " and ".join(FACTOR_SHORT[k] for k in g.key)
    if g.kind == "trade":
        return (f"Getting {_side(g.gets)}, giving {_side(g.gives)}; {win_value_phrase(g.club)}; "
                f"net {g.net:+.1f} wins after salary and aging. Hinge: {key}.")
    if g.kind == "fa":
        av = g.gets[0]
        yrs = g.extra["years"]
        return (f"Paid like a {g.extra['paid_wins']:.1f}-win player for {_count(yrs, 'year')}; projected "
                f"{_war(av):.1f} WAR over the deal against {g.extra['paid_wins'] * yrs:.1f} paid for; "
                f"{win_value_phrase(g.club)}; net {g.net:+.1f} wins. Hinge: {key}.")
    return (f"About {round(g.extra['stick'] * 100)}% of picks like him stick; expected {g.net:+.2f} wins after "
            f"the roster spot; {win_value_phrase(g.club)}. Hinge: {key}.")


def tag(verdict: int, sign: int) -> str:
    """The four reveal tags (plus 'wash' when the result was too close to call)."""
    return TAGS[(verdict <= 1, sign)]


def did_it(g: grade.Grade) -> bool:
    """In real life the club always said yes: every move in the data happened."""
    return True
