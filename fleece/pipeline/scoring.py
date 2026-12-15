"""The game's rules in Python: scoring, titles, the share string, sealing, streaks.

This is a line-for-line mirror of site/js/core.js, which is what the browser runs.
tests/test_scoring_parity.py runs both on the same inputs (thousands of cases) and
fails if they ever disagree, so the rules cannot drift apart.

The numbers themselves (7/4/1/0, +3, the titles, the result weight) are read from
site/config.json: change them there, in one place.
"""
from __future__ import annotations

import base64
import copy
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "site" / "config.json"

SQUARES = {"green": "\U0001F7E9", "yellow": "\U0001F7E8", "orange": "\U0001F7E7", "red": "\U0001F7E5"}
TAG_TEXT = {
    "good_worked": "Good call that worked",
    "good_bad_beat": "Good call, bad beat",
    "bad_got_away": "Bad call that got away with it",
    "bad_burned": "Bad call that burned",
    "good_push": "Good call, result a wash",
    "bad_push": "Bad call, result a wash",
    "no_call": "No call made",
}


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def js_round(x: float) -> int:
    """JavaScript's Math.round: halves go up (Python's round() sends them to the even number)."""
    import math
    return int(math.floor(x + 0.5))


# ---------------------------------------------------------------- scoring
def call_points(call, verdict: int, cfg: dict) -> int:
    """call and verdict are 0..3 (Do it, Lean yes, Lean no, Walk away). call may be None."""
    if call is None:
        return 0
    return cfg["call_points"][abs(call - verdict)]


def factor_points(factor, key_factors: list, cfg: dict) -> int:
    return cfg["factor_points"] if (factor and factor in key_factors) else 0


def is_yes(call_or_verdict: int) -> bool:
    return call_or_verdict <= 1


def result_went_my_way(call, result_sign: int) -> bool:
    """result_sign: +1 the move worked for the club that made it, -1 it did not, 0 a wash."""
    if call is None or result_sign == 0:
        return False
    return result_sign > 0 if is_yes(call) else result_sign < 0


def outcome_tag(call, verdict: int, result_sign: int) -> str:
    if call is None:
        return "no_call"
    good = is_yes(call) == is_yes(verdict)
    if result_sign == 0:
        return "good_push" if good else "bad_push"
    lucky = result_went_my_way(call, result_sign)
    if good and lucky:
        return "good_worked"
    if good and not lucky:
        return "good_bad_beat"
    if not good and lucky:
        return "bad_got_away"
    return "bad_burned"


def question_score(call, factor, answer: dict, cfg: dict) -> float:
    """Points for one question, out of 10. Process only unless result_weight is raised."""
    top = cfg["call_points"][0] + cfg["factor_points"]
    process = call_points(call, answer["verdict"], cfg) + factor_points(factor, answer["key"], cfg)
    w = cfg.get("result_weight") or 0
    if not w:
        return process
    result = top if result_went_my_way(call, answer["result"]) else 0
    return js_round(((1 - w) * process + w * result) * 10) / 10


def day_score(points: list, cfg: dict) -> int:
    top = (cfg["call_points"][0] + cfg["factor_points"]) * len(points)
    total = 0.0
    for p in points:          # plain left-to-right addition, exactly as the browser does it
        total = total + p     # (Python's built-in sum() corrects rounding error, so it can differ in the last digit)
    return js_round(total / top * 100) if top else 0


def gm_title(score: float, cfg: dict) -> str:
    for t in cfg["titles"]:
        if score >= t["min"]:
            return t["title"]
    return cfg["titles"][-1]["title"]


def display_points(points: float, n_scored: int, cfg: dict) -> float:
    """A question's points on the day's 100 scale: with five scored, 7/4/1/0 + 3 shows as 14/8/2/0 + 6."""
    top = cfg["call_points"][0] + cfg["factor_points"]
    if not n_scored:
        return 0
    return js_round(points * 100 / (top * n_scored) * 10) / 10


# ---------------------------------------------------------------- share string
def square(call_pts: float, cfg: dict) -> str:
    """The share square says how close the CALL was, nothing else: dead on, a step off, two, three or no call."""
    cp = cfg["call_points"]
    if call_pts >= cp[0]:
        return SQUARES["green"]
    if call_pts >= cp[1]:
        return SQUARES["yellow"]
    if call_pts >= cp[2] and call_pts > 0:
        return SQUARES["orange"]
    return SQUARES["red"]


def toughest(call_pts: list, factor_hits: list) -> int:
    """The scored question (1-based) the player did worst on; the later one on a tie."""
    best, k = None, 0
    for i, (c, f) in enumerate(zip(call_pts, factor_hits)):
        v = c + (1 if f else 0) * 0.5
        if best is None or v <= best:
            best, k = v, i + 1
    return k


def share_string(day_number: int, score: int, title: str, call_pts: list, factor_hits: list, bad_beats: int,
                 cfg: dict, url: str | None = None, today: bool = True) -> str:
    row = "".join(square(p, cfg) for p in call_pts)
    lines = [f"FLEECED #{day_number}  {score}/100", title, row,
             f"Reasons: {sum(1 for f in factor_hits if f)}/{len(factor_hits)}",
             *([f"Bad beats: {bad_beats}"] if bad_beats > 0 else []),
             f"Toughest: #{toughest(call_pts, factor_hits)}"]
    if url:
        lines.append(url if today else f"{url}?day={day_number}")
    return "\n".join(lines)


# ---------------------------------------------------------------- dates
def days_between(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def add_days(d: str, n: int) -> str:
    return (date.fromisoformat(d) + timedelta(days=n)).isoformat()


def day_number(launch_date: str, today: str) -> int:
    """Day 1 is the launch date (both are Eastern calendar dates, yyyy-mm-dd)."""
    return days_between(launch_date, today) + 1


# ---------------------------------------------------------------- sealing (light obfuscation only)
def _key_bytes(seed: str) -> bytes:
    h = 2166136261
    for ch in seed:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    out = bytearray(64)
    for i in range(64):
        h ^= (h << 13) & 0xFFFFFFFF
        h ^= h >> 17
        h ^= (h << 5) & 0xFFFFFFFF
        out[i] = h & 255
    return bytes(out)


def seal(obj, seed: str) -> str:
    """Hide an answer from a casual "view source". Not security: anyone determined can undo it."""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    key = _key_bytes(seed)
    return base64.b64encode(bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))).decode("ascii")


def unseal(blob: str, seed: str):
    raw = base64.b64decode(blob)
    key = _key_bytes(seed)
    return json.loads(bytes(b ^ key[i % len(key)] for i, b in enumerate(raw)).decode("utf-8"))


def seal_seed(day: int, q: int) -> str:
    return f"fleeced/{day}/{q}"


# ---------------------------------------------------------------- lifetime stats and streaks
def empty_stats() -> dict:
    return {"played": 0, "totalScore": 0, "best": 0, "streak": 0, "maxStreak": 0, "lastDay": None,
            "luck": 0, "luckOf": 0, "titles": {}, "history": {}}


def record_day(stats: dict | None, day: str, score: int, title: str, luck: int, luck_of: int) -> dict:
    """Record a finished day. `day` is the Eastern date of the set that was played."""
    s = copy.deepcopy(stats) if stats else empty_stats()
    if day in s["history"]:
        return s
    consecutive = bool(s["lastDay"]) and days_between(s["lastDay"], day) == 1
    s["streak"] = s["streak"] + 1 if consecutive else 1
    s["maxStreak"] = max(s["maxStreak"], s["streak"])
    s["lastDay"] = day
    s["played"] += 1
    s["totalScore"] += score
    s["best"] = max(s["best"], score)
    s["luck"] += luck
    s["luckOf"] += luck_of
    s["titles"][title] = s["titles"].get(title, 0) + 1
    s["history"][day] = {"score": score, "title": title, "luck": luck, "luckOf": luck_of}
    return s


def live_streak(stats: dict | None, today: str) -> int:
    """The streak is alive only if the last finished day was today or yesterday."""
    if not stats or not stats.get("lastDay"):
        return 0
    return stats["streak"] if days_between(stats["lastDay"], today) <= 1 else 0
