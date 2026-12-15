"""Rebuild the days from a GIVEN pool file into a scratch folder (nothing in the repo is written).
Usage: python days_oldpool.py <repo root> <pool.pkl> <out dir>"""
import pickle, sys
from pathlib import Path
root, pool_path, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
sys.path.insert(0, root)
from pipeline import days, pool
everything = pickle.load(open(pool_path, "rb"))
pool.load = lambda *a, **k: everything
out.mkdir(parents=True, exist_ok=True)
r = days.build(out_dir=out / "days", ledger_path=out / "ledger.json")
print({k: r[k] for k in ("days", "used", "left")})
