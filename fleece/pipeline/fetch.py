"""Download every raw source into data/raw/.

Run:  python -m pipeline.fetch            (skips files already present)
      python -m pipeline.fetch --force    (re-download everything)

Nothing in data/raw/ is committed to git. Each source keeps its own folder and
this script writes data/raw/MANIFEST.json (file sizes, SHA-256, fetch date) so a
later refresh can be compared against what the game was built from.

Sources (licences and required credits are in README.md):
  retrosheet/tran      Retrosheet transaction database (tranDB.zip)
  retrosheet/gamelogs  Retrosheet game logs, one file per season
  bref                 Baseball-Reference WAR files (daily-updated CSV)
  lahman               SABR Lahman Baseball Database, version 2025 (pinned)
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.cookiejar
import io
import json
import re
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

FIRST_GAMELOG_YEAR = 1966   # a few seasons before 1969 so "last season" context always exists
LAST_GAMELOG_YEAR = 2021

TRAN_URL = "https://www.retrosheet.org/transactions/tranDB.zip"
GAMELOG_URL = "https://www.retrosheet.org/gamelogs/gl{year}.zip"
BREF_URLS = {
    "war_daily_bat.txt": "https://www.baseball-reference.com/data/war_daily_bat.txt",
    "war_daily_pitch.txt": "https://www.baseball-reference.com/data/war_daily_pitch.txt",
}
# SABR hosts the Lahman database on Box as a shared folder of CSV files.
# This shared-folder id is the "Comma-delimited version" link on
# https://sabr.org/lahman-database/ for Version 2025 (released January 2, 2026).
# The 2026 release changes the schema; do not update this id without reading its readme.
LAHMAN_VERSION = "2025"
LAHMAN_BOX_HOST = "https://sabr.app.box.com"
LAHMAN_SHARED_NAME = "y1prhc795jk8zvmelfd3jq7tl389y6cd"
LAHMAN_EXPECTED = {
    "AllstarFull.csv", "Appearances.csv", "AwardsManagers.csv", "AwardsPlayers.csv",
    "AwardsShareManagers.csv", "AwardsSharePlayers.csv", "Batting.csv", "BattingPost.csv",
    "CollegePlaying.csv", "Fielding.csv", "FieldingOF.csv", "FieldingOFsplit.csv",
    "FieldingPost.csv", "HallOfFame.csv", "HomeGames.csv", "Managers.csv", "ManagersHalf.csv",
    "Parks.csv", "People.csv", "Pitching.csv", "PitchingPost.csv", "Salaries.csv", "Schools.csv",
    "SeriesPost.csv", "Teams.csv", "TeamsFranchises.csv", "TeamsHalf.csv", "readme2025.txt",
}

UA = "Mozilla/5.0 (compatible; baseball-research-fetch/1.0)"
_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))


def _get(url: str, tries: int = 4) -> bytes:
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with _opener.open(req, timeout=180) as resp:
                return resp.read()
        except Exception as exc:  # network errors: back off and retry
            last = exc
            time.sleep(2 * (attempt + 1))
    raise SystemExit(
        f"\nDOWNLOAD BLOCKED OR FAILED: {url}\n  {last}\n"
        "Fetch this file by hand and place it as described in README.md "
        "('If a download is blocked'), then re-run."
    )


def _save(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    print(f"  wrote {path.relative_to(RAW)}  ({len(data):,} bytes)")


def fetch_tran(force: bool) -> None:
    out = RAW / "retrosheet" / "tran"
    if (out / "tran.txt").exists() and not force:
        return
    print("Retrosheet transaction database")
    z = zipfile.ZipFile(io.BytesIO(_get(TRAN_URL)))
    for name in z.namelist():
        _save(out / Path(name).name, z.read(name))
    _save(RAW / "retrosheet" / "notice.txt", _get("https://www.retrosheet.org/notice.txt"))


def fetch_gamelogs(force: bool) -> None:
    out = RAW / "retrosheet" / "gamelogs"
    todo = [y for y in range(FIRST_GAMELOG_YEAR, LAST_GAMELOG_YEAR + 1)
            if force or not (out / f"gl{y}.txt").exists()]
    if not todo:
        return
    print(f"Retrosheet game logs ({todo[0]}-{todo[-1]})")
    for y in todo:
        z = zipfile.ZipFile(io.BytesIO(_get(GAMELOG_URL.format(year=y))))
        for name in z.namelist():
            _save(out / Path(name).name.lower(), z.read(name))
        time.sleep(0.5)  # be polite to a volunteer-run site


def fetch_bref(force: bool) -> None:
    out = RAW / "bref"
    for name, url in BREF_URLS.items():
        if (out / name).exists() and not force:
            continue
        print(f"Baseball-Reference {name}")
        _save(out / name, _get(url))
        time.sleep(3)


def _box_listing(page: int) -> dict[str, str]:
    html = _get(f"{LAHMAN_BOX_HOST}/s/{LAHMAN_SHARED_NAME}?page={page}").decode("utf-8", "replace")
    found: dict[str, str] = {}
    for m in re.finditer(r'"typedID":"f_(\d+)"', html):
        name = re.search(r'"name":"([^"]+)"', html[m.start(): m.start() + 3000])
        if name:
            found[name.group(1)] = m.group(1)
    return found


def fetch_lahman(force: bool) -> None:
    out = RAW / "lahman"
    missing = [n for n in sorted(LAHMAN_EXPECTED) if force or not (out / n).exists()]
    if not missing:
        return
    print(f"SABR Lahman database, version {LAHMAN_VERSION}")
    listing: dict[str, str] = {}
    for page in (1, 2, 3):
        got = _box_listing(page)
        if not got or set(got) <= set(listing):
            break
        listing.update(got)
    absent = LAHMAN_EXPECTED - set(listing)
    if absent:
        raise SystemExit(
            f"Lahman {LAHMAN_VERSION}: these files were not in the Box folder listing: {sorted(absent)}\n"
            "SABR may have moved the release. See README.md ('If a download is blocked')."
        )
    for name in missing:
        url = (f"{LAHMAN_BOX_HOST}/index.php?rm=box_download_shared_file"
               f"&shared_name={LAHMAN_SHARED_NAME}&file_id=f_{listing[name]}")
        data = _get(url)
        if name.endswith(".csv") and b"," not in data[:400]:
            raise SystemExit(f"Lahman {name}: download did not return a CSV (got {data[:80]!r})")
        _save(out / name, data)
    (out / "VERSION").write_text(LAHMAN_VERSION + "\n")


def write_manifest() -> None:
    files = {}
    for p in sorted(RAW.rglob("*")):
        if p.is_file() and p.name != "MANIFEST.json":
            files[str(p.relative_to(RAW))] = {
                "bytes": p.stat().st_size,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            }
    manifest = {"fetched": dt.date.today().isoformat(), "lahman_version": LAHMAN_VERSION, "files": files}
    (RAW / "MANIFEST.json").write_text(json.dumps(manifest, indent=1))
    print(f"manifest: {len(files)} files")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--force", action="store_true", help="re-download files that already exist")
    args = ap.parse_args(argv)
    RAW.mkdir(parents=True, exist_ok=True)
    fetch_tran(args.force)
    fetch_gamelogs(args.force)
    fetch_bref(args.force)
    fetch_lahman(args.force)
    write_manifest()
    print("done")


if __name__ == "__main__":
    main(sys.argv[1:])
