"""Download what was publicly on record about minor leaguers: who they are, how they
were drafted, and their minor-league seasons.

Run:  python -m pipeline.fetch_prospects            (skips files already present)
      python -m pipeline.fetch_prospects --force    (re-download everything)
      python -m pipeline.fetch_prospects --limit 500   (stop after 500 new player files; run again to resume)

Why this exists: the transaction file gives nothing but a name for a player who never
reached the majors, so a traded prospect could only be shown as an "unknown". These two
sources cover every professional player, whether or not he later made it:

  data/raw/chadwick/people-0.csv ... people-f.csv
      The Chadwick Baseball Bureau register: one row per person in professional baseball,
      with date of birth, first and last professional season, and identifiers in other
      systems. Open Data Commons Attribution License (credit required).
      https://github.com/chadwickbureau/register

  data/raw/mlbam/draft/<year>.json           every amateur draft pick, 1965 on
  data/raw/mlbam/teams/<season>.json         minor-league clubs and their parent club
  data/raw/mlbam/people/<id>_person.json     one player's record (position, bats/throws)
  data/raw/mlbam/people/<id>_hitting.json    his minor-league seasons, by club and level
  data/raw/mlbam/people/<id>_pitching.json
  data/raw/mlbam/people/<id>_fielding.json   the positions he played, by club and season
  data/raw/mlbam/seasons/<group>_<level>_<season>.json.gz
      every player's season totals at one minor-league level (group: hitting, pitching or
      fielding; level: 11 Triple-A, 12 Double-A, 13 High-A, 14 Single-A, 15 short-season,
      16 Rookie), 1988 to 2019. The service has nothing before 1988, and there was no
      minor-league season in 2020. These are what the prospect ratings are fitted on:
      every minor leaguer, not only the ones who were traded.
      In 2019 only, the service files the Appalachian and Pioneer leagues under a seventh
      level code, 5442 ("Rookie Advanced"); those three files and that level's clubs
      (teams/rookie_advanced_2019.json, _2020.json) are fetched too.
  data/raw/mlbam/league_seasons/<group>_<level>_<league>_<season>.json.gz   (+ INDEX.json)
      the same totals asked for ONE LEAGUE at a time (hitting and pitching). Needed because
      a whole-level answer adds a player's clubs at that level together even when they were
      in different leagues (a man who played in both Triple-A leagues gets one row, filed
      under one of them); asked league by league, each league's row is exact. One file per
      league-season that the whole-level files hold a row for; INDEX.json lists them and is
      written only when every one has arrived.
  data/raw/mlbam/gamelogs/<id>_<season>_<group>.json
      one player's minor-league season GAME BY GAME, each game with its date (group: hitting,
      pitching or fielding). Fetched for every minor leaguer moved DURING a season from the
      1991 season on, for that season only. Needed because a season total carries no dates:
      "his line with the club he left" turned out to include games played after the move in
      a few cases, and only dated games can say what was on record that morning. The service
      has game-by-game lines from the 2005 season on and none before (the earlier files are
      fetched all the same, so that the hole is on disk and can be counted).
  data/raw/mlbam/people_bulk/<n>.json.gz
      the same one-player record as <id>_person.json, 500 players to a request, for EVERY
      minor leaguer in the season files and every draft pick (about 82,000 people). Needed
      so that any minor leaguer, traded or not, can be described the same way (position,
      bats/throws, birth date) when the ratings are fitted.
      MLB's public stats service (statsapi.mlb.com). Every response carries MLB Advanced
      Media's copyright notice and a pointer to its terms of use. This is a LAUNCH RISK
      of the same kind as the WAR files: see README.md. Everything read from these files
      goes through pipeline/prospects.py, so another source can be swapped in.

Season-by-club files are fetched only for players the game can ask about: minor leaguers
in a trade, and Rule 5 picks. Requests are spaced out and the script can be stopped and resumed.
"""
from __future__ import annotations

import argparse
import csv
import functools
import gzip
import json
import re
import sys
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
CHADWICK = RAW / "chadwick"
MLBAM = RAW / "mlbam"

REGISTER_URL = "https://raw.githubusercontent.com/chadwickbureau/register/{ref}/data/people-{h}.csv"
REGISTER_REF = "master"          # the copy fetched is fingerprinted in data/raw/MANIFEST.json
API = "https://statsapi.mlb.com/api/v1"
FIRST_DRAFT, LAST_DRAFT = 1965, 2020
FIRST_TEAMS, LAST_TEAMS = 1969, 2021
FIRST_STATS, LAST_STATS = 1988, 2019     # the service holds minor-league seasons from 1988; none was played in 2020
LEVELS = (11, 12, 13, 14, 15, 16)        # Triple-A, Double-A, High-A, Single-A, short-season, Rookie
GROUPS = ("hitting", "pitching", "fielding")
ROOKIE_ADVANCED = 5442                   # in 2019 only, the Appalachian and Pioneer leagues sit under this code
EXTRA_SEASONS = ((ROOKIE_ADVANCED, 2019),)          # (level, season) files beyond LEVELS x FIRST_STATS..LAST_STATS
EXTRA_TEAMS = ((ROOKIE_ADVANCED, 2019), (ROOKIE_ADVANCED, 2020))
BULK = 500                               # people per request in the everybody-at-once person files
PAGE = 5000                              # rows per request; bigger answers are fetched in pages and joined
UA = {"User-Agent": "Mozilla/5.0 (compatible; baseball-research-fetch/1.0)"}
WORKERS = 4                      # a few requests a second: this is somebody else's server
PAUSE = 0.2


def _get(url: str, tries: int = 4) -> bytes:
    last = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as resp:
                return resp.read()
        except Exception as exc:
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"DOWNLOAD BLOCKED OR FAILED: {url}\n  {last}")


def _save(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


# ------------------------------------------------------------------ the register
def fetch_register(force: bool) -> None:
    for h in "0123456789abcdef":
        out = CHADWICK / f"people-{h}.csv"
        if out.exists() and not force:
            continue
        print(f"Chadwick register people-{h}.csv")
        _save(out, _get(REGISTER_URL.format(ref=REGISTER_REF, h=h)))


@functools.lru_cache(maxsize=None)
def register() -> list:
    """Every row of the register as a dict (about half a million people)."""
    rows = []
    for path in sorted(CHADWICK.glob("people-*.csv")):
        with open(path, encoding="utf-8", newline="") as fh:
            rows.extend(csv.DictReader(fh))
    if not rows:
        raise SystemExit("The Chadwick register is missing: run python -m pipeline.fetch_prospects")
    return rows


def norm_name(s: str) -> str:
    """A name with accents, case, punctuation and Jr./III removed, for matching only."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", s)).strip()


@functools.lru_cache(maxsize=None)
def _register_index() -> tuple:
    by_bbref, by_name = {}, {}
    for x in register():
        if x["key_bbref"]:
            by_bbref[x["key_bbref"]] = x
        if not x["pro_played_first"]:
            continue
        last = norm_name(x["name_last"])
        given = norm_name(x["name_given"]).split(" ")[0] if x["name_given"] else ""
        for first in {norm_name(x["name_first"]), norm_name(x["name_nick"]), given}:
            if first:
                by_name.setdefault((first, last), []).append(x)
    return by_bbref, by_name


def candidates(name: str, bbref_id: str | None, year: int) -> list:
    """Register rows that could be this minor leaguer in `year`.

    With a Baseball-Reference id (a player who later reached the majors) the answer is
    exact. With only a name: everyone of that name who was a professional that year and
    had not yet played in the majors. Several rows = the name is ambiguous; the caller
    settles it (pipeline/prospects.py checks which candidate played for the right club).
    """
    by_bbref, by_name = _register_index()
    if bbref_id:
        x = by_bbref.get(bbref_id)
        return [x] if x else []
    parts = norm_name(name).split(" ")
    if len(parts) < 2:
        return []
    found = by_name.get((parts[0], " ".join(parts[1:])), [])
    out = {}
    for x in found:
        first, last = int(x["pro_played_first"]), int(x["pro_played_last"])
        if first <= year <= last + 1 and not (x["mlb_played_first"] and int(x["mlb_played_first"]) < year):
            out[x["key_uuid"]] = x
    return list(out.values())


# ------------------------------------------------------------------ who to fetch
def universe() -> list:
    """Every minor leaguer the game could show: [{name, pid, date, from_team, to_team, why}].

    pid is the Lahman id for a player who later reached the majors, else None."""
    from . import market, moves
    out = []
    for tr in moves.trades():
        for a in tr.assets:
            if a.kind == "minor":
                out.append(dict(name=a.name, pid=a.pid, date=tr.date, from_team=a.from_team, to_team=a.to_team,
                                why=f"trade {tr.tid}"))
    picks = market.rule5_picks()
    picks = picks[(picks.date.dt.year >= 1969) & (picks.date.dt.year <= 2020)]
    from . import players
    book = players.book()
    for r in picks.itertuples(index=False):
        out.append(dict(name=book.name(r.pid), pid=r.pid, date=r.date, from_team=r.from_team, to_team=r.team,
                        why=f"rule 5 {r.tid}"))
    return out


def wanted_ids() -> list:
    """MLB ids of every register row that could be one of the universe's players, plus the
    players pipeline/prospects.py identified some other way (a name the register could not
    settle, found on the roster of the right club's affiliates or in its draft lists)."""
    from . import sources
    people = sources.people()
    bbref = dict(zip(people.pid, people.bbref_id))
    ids = set()
    for u in universe():
        for x in candidates(u["name"], bbref.get(u["pid"]) if u["pid"] else None, u["date"].year):
            if x["key_mlbam"]:
                ids.add(int(x["key_mlbam"]))
    from . import prospects
    ids.update(prospects.found_ids())
    return sorted(ids)


# ------------------------------------------------------------------ MLB's stats service
def fetch_drafts(force: bool) -> None:
    for year in range(FIRST_DRAFT, LAST_DRAFT + 1):
        out = MLBAM / "draft" / f"{year}.json"
        if out.exists() and not force:
            continue
        print(f"draft {year}")
        _save(out, _get(f"{API}/draft/{year}"))
        time.sleep(PAUSE)


def fetch_teams(force: bool) -> None:
    for season in range(FIRST_TEAMS, LAST_TEAMS + 1):
        out = MLBAM / "teams" / f"{season}.json"
        if out.exists() and not force:
            continue
        print(f"minor-league clubs {season}")
        _save(out, _get(f"{API}/teams?sportIds=11,12,13,14,15,16&season={season}"))
        time.sleep(PAUSE)
    for level, season in EXTRA_TEAMS:
        out = extra_teams_file(level, season)
        if out.exists() and not force:
            continue
        print(f"minor-league clubs {season}, level {level}")
        _save(out, _get(f"{API}/teams?sportIds={level}&season={season}"))
        time.sleep(PAUSE)


def extra_teams_file(level: int, season: int) -> Path:
    if level != ROOKIE_ADVANCED:
        raise ValueError(level)
    return MLBAM / "teams" / f"rookie_advanced_{season}.json"


def _player_files(pid: int) -> dict:
    base = MLBAM / "people"
    return {
        base / f"{pid}_person.json": f"{API}/people/{pid}",
        base / f"{pid}_hitting.json": f"{API}/people/{pid}/stats?stats=yearByYear&leagueListId=milb_all&group=hitting",
        base / f"{pid}_pitching.json": f"{API}/people/{pid}/stats?stats=yearByYear&leagueListId=milb_all&group=pitching",
        base / f"{pid}_fielding.json": f"{API}/people/{pid}/stats?stats=yearByYear&leagueListId=milb_all&group=fielding",
    }


def _fetch_player(pid: int) -> str | None:
    try:
        for path, url in _player_files(pid).items():
            if not path.exists():
                _save(path, _get(url))
                time.sleep(PAUSE)
        return None
    except Exception as exc:          # one bad player must not stop the run; it is reported at the end
        return f"{pid}: {exc}"


def fetch_people(ids: list, force: bool, limit: int | None) -> None:
    todo = [p for p in ids if force or any(not f.exists() for f in _player_files(p))]
    if limit:
        todo = todo[:limit]
    print(f"players: {len(ids)} wanted, {len(todo)} to fetch")
    if force:
        for p in todo:
            for f in _player_files(p):
                f.unlink(missing_ok=True)
    failed, done = [], 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for err in pool.map(_fetch_player, todo):
            done += 1
            if err:
                failed.append(err)
            if done % 250 == 0:
                print(f"  {done} of {len(todo)}", flush=True)
    if failed:
        print(f"{len(failed)} players failed (run again to retry):")
        for f in failed[:20]:
            print("  ", f)


# ------------------------------------------------------------------ whole seasons, every player
def season_file(group: str, level: int, season: int) -> Path:
    return MLBAM / "seasons" / f"{group}_{level}_{season}.json.gz"


def season_keys() -> list:
    """(group, level, season) of every whole-season file there should be."""
    keys = [(g, lv, yr) for yr in range(FIRST_STATS, LAST_STATS + 1) for lv in LEVELS for g in GROUPS]
    return keys + [(g, lv, yr) for lv, yr in EXTRA_SEASONS for g in GROUPS]


def bulk_file(bucket: int) -> Path:
    return MLBAM / "people_bulk" / f"{bucket:05d}.json.gz"


def fetch_roster(force: bool) -> None:
    """One-player records for every minor leaguer and every draft pick, BULK ids to a request.

    Each file holds the ids whose number // BULK is the file's name, the service's answer, and
    the list of ids that were asked for (so a later run can tell when a new id is missing)."""
    from . import prospects
    buckets: dict = {}
    for pid in prospects.roster_ids():
        buckets.setdefault(pid // BULK, []).append(pid)
    todo = []
    for b, ids in sorted(buckets.items()):
        out = bulk_file(b)
        if out.exists() and not force:
            try:
                asked = set(json.loads(gzip.decompress(out.read_bytes())).get("asked", []))
            except Exception:
                asked = set()
            if set(ids) <= asked:
                continue
        todo.append((b, sorted(ids)))
    print(f"person records: {sum(len(v) for v in buckets.values())} people in {len(buckets)} files, {len(todo)} files to fetch")
    for n, (b, ids) in enumerate(todo, 1):
        page = json.loads(_get(f"{API}/people?personIds={','.join(str(i) for i in ids)}"))
        page["asked"] = ids
        _save(bulk_file(b), gzip.compress(json.dumps(page).encode("utf-8"), mtime=0))
        if n % 100 == 0:
            print(f"  {n} of {len(todo)}", flush=True)
        time.sleep(PAUSE)


def _all_pages(url: str) -> bytes:
    """Every row of a season-totals answer, as one gzipped file (the service sends at most
    PAGE rows at a time; the pages are joined)."""
    first, splits, total = None, [], 0
    while True:
        page = json.loads(_get(f"{url}&offset={len(splits)}"))
        blocks = page.get("stats") or []
        if first is None:
            first = page
        if not blocks:
            break
        total = blocks[0].get("totalSplits", 0)
        got = blocks[0].get("splits", [])
        splits.extend(got)
        if len(splits) >= total or not got:
            break
        time.sleep(PAUSE)
    if len(splits) != total:
        raise RuntimeError(f"INCOMPLETE ANSWER: {url}\n  the service says {total} rows but sent {len(splits)}")
    if first.get("stats"):
        first["stats"][0]["splits"] = splits      # every page, joined into one file
    return gzip.compress(json.dumps(first).encode("utf-8"), mtime=0)


def fetch_seasons(force: bool) -> None:
    """One file per group, level and season: every player's totals at that level that year."""
    todo = [(g, lv, yr) for g, lv, yr in season_keys() if force or not season_file(g, lv, yr).exists()]
    print(f"season files: {len(todo)} to fetch")
    for n, (g, lv, yr) in enumerate(todo, 1):
        url = f"{API}/stats?stats=season&group={g}&sportId={lv}&season={yr}&playerPool=ALL&limit={PAGE}"
        _save(season_file(g, lv, yr), _all_pages(url))
        if n % 50 == 0:
            print(f"  {n} of {len(todo)}", flush=True)
        time.sleep(PAUSE)


# ------------------------------------------------------------------ whole seasons, one league at a time
LEAGUE_GROUPS = ("hitting", "pitching")
LEAGUE_INDEX = MLBAM / "league_seasons" / "INDEX.json"


def league_season_file(group: str, level: int, league: int, season: int) -> Path:
    return MLBAM / "league_seasons" / f"{group}_{level}_{league}_{season}.json.gz"


def league_season_keys() -> list:
    """(group, level, league, season) of every league-season the whole-level files hold a row
    for. `level` is the service's own code, the one the whole-level file was asked for."""
    keys = set()
    for g, lv, yr in season_keys():
        if g not in LEAGUE_GROUPS:
            continue
        path = season_file(g, lv, yr)
        if not path.exists():
            raise RuntimeError(f"MISSING: {path} (run python -m pipeline.fetch_prospects --only seasons)")
        for block in json.loads(gzip.decompress(path.read_bytes())).get("stats", []):
            for s in block.get("splits", []):
                league = (s.get("league") or {}).get("id")
                if league:
                    keys.add((g, lv, int(league), yr))
    return sorted(keys)


def _fetch_league_season(key: tuple) -> str | None:
    g, lv, league, yr = key
    url = (f"{API}/stats?stats=season&group={g}&sportId={lv}&leagueIds={league}&season={yr}"
           f"&playerPool=ALL&limit={PAGE}")
    try:
        _save(league_season_file(g, lv, league, yr), _all_pages(url))
        time.sleep(PAUSE)
        return None
    except Exception as exc:
        return str(exc)


def fetch_league_seasons(force: bool) -> None:
    """The season totals again, one league at a time (see the notes at the top)."""
    keys = league_season_keys()
    todo = [k for k in keys if force or not league_season_file(*k).exists()]
    print(f"league-season files: {len(keys)} wanted, {len(todo)} to fetch")
    failed, done = [], 0
    with ThreadPoolExecutor(max_workers=2) as pool:      # big answers: two at a time is plenty
        for err in pool.map(_fetch_league_season, todo):
            done += 1
            if err:
                failed.append(err)
            if done % 100 == 0:
                print(f"  {done} of {len(todo)}", flush=True)
    if failed:
        raise RuntimeError(f"{len(failed)} league-season files failed; the first:\n{failed[0]}")
    _save(LEAGUE_INDEX, json.dumps([list(k) for k in keys]).encode("utf-8"))


# ------------------------------------------------------------------ dated games, one player-season at a time
FIRST_GAMELOG = 2005             # the service has game-by-game lines from this minor-league season on
GAMELOG_GROUPS = ("hitting", "pitching", "fielding")
GAMELOG_WORKERS = 6              # each answer takes over a second to arrive: about three small requests a second
GAMELOG_PAUSE = 0.3


def gamelog_file(pid: int, season: int, group: str) -> Path:
    return MLBAM / "gamelogs" / f"{pid}_{season}_{group}.json"


def gamelog_keys() -> list:
    """(MLB id, season, group) of every game-by-game file there should be: each minor leaguer
    moved during a season of the stats era, for that season. Fielding only from FIRST_GAMELOG
    (the service has no fielding rows of any kind before it)."""
    from . import prospects
    return [(pid, season, g) for pid, season in prospects.gamelog_wanted() for g in GAMELOG_GROUPS
            if g != "fielding" or season >= FIRST_GAMELOG]


def _fetch_gamelog(key: tuple) -> str | None:
    pid, season, group = key
    url = f"{API}/people/{pid}/stats?stats=gameLog&leagueListId=milb_all&group={group}&season={season}"
    try:
        data = _get(url)
        json.loads(data)                              # a truncated answer must not be saved
        _save(gamelog_file(pid, season, group), data)
        time.sleep(GAMELOG_PAUSE)
        return None
    except Exception as exc:
        return str(exc)


def fetch_gamelogs(force: bool) -> None:
    """Game-by-game lines for the season in which each minor leaguer was moved (see the notes
    at the top)."""
    keys = gamelog_keys()
    todo = [k for k in keys if force or not gamelog_file(*k).exists()]
    print(f"game-by-game files: {len(keys)} wanted, {len(todo)} to fetch")
    failed, done = [], 0
    with ThreadPoolExecutor(max_workers=GAMELOG_WORKERS) as pool:
        for err in pool.map(_fetch_gamelog, todo):
            done += 1
            if err:
                failed.append(err)
            if done % 250 == 0:
                print(f"  {done} of {len(todo)}", flush=True)
    if failed:
        raise RuntimeError(f"{len(failed)} game-by-game files failed; the first:\n{failed[0]}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--force", action="store_true", help="re-download files that already exist")
    ap.add_argument("--limit", type=int, default=None, help="fetch at most this many players, then stop")
    ap.add_argument("--only", choices=("register", "drafts", "teams", "people", "seasons", "roster", "gamelogs"),
                    default=None,
                    help="fetch just one part")
    args = ap.parse_args(argv)
    want = lambda part: args.only in (None, part)
    try:
        if want("register"):
            fetch_register(args.force)
        if want("drafts"):
            fetch_drafts(args.force)
        if want("teams"):
            fetch_teams(args.force)
        if want("seasons"):
            fetch_seasons(args.force)
            fetch_league_seasons(args.force)
        if want("roster"):
            fetch_roster(args.force)
        if want("people"):
            fetch_people(wanted_ids(), args.force, args.limit)
        if want("gamelogs"):
            fetch_gamelogs(args.force)
    except RuntimeError as exc:
        raise SystemExit(
            f"\n{exc}\nFetch this file by hand and place it as described in README.md "
            "('If a download is blocked'), then re-run.")
    from . import fetch
    fetch.write_manifest()
    print("done")


if __name__ == "__main__":
    main(sys.argv[1:])
