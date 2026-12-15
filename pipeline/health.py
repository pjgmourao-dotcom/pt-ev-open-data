"""Daily health check of the data store: the fixed checks of the morning report, as code.

Usage: python pipeline/health.py [--date YYYY-MM-DD]   (default: yesterday, Lisbon)
Reads DATA_DIR (the store's data/ folder). Prints one JSON line and exits 1 if a check fails, so a caller can stop
before building or summarising anything.

Checks for the day (Lisbon calendar day, sampled in UTC folders):
- samples: count against 288 (one every 5 min); fails under 90%
- gaps: longest gap between consecutive samples; fails over 30 min
- report: data/reports/<day>.json exists and its date matches; latest.json is that day or later
- streaks: the report carries out_of_order_streaks (added 15 Dec 2026); warning only for older reports"""
import os, sys, json, glob, gzip, datetime as dt
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.environ.get("DATA_DIR", os.path.join(ROOT, "data"))
LIS = ZoneInfo("Europe/Lisbon")
TARGET, MIN_COVERAGE, MAX_GAP_MIN = 288, 90.0, 30


def sample_times(day):
    t0 = dt.datetime.combine(day, dt.time(), LIS).timestamp()
    t1 = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(), LIS).timestamp()
    out = []
    for folder in (day - dt.timedelta(days=1), day, day + dt.timedelta(days=1)):
        for p in glob.glob(os.path.join(D, "samples", folder.isoformat(), "*.json.gz")):
            with gzip.open(p) as f:
                pub = json.load(f)["pub"]
            ts = dt.datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp()
            if t0 <= ts < t1:
                out.append(ts)
    return sorted(out), t0, t1


def check(day):
    ts, t0, t1 = sample_times(day)
    edges = [t0] + ts + [t1]
    gap = max((b - a) / 60 for a, b in zip(edges, edges[1:])) if ts else (t1 - t0) / 60
    cov = round(100 * len(ts) / TARGET, 1)
    rep_p = os.path.join(D, "reports", day.isoformat() + ".json")
    rep = json.load(open(rep_p)) if os.path.exists(rep_p) else None
    lat_p = os.path.join(D, "reports", "latest.json")
    latest = json.load(open(lat_p)).get("date") if os.path.exists(lat_p) else None
    fails, warns = [], []
    if cov < MIN_COVERAGE:
        fails.append(f"coverage {cov}% < {MIN_COVERAGE}%")
    if gap > MAX_GAP_MIN:
        fails.append(f"gap of {gap:.0f} min > {MAX_GAP_MIN}")
    if rep is None or rep.get("date") != day.isoformat():
        fails.append("report missing")
    if latest is None or latest < day.isoformat():
        fails.append(f"latest.json is stale ({latest})")
    if rep is not None and "out_of_order_streaks" not in rep:
        warns.append("report has no out_of_order_streaks")
    return {"date": day.isoformat(), "samples": len(ts), "coverage_pct": cov, "max_gap_min": round(gap),
            "report": rep is not None, "latest": latest, "ok": not fails, "fails": fails, "warnings": warns}


def main():
    if "--date" in sys.argv:
        day = dt.date.fromisoformat(sys.argv[sys.argv.index("--date") + 1])
    else:
        day = dt.datetime.now(LIS).date() - dt.timedelta(days=1)
    r = check(day)
    print(json.dumps(r))
    sys.exit(0 if r["ok"] else 1)


if __name__ == "__main__":
    main()
