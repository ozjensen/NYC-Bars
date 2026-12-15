"""The game's rules, spelled out as examples. If a rule changes, a test here should change with it."""
import pytest

from pipeline import scoring

CFG = scoring.load_config()
ANSWER = {"verdict": 1, "key": ["age", "price"], "result": -1}      # sharp call: Lean yes; the move burned


def test_config_is_the_owners_spec():
    assert CFG["calls"] == ["Do it", "Lean yes", "Lean no", "Walk away"]
    assert CFG["call_points"] == [7, 4, 1, 0]          # match, one step off, two off, three off
    assert CFG["factor_points"] == 3
    assert CFG["result_weight"] == 0                   # results do not count by default: one weight to raise later
    assert CFG["shot_clock_seconds"] == 0              # the owner removed the shot clock
    assert CFG["questions_per_day"] == 10
    assert [t["title"] for t in CFG["titles"]] == ["Executive of the Year", "GM", "Assistant GM", "Scout", "Intern", "Fired"]
    assert CFG["timezone"] == "America/New_York"


@pytest.mark.parametrize("call,verdict,points", [
    (0, 0, 7), (1, 1, 7), (2, 2, 7), (3, 3, 7),
    (0, 1, 4), (1, 0, 4), (2, 3, 4), (1, 2, 4),
    (0, 2, 1), (3, 1, 1),
    (0, 3, 0), (3, 0, 0),
    (None, 2, 0),
])
def test_call_points(call, verdict, points):
    assert scoring.call_points(call, verdict, CFG) == points


def test_factor_points_accepts_either_close_factor():
    assert scoring.factor_points("age", ["age", "price"], CFG) == 3
    assert scoring.factor_points("price", ["age", "price"], CFG) == 3
    assert scoring.factor_points("risk", ["age", "price"], CFG) == 0
    assert scoring.factor_points(None, ["age"], CFG) == 0


def test_question_is_out_of_ten_and_results_do_not_count():
    assert scoring.question_score(1, "age", ANSWER, CFG) == 10
    assert scoring.question_score(1, "risk", ANSWER, CFG) == 7
    assert scoring.question_score(3, "age", ANSWER, CFG) == 1 + 3
    # the move burned in real life; saying "no" was the wrong process and earns nothing extra for being lucky
    assert scoring.question_score(2, None, ANSWER, CFG) == 4


def test_result_weight_is_one_dial():
    cfg = dict(CFG, result_weight=0.5)
    # perfect process (10) but the result went against the call (0): halfway
    assert scoring.question_score(1, "age", ANSWER, cfg) == 5.0
    # wrong side by two steps (1 point, no factor) but the result went the player's way (10)
    assert scoring.question_score(3, None, ANSWER, cfg) == 5.5   # (1 + 10) / 2
    cfg = dict(CFG, result_weight=1)
    assert scoring.question_score(1, "age", ANSWER, cfg) == 0
    assert scoring.question_score(3, None, ANSWER, cfg) == 10


def test_day_score_and_titles():
    assert scoring.day_score([10] * 10, CFG) == 100
    assert scoring.day_score([0] * 10, CFG) == 0
    assert scoring.day_score([7] * 10, CFG) == 70
    assert scoring.day_score([10, 7, 4, 1, 0, 10, 7, 4, 1, 0], CFG) == 44
    for score, title in [(100, "Executive of the Year"), (90, "Executive of the Year"), (89, "GM"), (78, "GM"),
                         (77, "Assistant GM"), (66, "Assistant GM"), (65, "Scout"), (54, "Scout"),
                         (53, "Intern"), (40, "Intern"), (39, "Fired"), (0, "Fired")]:
        assert scoring.gm_title(score, CFG) == title


@pytest.mark.parametrize("call,verdict,result,tag", [
    (0, 1, 1, "good_worked"),        # said yes, sharp call was yes, it worked
    (1, 0, -1, "good_bad_beat"),     # said yes, sharp call was yes, it burned
    (0, 3, 1, "bad_got_away"),       # said yes against the sharp call, got lucky
    (1, 2, -1, "bad_burned"),        # said yes against the sharp call, and it burned
    (3, 2, -1, "good_worked"),       # said no, sharp call was no, the move did burn the club that made it
    (2, 3, 1, "good_bad_beat"),      # said no correctly, but the move worked out anyway
    (3, 0, -1, "bad_got_away"),      # said no against the sharp call, and the move happened to burn
    (2, 1, 1, "bad_burned"),         # said no against the sharp call, and missed out
    (0, 0, 0, "good_push"), (3, 0, 0, "bad_push"), (None, 0, 1, "no_call"),
])
def test_the_four_reveal_tags(call, verdict, result, tag):
    assert scoring.outcome_tag(call, verdict, result) == tag
    assert tag in scoring.TAG_TEXT


def test_share_string_has_no_spoilers():
    s = scoring.share_string(12, 74, "Assistant GM", [7, 4, 1, 0, 7], [True, False, True, False, False], 2, CFG,
                             url="https://example.com")
    lines = s.split("\n")
    assert lines[0] == "FLEECED #12  74/100"
    assert lines[1] == "Assistant GM"
    assert len(lines[2]) == 5 and set(lines[2]) <= set(scoring.SQUARES.values())
    assert lines[2] == "🟩🟨🟧🟥🟩"
    assert lines[3:6] == ["Reasons: 2/5", "Bad beats: 2", "Toughest: #4"]
    assert lines[6] == "https://example.com"
    assert "Luck" not in s
    assert scoring.share_string(12, 74, "Assistant GM", [7], [True], 0, CFG, url="https://example.com",
                                today=False).endswith("https://example.com?day=12")


def test_share_string_without_bad_beats_says_nothing_of_them():
    """15 December review: "Bad beats: 0" was printed. The line shows only when there is one."""
    s = scoring.share_string(12, 74, "Assistant GM", [7, 4, 1, 0, 7], [True, False, True, False, False], 0, CFG,
                             url="https://example.com")
    assert "Bad beats" not in s
    assert s.split("\n")[3:5] == ["Reasons: 2/5", "Toughest: #4"]


def test_seal_round_trip_and_is_not_plain_text():
    obj = {"verdict": 2, "name": "José Ñandú", "why": ["a", "b"], "net": -1.25}
    blob = scoring.seal(obj, scoring.seal_seed(3, 7))
    assert "verdict" not in blob and "Jos" not in blob
    assert scoring.unseal(blob, scoring.seal_seed(3, 7)) == obj
    # the wrong day's key does not open it
    with pytest.raises(Exception):
        scoring.unseal(blob, scoring.seal_seed(4, 7))


def test_streaks_and_lifetime_stats():
    s = scoring.record_day(None, "2027-03-01", 70, "Assistant GM", 5, 9)
    s = scoring.record_day(s, "2027-03-02", 90, "Executive of the Year", 4, 10)
    assert (s["streak"], s["maxStreak"], s["played"], s["best"], s["totalScore"]) == (2, 2, 2, 90, 160)
    assert scoring.record_day(s, "2027-03-02", 10, "Fired", 0, 10) == s          # a day counts once
    assert scoring.live_streak(s, "2027-03-02") == 2
    assert scoring.live_streak(s, "2027-03-03") == 2                              # yesterday still counts
    assert scoring.live_streak(s, "2027-03-04") == 0                              # missed a day: streak is over
    s = scoring.record_day(s, "2027-03-05", 50, "Intern", 3, 8)
    assert (s["streak"], s["maxStreak"]) == (1, 2)
    assert s["luck"] == 12 and s["luckOf"] == 27
    assert s["titles"] == {"Assistant GM": 1, "Executive of the Year": 1, "Intern": 1}


def test_day_numbers():
    assert scoring.day_number("2027-01-01", "2027-01-01") == 1
    assert scoring.day_number("2027-01-01", "2027-01-31") == 31
    assert scoring.add_days("2027-02-28", 1) == "2027-03-01"
    assert scoring.days_between("2027-03-13", "2027-03-15") == 2     # across the spring clock change
