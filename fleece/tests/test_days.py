"""The day files: the validator passes on the real ones, and catches every kind of damage we plant.

A validator that never fails proves nothing, so most of this file breaks a copy of the
real day files in one specific way and checks that the validator names the problem.
"""
import copy
import json
import shutil
from pathlib import Path

import pytest

from pipeline import scoring, validate

ROOT = Path(__file__).resolve().parent.parent
DAYS = ROOT / "site" / "days"
LEDGER = ROOT / "pipeline" / "ledger.json"

pytestmark = pytest.mark.skipif(not (DAYS / "0001.json").exists(), reason="no day files built (python -m pipeline.days)")


@pytest.fixture(scope="module")
def real():
    problems, info = validate.run()
    return problems, info


def test_every_real_day_passes(real):
    problems, info = real
    assert not problems, problems[:20]
    assert info["days"] >= 100
    assert sum(info["kinds"].values()) == info["days"] * 10


def test_no_question_ever_repeats():
    days = validate.load_days()
    answers = validate.open_answers(days)
    ids = [a["id"] for a in answers.values()]
    assert len(ids) == len(set(ids))
    moves = [i.split("-")[0] for i in ids]            # the same trade seen from the other chair would also be a repeat
    assert len(moves) == len(set(moves))


def test_the_mix_changes_from_day_to_day():
    days = validate.load_days()
    mixes = []
    for _f, day in days:
        kinds = [q["kind"] for q in day["questions"]]
        scored = [q["kind"] for q in day["questions"] if q["scored"]]
        assert "trade" in scored and "fa" in scored and "rule5" not in scored
        mixes.append((kinds.count("trade"), kinds.count("fa"), kinds.count("rule5")))
    assert len(set(mixes)) >= 3
    assert all(r <= 1 for _t, _f, r in mixes)
    assert not any(mixes[i] == mixes[i + 1] == mixes[i + 2] for i in range(len(mixes) - 2))
    share_r5 = sum(1 for m in mixes if m[2]) / len(mixes)
    assert 0.3 <= share_r5 <= 0.7                                   # a few days a week, only in Extra innings


def test_lazy_strategies_do_not_earn_a_good_title(real):
    """No shortcut may look like skill (pass 4: the call locks when tapped, so a lazy player is a call rule that
    sees only the question screen, paired with a rule for the reason): no pairing averages above 55 on the scored
    sets, and the held-out reason model stays at or under 55 on every split of the days it never saw."""
    from pipeline import lazy
    _, info = real
    cfg = scoring.load_config()
    assert info["lazy_scores"], "no pairings measured"
    for name, score in info["lazy_scores"].items():
        assert score <= lazy.LIMIT, f"{name} averages {score}"
        assert scoring.gm_title(score, cfg) in ("Fired", "Intern", "Scout"), f"{name} averages {score}"
    # the held-out limit applies to a split once its test half holds HELDOUT_MIN_TEST questions: the shipped days
    # must be well past that, so the guard is never switched off on them
    assert info["days"] * 5 / 2 >= 1.5 * lazy.HELDOUT_MIN_TEST
    for name, res in info["lazy_heldout"].items():
        for split, score in res.items():
            assert score <= lazy.LIMIT, f"{name} ({split}) = {score}"
    # every call rule is paired with every reason rule
    calls = list(lazy.CALL_RULES) + [lazy.RANDOM]
    for cn in calls:
        for rn in ("first reason", "commonest-key order", "the reason about the side the call favours",
                   "the reason with the biggest number"):
            assert lazy.pair_name(cn, rn) in info["lazy_scores"]
        assert lazy.pair_name(cn, lazy.MODEL_REASON) in info["lazy_heldout"]


# ------------------------------------------------------------------ planted damage
@pytest.fixture()
def sandbox(tmp_path):
    """A private copy of the first five days, with its own index and ledger."""
    d = tmp_path / "days"
    d.mkdir()
    for n in range(1, 6):
        shutil.copy(DAYS / f"{n:04d}.json", d / f"{n:04d}.json")
    (d / "index.json").write_text(json.dumps({"v": 1, "days": 5}))
    ledger = json.loads(LEDGER.read_text())
    ledger["days"] = {k: v for k, v in ledger["days"].items() if int(k) <= 5}
    lp = tmp_path / "ledger.json"
    lp.write_text(json.dumps(ledger))
    return d, lp


def _load(d, n):
    return json.loads((d / f"{n:04d}.json").read_text(encoding="utf-8"))


def _save(d, n, day):
    (d / f"{n:04d}.json").write_text(json.dumps(day, ensure_ascii=False), encoding="utf-8")


def _answer(day, q):
    return scoring.unseal(q["sealed"], scoring.seal_seed(day["day"], q["n"]))


def _reseal(day, q, ans):
    q["sealed"] = scoring.seal(ans, scoring.seal_seed(day["day"], q["n"]))


def _first(day, kind):
    return next(q for q in day["questions"] if q["kind"] == kind)


def _problems(sandbox):
    d, lp = sandbox
    return validate.run(days_dir=d, ledger_path=lp)[0]


def test_sandbox_copy_is_clean(sandbox):
    assert not _problems(sandbox)


def test_catches_a_player_name_on_a_card(sandbox):
    d, _ = sandbox
    day = _load(d, 2)
    q = _first(day, "trade")
    name = _answer(day, q)["get"][0]["name"]
    q["ask"] = f"Would you trade for {name}?"
    _save(d, 2, day)
    assert any("name or club" in p and "day 2" in p for p in _problems(sandbox))


def test_catches_a_surname_from_a_different_day(sandbox):
    d, _ = sandbox
    other = _load(d, 4)
    name = _answer(other, _first(other, "fa"))["player"]["name"]
    day = _load(d, 1)
    day["questions"][0]["club"]["line"] += f" ({name.split()[-1]} is hurt.)"
    _save(d, 1, day)
    assert any("name or club" in p and "day 1" in p for p in _problems(sandbox))


def test_catches_a_club_name(sandbox):
    d, _ = sandbox
    day = _load(d, 3)
    q = day["questions"][0]
    club = _answer(day, q)["me"]
    q["club"]["line"] = f"The {club.split()[-1]} are " + q["club"]["line"]
    _save(d, 3, day)
    assert any("name or club" in p for p in _problems(sandbox))


@pytest.mark.parametrize("text", ["Last season (1997): 90-72.", "Signed in the winter of 2004", "1986"])
def test_catches_a_year_in_text(sandbox, text):
    d, _ = sandbox
    day = _load(d, 1)
    day["questions"][3]["club"]["line"] = text
    _save(d, 1, day)
    assert any("year" in p for p in _problems(sandbox))


def test_catches_a_year_as_a_number(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    day["questions"][0]["club"]["season"] = 1993
    _save(d, 1, day)
    assert any("reads as a year" in p for p in _problems(sandbox))


def test_catches_a_source_id_or_decision_id(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    q = day["questions"][0]
    q["debug"] = _answer(day, q)["id"]
    day["questions"][1]["player_id"] = "ryanno01"
    _save(d, 1, day)
    found = _problems(sandbox)
    assert any("decision id" in p for p in found) and any("source id" in p for p in found)


def test_catches_a_key_factor_that_is_not_on_screen(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    q = day["questions"][0]
    key = _answer(day, q)["key"][0]
    q["reasons"] = [r for r in q["reasons"] if r["f"] != key]
    _save(d, 1, day)
    assert any("not among the reasons" in p for p in _problems(sandbox))


def test_catches_a_bad_verdict_and_a_broken_seal(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    q = day["questions"][0]
    ans = _answer(day, q)
    ans["verdict"] = 4
    _reseal(day, q, ans)
    day["questions"][1]["sealed"] = day["questions"][1]["sealed"][:-8] + "AAAAAAA="
    _save(d, 1, day)
    found = _problems(sandbox)
    assert any("bad verdict" in p for p in found) and any("will not open" in p for p in found)


def test_catches_an_answer_sealed_for_another_day(sandbox):
    d, _ = sandbox
    day, other = _load(d, 1), _load(d, 2)
    day["questions"][0]["sealed"] = other["questions"][0]["sealed"]
    _save(d, 1, day)
    assert any("will not open" in p or "different kind" in p or "repeats" in p for p in _problems(sandbox))


def test_catches_a_repeat_across_days(sandbox):
    d, _ = sandbox
    one, two = _load(d, 1), _load(d, 2)
    src = _first(one, "trade")
    dst = _first(two, "trade")
    n = dst["n"]
    clone = copy.deepcopy(src)
    clone["n"] = n
    _reseal(two, clone, _answer(one, src))
    two["questions"][n - 1] = clone
    _save(d, 2, two)
    assert any("repeats the decision used on day 1" in p for p in _problems(sandbox))


def test_catches_the_same_trade_from_the_other_chair(sandbox):
    d, _ = sandbox
    one, two = _load(d, 1), _load(d, 2)
    src = _first(one, "trade")
    dst = _first(two, "trade")
    ans = _answer(one, src)
    ans["id"] = ans["id"].split("-")[0] + "-ZZZ"
    clone = copy.deepcopy(src)
    clone["n"] = dst["n"]
    _reseal(two, clone, ans)
    two["questions"][dst["n"] - 1] = clone
    _save(d, 2, two)
    assert any("repeats" in p for p in _problems(sandbox))


def test_catches_a_missing_question_and_a_gap_in_the_days(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    day["questions"].pop()
    _save(d, 1, day)
    (d / "0004.json").unlink()
    found = _problems(sandbox)
    assert any("9 questions" in p for p in found)
    assert any("no gaps" in p or "index.json" in p for p in found)


def test_catches_a_prospect_card_that_says_too_much(sandbox):
    """Every prospect card has the one shape: an extra detail on one would be a tell."""
    d, _ = sandbox
    for n in range(1, 6):
        day = _load(d, n)
        for q in day["questions"]:
            for c in q.get("get", []) + q.get("give", []) + ([q["player"]] if "player" in q else []):
                if c["type"] == "prospect":
                    c["club"] = "somewhere"
                    _save(d, n, day)
                    assert any("one shape" in p for p in _problems(sandbox))
                    return
    pytest.skip("no prospect in the first five days")


def test_catches_not_a_number_and_a_lopsided_day(sandbox):
    d, _ = sandbox
    day = _load(d, 1)
    for q in day["questions"]:
        ans = _answer(day, q)
        ans["verdict"] = 0
        ans["memo"]["verdict"] = "Do it"
        ans["net"] = float("nan") if q["n"] == 1 else ans["net"]
        _reseal(day, q, ans)
    _save(d, 1, day)
    found = _problems(sandbox)
    assert any("all one way" in p for p in found)
    assert any("not-a-number" in p for p in found)


def test_catches_ledger_drift(sandbox):
    d, lp = sandbox
    ledger = json.loads(lp.read_text())
    ledger["days"]["3"][0] = "T1-XXX"
    lp.write_text(json.dumps(ledger))
    assert any("ledger" in p for p in _problems(sandbox))


# ------------------------------------------------------------------ the builder
def test_build_is_deterministic_and_matches_the_files(tmp_path):
    """Same pool in, same bytes out; and the committed files are what the builder writes today."""
    from pipeline import days, pool
    if not pool.OUT.exists():
        pytest.skip("the question pool has not been built")
    a, b = tmp_path / "a", tmp_path / "b"
    days.build(out_dir=a, ledger_path=tmp_path / "la.json", quiet=True)
    days.build(out_dir=b, ledger_path=tmp_path / "lb.json", quiet=True)
    names = sorted(p.name for p in a.iterdir())
    assert names == sorted(p.name for p in b.iterdir())
    for name in names:
        assert (a / name).read_bytes() == (b / name).read_bytes(), name
    if json.loads(LEDGER.read_text()).get("locked_through", 0) == 0:
        assert names == sorted(p.name for p in DAYS.iterdir() if p.suffix == ".json")
        for name in names:
            assert (a / name).read_bytes() == (DAYS / name).read_bytes(), f"{name} is stale: run python -m pipeline.days"


def test_locked_days_never_change(tmp_path, monkeypatch):
    """Once days are published (locked), a rebuild keeps exactly their questions, even if the pool changes."""
    from pipeline import days, pool
    if not pool.OUT.exists():
        pytest.skip("the question pool has not been built")
    everything = pool.load()
    ledger = json.loads(LEDGER.read_text())
    locked = {int(k): v for k, v in ledger["days"].items() if int(k) <= 7}
    # a changed pool: drop every third qualifying question that is NOT in the locked days
    keep_ids = {i for ids in locked.values() for i in ids}
    changed, n = [], 0
    for d in everything:
        if d.ok and d.id not in keep_ids:
            n += 1
            if n % 3 == 0:
                continue
        changed.append(d)
    qualifiers = [d for d in changed if d.grade is not None and (d.ok or d.id in keep_ids)]
    from pipeline import fit
    items = days.prepare(fit.load(), qualifiers)
    dealt = days.deal(items, locked, days.scored_per_day())
    for day, ids in locked.items():
        S, E = dealt[day]
        assert [it.d.id for it in S + E] == ids
    later = [it.d.id for day, (S, E) in dealt.items() if day > 7 for it in S + E]
    assert not set(later) & keep_ids                                # nothing published is ever dealt again
    assert len(later) == len(set(later))
