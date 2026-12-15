"""The words and screens of v2: reasons, memo, strip, cards, and the validator's new checks.

Two halves:
  * planted damage: each check the validator gained in this stage must FAIL on a deliberately broken
    copy of real day files (needs only site/days);
  * the wording itself, re-derived from the graded pool (needs data/derived/pool.pkl; skipped without it).
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from pipeline import explain, lazy, scoring, validate

ROOT = Path(__file__).resolve().parent.parent
DAYS = ROOT / "site" / "days"
LEDGER = ROOT / "pipeline" / "ledger.json"

needs_days = pytest.mark.skipif(not (DAYS / "0001.json").exists(), reason="no day files built")


# ------------------------------------------------------------------ sandbox helpers
@pytest.fixture()
def sandbox(tmp_path):
    d = tmp_path / "days"
    d.mkdir()
    for n in range(1, 6):
        shutil.copy(DAYS / f"{n:04d}.json", d / f"{n:04d}.json")
    (d / "index.json").write_text(json.dumps({"v": 2, "days": 5}))
    ledger = json.loads(LEDGER.read_text())
    ledger["days"] = {k: v for k, v in ledger["days"].items() if int(k) <= 5}
    lp = tmp_path / "ledger.json"
    lp.write_text(json.dumps(ledger))
    return d, lp


def _load(d, n):
    return json.loads((d / f"{n:04d}.json").read_text(encoding="utf-8"))


def _save(d, n, day):
    (d / f"{n:04d}.json").write_text(json.dumps(day, ensure_ascii=False), encoding="utf-8")


def _ans(day, q):
    return scoring.unseal(q["sealed"], scoring.seal_seed(day["day"], q["n"]))


def _reseal(day, q, ans):
    q["sealed"] = scoring.seal(ans, scoring.seal_seed(day["day"], q["n"]))


def _found(sandbox, check=None, truth=False):
    d, lp = sandbox
    P = validate.run(days_dir=d, ledger_path=lp, truth=truth)[0]
    return [p for p in P if check is None or p.startswith(f"[{check}]")]


@needs_days
def test_sandbox_is_clean(sandbox):
    assert not _found(sandbox)


@needs_days
def test_truth_a_number_not_on_screen(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    day["questions"][0]["reasons"][0]["text"] = "He hit 987 home runs."
    _save(d, 1, day)
    assert any("987" in p for p in _found(sandbox, "truth"))


@needs_days
@pytest.mark.parametrize("word", ["delta", "factor", "multiplier", "surplus", "regression", "a bargain"])
def test_banned_words(sandbox, word):
    d, _ = sandbox
    day = _load(d, 1)
    day["questions"][1]["reasons"][1]["text"] = f"The {word} here."
    _save(d, 1, day)
    assert _found(sandbox, "banned")


needs_pool = pytest.mark.skipif(not (ROOT / "data" / "derived" / "pool.pkl").exists(), reason="no graded pool")


@needs_days
def test_sandbox_truth_is_clean(sandbox):
    """The ordinary validator re-derives every reason and memo sentence from the graded pool."""
    found = _found(sandbox, truth=True)
    assert not found, found[:5]


def _first_bullet(day):
    for q in day["questions"]:
        a = _ans(day, q)
        for side in ("for", "against"):
            if a["memo"].get(side):
                return q, a, side
    raise AssertionError("no bullet in the day")


@needs_days
@needs_pool
@pytest.mark.parametrize("damage", ["number", "side", "tag", "summary", "fair_template"])
def test_memo_truth_planted(sandbox, damage):
    """15 December review: 57 false memo sentences went through because the memo was checked only with --deep.
    Each kind of planted falsehood must now fail the ordinary run."""
    d, _ = sandbox
    day = _load(d, 2)
    q, a, side = _first_bullet(day)
    m = a["memo"]
    if damage == "number":
        b = m[side][0]
        b["text"] = re.sub(r"\d+(\.\d+)?", lambda x: str(float(x.group()) + 7.3), b["text"], count=1)
    elif damage == "side":
        other = "against" if side == "for" else "for"
        m[other] = m.get(other, []) + [m[side].pop(0)]
    elif damage == "tag":
        m[side][0]["tag"] = "without it: Walk away" if m[side][0]["tag"] != "without it: Walk away" else ""
    elif damage == "summary":
        m["summary"] = m["summary"].replace("that", "this", 1) + " "
    else:
        m["fair"] = "You won 120 games last season, but the race barely moves this one."
        m.setdefault("tpl", {})["fair"] = "fair.record"
    _reseal(day, q, a)
    _save(d, 2, day)
    assert _found(sandbox, "truth", truth=True)


@needs_days
def test_banned_word_in_the_memo(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    q = day["questions"][0]
    a = _ans(day, q)
    a["memo"]["summary"] = "The surplus decides it."
    _reseal(day, q, a)
    _save(d, 1, day)
    assert _found(sandbox, "banned")


@needs_days
def test_length_reason_and_summary(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    q = day["questions"][0]
    q["reasons"][0]["text"] = "x" * 49
    a = _ans(day, q)
    a["memo"]["summary"] = "y " * 80
    _reseal(day, q, a)
    _save(d, 1, day)
    found = _found(sandbox, "length")
    assert any("reason over 48" in p for p in found) and any("summary over 140" in p for p in found)


@needs_days
def test_word_budget(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    day["questions"][0]["ask"] = "word " * 130
    q = day["questions"][1]
    a = _ans(day, q)
    a["memo"]["hinge"] = "word " * 100           # the hinge is on the reveal before any tap
    a["memo"]["fair"] = "word " * 170            # the fairness line is behind "Read the memo"
    _reseal(day, q, a)
    _save(d, 1, day)
    found = _found(sandbox, "budget")
    assert any("question prose" in p for p in found)
    assert any("before any tap" in p for p in found) and any("in the memo" in p for p in found)


@needs_days
@pytest.mark.parametrize("text,what", [("American League East leaders", "league"), ("Plays at Wrigley Field", "ballpark"),
                                       ("A seller at the deadline", "stance")])
def test_blind_league_ballpark_stance(sandbox, text, what):
    d, _ = sandbox
    day = _load(d, 1)
    day["questions"][0]["ask"] = text
    _save(d, 1, day)
    assert any(what in p for p in _found(sandbox, "blind"))


@needs_days
def test_strip_never_shows_a_rank(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    q = next(q for q in day["questions"] if q["club"].get("strip"))
    q["club"]["strip"]["cells"][0]["rank"] = 3
    q["club"]["strip"]["cells"][1]["band"] = "excellent"
    _save(d, 1, day)
    assert sum("never a rank" in p for p in _found(sandbox, "shape")) >= 2


@needs_days
def test_day_rules(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    scored = [q for q in day["questions"] if q["scored"]]
    for q in scored[:3]:                                  # one key three times in Today's five
        a = _ans(day, q)
        a["key"] = ["age"]
        if not any(r["f"] == "age" for r in q["reasons"]):
            q["reasons"][0]["f"] = "age"
            a["reasons"][0]["f"] = "age"
        _reseal(day, q, a)
    scored[-1].pop("label", None)                         # the closer loses its label
    q0 = day["questions"][0]                              # slot 1 is no longer a short read
    q0["kind"] = "trade"
    q0["get"] = [{"type": "ptbnl", "title": "x", "note": "y"}] * 3
    q0["give"] = [{"type": "ptbnl", "title": "x", "note": "y"}]
    _save(d, 1, day)
    found = _found(sandbox, "day")
    assert any("one key decides" in p for p in found)
    assert any("The closer" in p for p in found)
    assert any("slot 1" in p for p in found)


@needs_days
def test_rule5_is_never_scored(sandbox):
    d, _ = sandbox
    for n in range(1, 6):
        day = _load(d, n)
        r5 = [q for q in day["questions"] if q["kind"] == "rule5"]
        if r5:
            i = day["questions"].index(r5[0])
            day["questions"][0], day["questions"][i] = day["questions"][i], day["questions"][0]
            day["questions"][0].update(scored=True, section="Today's five")
            _save(d, n, day)
            found = _found(sandbox)
            assert any("never scored" in p for p in found)
            return
    pytest.skip("no Rule 5 pick in the first five days")


@needs_days
def test_lazy_player_check_fails_on_a_giveaway_set(sandbox):
    """Make every scored answer 'Lean yes, decided by age' and offer age first: the shortcut must be caught."""
    d, _ = sandbox
    for n in range(1, 6):
        day = _load(d, n)
        for q in day["questions"]:
            if not q["scored"]:
                continue
            a = _ans(day, q)
            a["verdict"] = 1
            a["memo"]["verdict"] = "Lean yes"
            q["reasons"][0]["f"] = "age"
            a["reasons"][0]["f"] = "age"
            a["reasons"][0]["dir"] = 1
            a["key"] = ["age"]
            _reseal(day, q, a)
        _save(d, n, day)
    assert any("lazy player" in p for p in _found(sandbox, "lazy"))


# ------------------------------------------------------------------ lazy players and share text
def test_lazy_players_score_as_the_game_does():
    v = {"kind": "trade", "verdict": 1, "key": ["age"], "minors_in": 2, "minors_out": 0,
         "reasons": [{"f": "age", "text": "You get younger: 24 for 33.", "dir": 1},
                     {"f": "talent", "text": "He had 3.0 WAR last season.", "dir": -1},
                     {"f": "risk", "text": "His best year stands alone.", "dir": -1}]}
    p = lazy.players(v)
    assert p["always Lean yes"] == 7 + 3
    assert p["(c) Lean yes + age / Lean no + price"] == 10
    assert p["(b) deal shape"] == 7 + 3
    assert p["read the reasons"] == 4          # two of three point no: Lean no, one step off, first 'no' reason
    assert lazy.read_gap(v) == 4 - 7


def test_share_string_v2():
    cfg = scoring.load_config()
    s = scoring.share_string(12, 64, "Scout", [7, 4, 1, 0, 7], [True, False, True, False, False], 2, cfg,
                             url="https://x.test/", today=False)
    lines = s.split("\n")
    assert lines[2] == "\U0001F7E9\U0001F7E8\U0001F7E7\U0001F7E5\U0001F7E9"
    assert lines[3:6] == ["Reasons: 2/5", "Bad beats: 2", "Toughest: #4"]
    assert lines[6] == "https://x.test/?day=12" and "Luck" not in s
    assert scoring.display_points(7, 5, cfg) == 14 and scoring.display_points(3, 5, cfg) == 6


# ------------------------------------------------------------------ the wording, from the pool
@pytest.fixture(scope="module")
def sample():
    from pipeline import fit, pool
    if not pool.OUT.exists():
        pytest.skip("the question pool has not been built")
    consts = fit.load()
    P = [d for d in pool.load() if d.ok]
    return consts, P[::7]


def test_every_reason_is_true_short_and_clean(sample):
    consts, P = sample
    for d in P:
        g = d.grade
        R = explain.reasons(g, consts)
        assert [r["f"] for r in R] == list(g.chips)
        for r in R:
            assert len(r["text"]) <= explain.REASON_MAX, r["text"]
            assert explain.fits(r["text"]), r["text"]
            assert explain.check_template(g, consts, r["tpl"], r["text"]) is None
            assert explain.banned_in(r["text"]) is None, r["text"]
            assert not re.search(r"\b(19|20)\d\d\b", r["text"])
            assert TEMPLATES_HAVE_NOTES


TEMPLATES_HAVE_NOTES = all(t.note for t in explain.TEMPLATES.values())


def test_every_template_states_when_it_is_true():
    assert TEMPLATES_HAVE_NOTES
    assert len({t.f for t in explain.TEMPLATES.values()}) >= 10


def test_memo_rules(sample):
    consts, P = sample
    for d in P:
        g = d.grade
        m = explain.memo(g, consts)
        assert len(m["summary"]) <= explain.SUMMARY_MAX
        assert len(m["for"]) <= 2 and len(m["against"]) <= 2
        tid, _t = explain.hinge_tpl(g, consts)
        if g.hinges:
            assert tid == "hinge.if" and g.key[0] in g.hinges   # the key always flips the call when anything does
            assert m["hinge"].endswith(f"and this is a {explain.VERDICTS[g.what_if[g.key[0]]]}.")
        if not g.hinges:
            assert m["hinge"] == "Nothing flips this one on its own."
        for s in [m["summary"], m["hinge"]] + [b["text"] for b in m["for"] + m["against"]]:
            assert explain.banned_in(s) is None, s
            if "all but in" in s:
                assert "You were all but in; what he adds counts in October" in s


def test_ledger_adds_up_and_each_worth_is_value_less_race(sample):
    """Pass 3, the reveal's ledger: the printed lines add up to the printed net on every trade and signing, and
    each man's worth is exactly his value to this club less his share of the race input (Grade.parts)."""
    consts, P = sample
    seen = 0
    for d in P:
        g = d.grade
        L = explain.ledger(g, consts)
        if d.kind == "rule5":
            assert L is None
            continue
        seen += 1
        assert explain.ledger_adds_up(L)
        assert L["net"] == round(float(g.net), 1) or abs(L["net"] - float(g.net)) <= 0.05 + 1e-9
        assert L["verdict"] == explain.VERDICTS[g.verdict]
        assert abs(L["race"] - round(L["race"], 1)) < 1e-9
        if d.kind == "trade":
            for side, avs, sgn in (("gets", g.gets, 1), ("gives", g.gives, -1)):
                for i, av in enumerate(avs):
                    c = g.parts["race"][side][i]
                    assert abs(sgn * explain.worth_typical(av) - (sgn * av.value - c)) < 1e-6
        # the unrounded lines add up too: the race line is the race input on the men (the roster fit line is
        # the fit as the grade counts it, already at this club's win values)
        race_men = g.deltas.get("race", 0.0) - (g.parts["race"].get("fit", 0.0) if d.kind == "trade" else 0.0)
        unrounded = sum((1 if r["side"] == "in" else -1) * explain.worth_typical(
            (g.gets if r["side"] == "in" else g.gives)[r["i"]]) for r in L["rows"]) + float(g.fit)
        if d.kind == "trade":
            assert abs(float(g.net) - unrounded - race_men) < 1e-6
    assert seen


def test_reveal_ledger_passes_the_validator(sample):
    from pipeline import reveal
    consts, P = sample
    for d in P[::5]:
        if d.kind == "rule5":
            continue
        a = reveal.answer(d, consts)
        bad = []
        assert validate.check_ledger(d.grade, consts, a, bad.append) > 0
        assert not bad, (d.id, bad)
        for r in a["ledger"]["rows"]:
            assert "→" not in r["detail"] and "—" not in r["detail"]


def test_strip_is_bands_only_and_withheld_need_touches_nothing(sample):
    consts, P = sample
    for d in P:
        g = d.grade
        cells = explain.strip_cells(g)
        if d.kind == "rule5" or not cells:
            continue
        assert all(set(c) == {"pos", "band", "touched", "soft"} and c["band"] in ("strong", "fine", "weak") for c in cells)
        if not explain.fit_shown(g):
            assert not any(c["touched"] for c in cells)
            assert all(explain.fit_line(g, a, "added") is None for a in g.gets)


# ------------------------------------------------------------------ fix pass after the 15 December check
from pipeline import words as _words_mod  # noqa: E402


def _card(wars, career=None):
    return {"type": "mlb", "lines": [{"played": True, "war": w} for w in wars], "career_war": career}


def test_twin_guard_catches_same_fact():
    q = {"kind": "trade", "get": [_card([1.8, 2.0, 2.6])], "give": [_card([2.7, 3.2, 3.6])],
         "reasons": [{"f": "talent", "text": "WAR last year: LF leaving 2.7, new RF 1.8."},
                     {"f": "risk", "text": "The LF leaving: 2.7 WAR after 3.2 and 3.6."}]}
    assert _words_mod.same_fact_twins(q)
    q2 = {"kind": "trade", "get": [_card([0.0, 0.0, 0.0])], "give": [_card([1.0, 1.0, 1.0])],
          "reasons": [{"f": "risk", "text": "Your new LF is in his first big-league season."},
                      {"f": "talent", "text": "Your new LF: no big-league seasons yet."}]}
    assert _words_mod.same_fact_twins(q2)
    ok = {"kind": "fa", "player": _card([0.9, 0.8, 1.1]),
          "reasons": [{"f": "price", "text": "He is paid like a 0.9-win player each year."},
                      {"f": "risk", "text": "His last three seasons: 1.1, 0.8, then 0.9 WAR."}]}
    assert not _words_mod.same_fact_twins(ok)       # pay is not a record figure


def test_record_claim_guard():
    q = {"kind": "fa", "player": _card([7.9, 9.8, 7.2])}
    bad = {"memo": {"summary": "Paid like a 2.0-win player, while X's recent seasons, weighted toward the last, "
                               "come to about 6.5 WAR; that decides it."}}
    assert _words_mod.record_claims(q, bad)
    far = {"memo": {"for": [{"text": "Heise's record (0.3, 0.1, then 0.1 WAR) points to 1.2 WAR next season at his "
                                     "age; the projection says 0.4."}]}}
    assert _words_mod.record_claims(q, far)
    near = {"memo": {"for": [{"text": "Heise's record (0.3, 0.1, then 0.1 WAR) points to 0.5 WAR next season at his "
                                      "age; the projection says 0.4."}]}}
    assert not _words_mod.record_claims(q, near)


def test_shipped_days_pass_text_guards():
    for f in sorted((Path(__file__).resolve().parents[1] / "site" / "days").glob("[0-9][0-9][0-9][0-9].json")):
        d = json.loads(f.read_text())
        for q in d["questions"]:
            a = scoring.unseal(q["sealed"], scoring.seal_seed(d["day"], q["n"]))
            assert not _words_mod.same_fact_twins(q), (d["day"], q["n"])
            assert not _words_mod.record_claims(q, a), (d["day"], q["n"])
            if q["kind"] == "trade":
                assert a["ledger"].get("heads") == {"in": "You get", "out": "You give up"}


def test_side_players_scored():
    v = {"kind": "trade", "verdict": 1, "key": ["talent"], "minors_in": 0, "minors_out": 0,
         "reasons": [{"f": "age", "text": "Your new CF is 24.", "dir": 1},
                     {"f": "talent", "text": "Your new CF had 3.0 WAR last season.", "dir": 1},
                     {"f": "money", "text": "The starter leaving is paid like a 2.0-win player.", "dir": 1}]}
    assert lazy.side_count(v) == (2, 1)
    p = lazy.players(v)
    assert "(s) side the reasons talk about" in p and "(s) side the reasons talk about, strong" in p
