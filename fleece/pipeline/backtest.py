"""The backtest: do better process grades come with better real results?

Run:  python -m pipeline.backtest     -> reports/backtest.md (and prints it)

For every qualifying decision the process grade (which never sees the future) is set
beside the realised result (the same sum with actual WAR in place of projected).
Trades are scored from BOTH clubs' chairs so the sample is symmetric.
"""
from __future__ import annotations

import pickle
from collections import Counter

import numpy as np
import pandas as pd

from . import explain, fit, grade, pool, sources

OUT = sources.ROOT / "reports" / "backtest.md"
BOTH = sources.DERIVED / "pool_trades_both_chairs.pkl"
ERAS = [(1969, 1976, "1969-76 (reserve clause)"), (1977, 1985, "1977-85"), (1986, 1995, "1986-95"),
        (1996, 2005, "1996-2005"), (2006, 2020, "2006-20")]


def frame(consts: dict | None = None, rebuild: bool = False) -> pd.DataFrame:
    """One row per qualifying decision (trades: one row per chair)."""
    consts = consts or fit.load()
    base = pool.load()
    if rebuild or not BOTH.exists():
        both = pool.build_trades(consts, both_sides=True)
        with open(BOTH, "wb") as fh:
            pickle.dump(both, fh)
    else:
        with open(BOTH, "rb") as fh:
            both = pickle.load(fh)
    rows = []
    for d in both + [x for x in base if x.kind != "trade"]:
        if d.grade is None or not d.ok:
            continue
        g = d.grade
        rows.append(dict(id=d.id, kind=d.kind, year=d.date.year, net=g.net, verdict=g.verdict,
                         real=d.result["net"], sign=d.result["sign"], key=g.key[0] if g.key else ""))
    return pd.DataFrame(rows)


def _table(x: pd.DataFrame) -> list:
    out = ["| Process verdict | Decisions | Avg process grade (wins) | Avg real result (wins) | Worked | Burned |",
           "|---|---:|---:|---:|---:|---:|"]
    for v in range(4):
        y = x[x.verdict == v]
        if y.empty:
            out.append(f"| {grade.VERDICTS[v]} | 0 | | | | |")
            continue
        out.append(f"| {grade.VERDICTS[v]} | {len(y):,} | {y.net.mean():+.2f} | {y.real.mean():+.2f} | "
                   f"{(y.sign > 0).mean():.0%} | {(y.sign < 0).mean():.0%} |")
    return out


def _corr(x: pd.DataFrame) -> tuple:
    if len(x) < 10 or x.net.std() == 0:
        return float("nan"), float("nan")
    return float(np.corrcoef(x.net, x.real)[0, 1]), float(x.net.rank().corr(x.real.rank()))


def render(df: pd.DataFrame, consts: dict) -> str:
    L = ["# FLEECED: backtest of the process grade", "",
         "**Question:** across all past moves, do better process grades come with better outcomes on average?", "",
         "**How to read it.** The process grade is the model's answer using only what was known that day. "
         "The real result is the same calculation with the players' actual later WAR swapped in for the projection, "
         "so both are in wins of surplus to the club in the chair. 'Worked' means the real result was better than "
         "+0.5 wins, 'burned' worse than -0.5 (Rule 5: 0.15).", ""]
    names = {"trade": "Trades (each trade scored from both clubs' chairs)", "fa": "Free-agent signings", "rule5": "Rule 5 picks"}
    for kind in ("trade", "fa", "rule5"):
        x = df[df.kind == kind]
        r, rho = _corr(x)
        L += [f"## {names[kind]}", "", f"{len(x):,} decisions. Correlation between process grade and real result: "
              f"{r:.2f} (rank correlation {rho:.2f}).", ""]
        L += _table(x) + [""]
        if kind == "trade":
            yes = x[x.verdict <= 1].real.mean()
            no = x[x.verdict >= 2].real.mean()
            L += [f"Following the grader (yes on the top two verdicts, no on the bottom two): the deals it said yes to "
                  f"returned {yes:+.2f} wins on average; the ones it said no to returned {no:+.2f}.", ""]
            L += ["| Era | Decisions | Correlation | 'Do it' avg result | 'Walk away' avg result |", "|---|---:|---:|---:|---:|"]
            for lo, hi, label in ERAS:
                y = x[(x.year >= lo) & (x.year <= hi)]
                if len(y) < 20:
                    continue
                L.append(f"| {label} | {len(y):,} | {_corr(y)[0]:.2f} | {y[y.verdict == 0].real.mean():+.2f} | "
                         f"{y[y.verdict == 3].real.mean():+.2f} |")
            L.append("")
        if kind == "fa":
            L += ["| Era | Decisions | Correlation | 'Do it' avg result | 'Walk away' avg result |", "|---|---:|---:|---:|---:|"]
            for lo, hi, label in ERAS:
                y = x[(x.year >= lo) & (x.year <= hi)]
                if len(y) < 20:
                    continue
                L.append(f"| {label} | {len(y):,} | {_corr(y)[0]:.2f} | {y[y.verdict == 0].real.mean():+.2f} | "
                         f"{y[y.verdict == 3].real.mean():+.2f} |")
            L.append("")
    # outcome tags
    L += ["## The four reveal tags", "", "How often each tag comes up among qualifying decisions (washes left out):", "",
          "| | Trades | Signings | Rule 5 |", "|---|---:|---:|---:|"]
    tags = [(True, 1, "Good call that worked"), (True, -1, "Good call, bad beat"),
            (False, 1, "Bad call that got away with it"), (False, -1, "Bad call that burned")]
    for good, sg, label in tags:
        cells = []
        for kind in ("trade", "fa", "rule5"):
            x = df[(df.kind == kind) & (df.sign != 0)]
            cells.append(f"{(((x.verdict <= 1) == good) & (x.sign == sg)).mean():.0%}" if len(x) else "")
        L.append(f"| {label} | " + " | ".join(cells) + " |")
    L += ["", "## Which factor decides", "", "Share of qualifying decisions where each factor is the key factor:", "",
          "| Factor | Trades | Signings | Rule 5 |", "|---|---:|---:|---:|"]
    for f in ("price", "age", "control", "length", "risk", "record", "roster"):
        cells = []
        for kind in ("trade", "fa", "rule5"):
            x = df[df.kind == kind]
            cells.append(f"{(x.key == f).mean():.0%}" if (x.key == f).any() else "")
        L.append(f"| {explain.FACTOR_SHORT[f]} | " + " | ".join(cells) + " |")
    L += ["", "## Honest limits", "",
          "- The link is real but loose (correlations of 0.2 to 0.35). That is baseball: a single move's result is "
          "mostly luck, which is the premise of the game. The two strong verdicts separate clearly (about 2.5 wins "
          "apart for trades and signings). The two 'lean' verdicts on trades are a coin flip in results, which is "
          "what a close call should be; on signings they still separate.",
          "- Free-agent results look rosier than the true market because the data cannot show the length of deals "
          "that ended in a release, so those deals are not in the pool. The grade is unaffected; the 'real result' column is flattered.",
          "- Rule 5: in this data no pick grades as a 'no'. The roster spot costs about a tenth of a win and the "
          "average pick returns more than that, so the only honest verdicts are 'Do it' and 'Lean yes'. Picks who "
          "never reached the majors are missing from the transaction file, which flatters the average a little.",
          "- The constants were fitted on the same seasons they are tested on. They are a few dozen league-wide "
          "numbers fitted on about 100,000 player-seasons, so the flattering effect is small, but this is not a pure out-of-sample test.",
          "- Before 1985 there is little salary data, so most veterans are assumed to be paid what they are worth; "
          "the grade is noisier there (see the era rows)."]
    return "\n".join(L)


def main() -> None:
    consts = fit.load()
    df = frame(consts, rebuild=True)
    text = render(df, consts)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(text)


if __name__ == "__main__":
    from pipeline import backtest as _b
    _b.main()
