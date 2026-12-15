"""Build pipeline/fa_checked.json from the look-ups of multi-year free-agent signings (pass 5).

Run from the project root:  python research/contract_check/build_checked.py

What was done (15 December 2026). The transaction file has no contract terms, so a signing's length is rebuilt
as the seasons until the player next reached free agency, and its dollars as his listed salaries over them.
That cannot tell a contract from a contract plus an exercised option year or a later extension. So every
rebuilt two-to-five-year signing that was otherwise fit to be a question (511) was looked up in published
reports by a web search, deal by deal:

  pilot_A_out.json, pilot_B_out.json   a first 60 (14 read by both checkers), who SAW our rebuilt length;
  batch_01_out.json ... batch_09_out.json   all 511, read BLIND: the checker was given only the player, the
                                            date, the club and the first season.

Each entry keeps the URL and a short quotation of the report. A checker may record only what it saw during the
job, never what it remembers; "not found" is a valid result.

The file this writes is a FILTER (pool.length_issue): a multi-year signing is a question only when a reading
(the blind one where there is one, else the pilot's) found the same number of guaranteed years as the rebuild
(and, where the report gives dollars, a total within 15%), with confidence high or medium, and no other
reading of the same deal disagrees. Nothing from the reports is ever shown in the game.

The web search tool allows 200 searches a turn, so the blind reading was done in instalments; a deal not yet
read is simply not a question yet. Rerun this script after each instalment, then python -m pipeline.pool.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "pipeline" / "fa_checked.json"


def load(name):
    p = HERE / name
    return json.load(open(p)) if p.exists() else []


def main():
    deals = {r["key"]: r for r in load("all_multi.json")}
    blind = {}
    for i in range(1, 10):
        for r in load(f"batch_{i:02d}_out.json"):
            # a record with no search behind it is a placeholder (the search allowance ran out), not a result
            if r.get("key") in deals and (r.get("found") or (r.get("searches") or 0) > 0):
                blind[r["key"]] = r
    pilot = defaultdict(list)
    for name in ("pilot_A_out.json", "pilot_B_out.json"):
        for r in load(name):
            if r.get("key") in deals:
                pilot[r["key"]].append(r)
    out, tab = {}, defaultdict(Counter)
    for key, d in sorted(deals.items(), key=lambda kv: (kv[1]["signed"], kv[0])):
        rebuilt = d["rebuilt_years"]
        decade = f"{int(d['signed'][:4]) // 10 * 10}s"
        seen = [r for r in pilot.get(key, []) if r.get("found") and r.get("reported_years") is not None]
        b = blind.get(key)
        first = b if b is not None else (seen[0] if seen else (pilot[key][0] if pilot.get(key) else None))
        if first is None:
            state = "not looked up"
        elif not first.get("found") or first.get("reported_years") is None:
            state = "not found"
        else:
            years = int(first["reported_years"])
            conf = first.get("confidence")
            total = first.get("reported_total_musd")
            others = [int(r["reported_years"]) for r in seen if r is not first]
            conflict = any(y != years for y in others)
            entry = dict(player=d["player"], signed=d["signed"], club=d["club"], years=years,
                         total_musd=total, confidence="low" if conflict else conf,
                         options=first.get("options"), sources=first.get("sources", [])[:2],
                         blind=b is not None)
            if others:
                entry["other_readings_years"] = others
            if first.get("note"):
                entry["note"] = first["note"]
            out[key] = entry
            if conflict:
                state = "two readings disagree"
            elif conf not in ("high", "medium"):
                state = "low confidence"
            elif years != rebuilt:
                state = "length differs"
            elif total and abs(d["rebuilt_total_musd"] / float(total) - 1) > 0.15:
                state = "length agrees, dollars differ"
            else:
                state = "agrees"
        tab["all"][state] += 1
        tab["read blind" if b is not None else "read in the pilot only" if first is not None else "waiting"][state] += 1
        tab[f"rebuilt {rebuilt} years"][state] += 1
        tab[decade][state] += 1
    doc = {"note": "A filter, never shown. See research/contract_check/build_checked.py for how it was built. "
                   "years = guaranteed seasons in the contract as reported when it was signed.",
           "built": "2026-12-15", "deals": out}
    json.dump(doc, open(OUT, "w"), indent=1, ensure_ascii=False, sort_keys=True)
    print(f"{len(deals)} multi-year signings; looked up blind {len(blind)}; entries written {len(out)} -> {OUT}")
    order = ["agrees", "length differs", "length agrees, dollars differ", "low confidence",
             "two readings disagree", "not found", "not looked up"]
    for k in ["all"] + sorted(k for k in tab if k != "all"):
        c = tab[k]
        print(f"  {k:<16}", ", ".join(f"{s} {c[s]}" for s in order if c[s]))
    both = [(k, int(blind[k]["reported_years"]), [int(r["reported_years"]) for r in pilot[k] if r.get("found") and r.get("reported_years") is not None])
            for k in pilot if k in blind and blind[k].get("found") and blind[k].get("reported_years") is not None]
    both = [x for x in both if x[2]]
    same = sum(1 for _, y, seen in both if all(s_ == y for s_ in seen))
    print(f"read in the pilot (shown our figure) and again blind: {len(both)}; same number of years: {same}")
    for k, y, seen in both:
        if any(s_ != y for s_ in seen):
            print("   differ:", deals[k]["player"], deals[k]["signed"], "blind", y, "pilot", seen, "rebuilt", deals[k]["rebuilt_years"])


if __name__ == "__main__":
    sys.exit(main())
