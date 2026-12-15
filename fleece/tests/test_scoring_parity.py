"""The browser's rules (site/js/core.js) and the pipeline's (pipeline/scoring.py) must agree exactly.

Both are run on the same few thousand generated cases, and on real sealed answers from
the day files; any difference fails. Needs Node.js (any recent version).
"""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from pipeline import scoring

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "site" / "js" / "core.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

HARNESS = r"""
import * as core from './core.mjs';
import { readFileSync } from 'node:fs';
const cases = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const out = cases.map((c) => {
  const cfg = c.cfg;
  switch (c.fn) {
    case 'callPoints': return core.callPoints(c.call, c.verdict, cfg);
    case 'factorPoints': return core.factorPoints(c.factor, c.key, cfg);
    case 'outcomeTag': return core.outcomeTag(c.call, c.verdict, c.result);
    case 'resultWentMyWay': return core.resultWentMyWay(c.call, c.result);
    case 'questionScore': return core.questionScore(c.call, c.factor, c.answer, cfg);
    case 'dayScore': return core.dayScore(c.points, cfg);
    case 'gmTitle': return core.gmTitle(c.score, cfg);
    case 'square': return core.square(c.points, cfg);
    case 'shareString': return core.shareString(c.args, cfg);
    case 'displayPoints': return core.displayPoints(c.points, c.n, cfg);
    case 'toughest': return core.toughest(c.callPts, c.hits);
    case 'seal': return core.seal(c.obj, c.seed);
    case 'unseal': return core.unseal(c.blob, c.seed);
    case 'daysBetween': return core.daysBetween(c.a, c.b);
    case 'addDays': return core.addDays(c.a, c.n);
    case 'recordDays': { let s = null; for (const d of c.days) s = core.recordDay(s, d); return { s, live: core.liveStreak(s, c.today) }; }
    case 'easternDate': return core.easternDate(new Date(c.iso), cfg.timezone);
    case 'defaults': return core.DEFAULT_CONFIG;
    case 'tagText': return core.TAG_TEXT;
    default: throw new Error('unknown fn ' + c.fn);
  }
});
process.stdout.write(JSON.stringify(out));
"""


def run_js(cases: list, tmp_path: Path) -> list:
    shutil.copy(CORE, tmp_path / "core.mjs")
    (tmp_path / "harness.mjs").write_text(HARNESS, encoding="utf-8")
    (tmp_path / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    res = subprocess.run([NODE, str(tmp_path / "harness.mjs"), str(tmp_path / "cases.json")],
                         capture_output=True, text=True, timeout=120)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def py(case: dict):
    cfg = case["cfg"]
    f = case["fn"]
    if f == "callPoints":
        return scoring.call_points(case["call"], case["verdict"], cfg)
    if f == "factorPoints":
        return scoring.factor_points(case["factor"], case["key"], cfg)
    if f == "outcomeTag":
        return scoring.outcome_tag(case["call"], case["verdict"], case["result"])
    if f == "resultWentMyWay":
        return scoring.result_went_my_way(case["call"], case["result"])
    if f == "questionScore":
        return scoring.question_score(case["call"], case["factor"], case["answer"], cfg)
    if f == "dayScore":
        return scoring.day_score(case["points"], cfg)
    if f == "gmTitle":
        return scoring.gm_title(case["score"], cfg)
    if f == "square":
        return scoring.square(case["points"], cfg)
    if f == "shareString":
        a = case["args"]
        return scoring.share_string(a["dayNumber"], a["score"], a["title"], a["callPts"], a["factorHits"],
                                    a["badBeats"], cfg, url=a.get("url"), today=a.get("today", True))
    if f == "displayPoints":
        return scoring.display_points(case["points"], case["n"], cfg)
    if f == "toughest":
        return scoring.toughest(case["callPts"], case["hits"])
    if f == "seal":
        return scoring.seal(case["obj"], case["seed"])
    if f == "unseal":
        return scoring.unseal(case["blob"], case["seed"])
    if f == "daysBetween":
        return scoring.days_between(case["a"], case["b"])
    if f == "addDays":
        return scoring.add_days(case["a"], case["n"])
    if f == "recordDays":
        s = None
        for d in case["days"]:
            s = scoring.record_day(s, d["date"], d["score"], d["title"], d["luck"], d["luckOf"])
        return {"s": s, "live": scoring.live_streak(s, case["today"])}
    raise ValueError(f)


def make_cases() -> list:
    rng = random.Random(20261213)
    base = scoring.load_config()
    cfgs = [base] + [dict(base, result_weight=w) for w in (0.1, 0.25, 1 / 3, 0.5, 0.7, 1)]
    factors = list(base["factors"])
    cases = []
    for cfg in cfgs:
        for call in (None, 0, 1, 2, 3):
            for verdict in range(4):
                cases.append({"fn": "callPoints", "cfg": cfg, "call": call, "verdict": verdict})
                for result in (-1, 0, 1):
                    cases.append({"fn": "outcomeTag", "cfg": cfg, "call": call, "verdict": verdict, "result": result})
                    cases.append({"fn": "resultWentMyWay", "cfg": cfg, "call": call, "result": result})
                    for _ in range(3):
                        key = rng.sample(factors, rng.choice((1, 2)))
                        cases.append({"fn": "questionScore", "cfg": cfg, "call": call,
                                      "factor": rng.choice(factors + [None]),
                                      "answer": {"verdict": verdict, "key": key, "result": result}})
        for _ in range(300):
            pts = [rng.choice((0, 1, 3, 4, 7, 10, 0.5, 2.5, 5.5, 8.5, 9.7, 3.3)) for _ in range(rng.choice((10, 10, 10, 7, 1)))]
            cases.append({"fn": "dayScore", "cfg": cfg, "points": pts})
        for score in range(0, 101):
            cases.append({"fn": "gmTitle", "cfg": cfg, "score": score})
        for pts in (0, 1, 2, 3, 4, 5, 6.5, 7, 8):
            cases.append({"fn": "square", "cfg": cfg, "points": pts})
        for n in (1, 5, 10):
            for pts in (0, 1, 3, 4, 5, 7, 10, 0.5, 2.5, 8.5, 9.7):
                cases.append({"fn": "displayPoints", "cfg": cfg, "points": pts, "n": n})
        for _ in range(40):
            k = rng.choice((5, 5, 10))
            cp = [rng.choice((0, 1, 4, 7)) for _ in range(k)]
            hits = [rng.random() < 0.4 for _ in range(k)]
            cases.append({"fn": "toughest", "cfg": cfg, "callPts": cp, "hits": hits})
            cases.append({"fn": "shareString", "cfg": cfg, "args": {
                "dayNumber": rng.randint(1, 999), "score": rng.randint(0, 100), "title": rng.choice(cfg["titles"])["title"],
                "callPts": cp, "factorHits": hits, "badBeats": rng.randint(0, 5),
                "url": rng.choice((None, "https://example.com/x")), "today": rng.random() < 0.5}})
    for i in range(200):
        obj = {"verdict": rng.randint(0, 3), "key": rng.sample(factors, 2), "net": round(rng.uniform(-9, 9), 2),
               "name": rng.choice(("Félix Hernández", "O'Neill", "Hideo Nomo 野茂", "plain ascii", "½ game — dash")),
               "why": [{"factor": "age", "text": "x" * rng.randint(0, 300), "key": True}]}
        seed = scoring.seal_seed(rng.randint(1, 4000), rng.randint(1, 10))
        cases.append({"fn": "seal", "cfg": base, "obj": obj, "seed": seed})
        cases.append({"fn": "unseal", "cfg": base, "blob": scoring.seal(obj, seed), "seed": seed})
    for _ in range(300):
        a = f"{rng.randint(2026, 2031)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        b = f"{rng.randint(2026, 2031)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        cases.append({"fn": "daysBetween", "cfg": base, "a": a, "b": b})
        cases.append({"fn": "addDays", "cfg": base, "a": a, "n": rng.randint(-400, 400)})
    for _ in range(120):
        day, days = "2027-01-01", []
        for _ in range(rng.randint(1, 25)):
            day = scoring.add_days(day, rng.choice((0, 1, 1, 1, 1, 2, 3, 9)))
            score = rng.randint(0, 100)
            days.append({"date": day, "score": score, "title": scoring.gm_title(score, base),
                         "luck": rng.randint(0, 10), "luckOf": rng.randint(5, 10)})
        cases.append({"fn": "recordDays", "cfg": base, "days": days, "today": scoring.add_days(day, rng.choice((0, 1, 2, 5)))})
    return cases


def test_python_and_browser_rules_agree(tmp_path):
    cases = make_cases()
    js = run_js(cases, tmp_path)
    assert len(js) == len(cases) > 3000
    bad = []
    for c, j in zip(cases, js):
        if c["fn"] == "seal":
            # the two languages write numbers slightly differently in JSON (0.0 against 0), so compare what
            # the sealed text opens to: a blob sealed in the browser must open in Python to the same answer
            same = scoring.unseal(j, c["seed"]) == c["obj"]
        else:
            same = j == py(c)
        if not same:
            bad.append((c["fn"], {k: v for k, v in c.items() if k != "cfg"}, j, py(c)))
    assert not bad, f"{len(bad)} disagreements, e.g.: {[str(b)[:400] for b in bad[:4]]}"


def test_browser_defaults_match_config_json(tmp_path):
    base = scoring.load_config()
    defaults, tag_text = run_js([{"fn": "defaults", "cfg": base}, {"fn": "tagText", "cfg": base}], tmp_path)
    for k, v in defaults.items():
        assert base[k] == v, f"site/js/core.js DEFAULT_CONFIG.{k} differs from site/config.json"
    assert tag_text == scoring.TAG_TEXT


def test_browser_opens_real_day_files(tmp_path):
    """Every sealed answer in the first and last day files opens in the browser code to the same object."""
    days = sorted((ROOT / "site" / "days").glob("[0-9][0-9][0-9][0-9].json"))
    if not days:
        pytest.skip("no day files built yet")
    base = scoring.load_config()
    cases, expect = [], []
    for f in (days[0], days[len(days) // 2], days[-1]):
        day = json.loads(f.read_text(encoding="utf-8"))
        for q in day["questions"]:
            seed = scoring.seal_seed(day["day"], q["n"])
            cases.append({"fn": "unseal", "cfg": base, "blob": q["sealed"], "seed": seed})
            expect.append(scoring.unseal(q["sealed"], seed))
    assert run_js(cases, tmp_path) == expect


def test_new_day_starts_at_midnight_eastern(tmp_path):
    base = scoring.load_config()
    cases = [
        ("2027-01-15T04:59:59Z", "2027-01-14"),     # 11:59:59 pm Eastern (winter, UTC-5)
        ("2027-01-15T05:00:00Z", "2027-01-15"),     # midnight Eastern
        ("2027-07-15T03:59:59Z", "2027-07-14"),     # 11:59:59 pm Eastern (summer, UTC-4)
        ("2027-07-15T04:00:00Z", "2027-07-15"),
        ("2027-03-14T06:59:59Z", "2027-03-14"),     # the night the clocks go forward
        ("2027-11-07T05:30:00Z", "2027-11-07"),     # the night the clocks go back
    ]
    js = run_js([{"fn": "easternDate", "cfg": base, "iso": iso} for iso, _ in cases], tmp_path)
    assert js == [want for _, want in cases]
