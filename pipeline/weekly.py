"""Weekly KPIs (definitions v1): the fixed numbers the weekly benchmark and carousel are built from.

Usage: python pipeline/weekly.py [--end YYYY-MM-DD] [--out DIR]
Week = the 7 Lisbon days ending on --end (default: yesterday). Writes <out>/<end>.json (default out: DATA_DIR/weekly)
and prints it. Only network totals and charger-class figures: nothing per site or per point.

Definitions v1 (17 Dec 2026). If one changes, bump VERSION and say so wherever the numbers are published.
- Classes: AC; DC < 150 kW; DC >= 150 kW (registry max power of the point).
- Share charging / out of service / unknown: share of point-samples with that status, over every stored sample of the
  week (partial feeds skipped, as in build.py), among points present in the feed. "Charging" is MOBI.E's status, so it
  includes plugged-in time after the car is full.
- Hourly profile: the same share charging per Lisbon hour of the day, averaged over the week.
- Out of service streaks: points out of order or inoperative in every sample up to the end of the week, for at least
  1, 3 and 7 days (report.out_streaks). A streak can't be longer than the sample history.
- Sessions and energy per day: mean of the daily reports (sessions measured, energy modelled) over the days with at
  least 90% coverage; days below it are listed and left out.
- Network: points in the registry at the start and end of the week, by class, and points added and removed.
  Additions and removals can include identifier changes in the feed.
- Coverage: samples stored / (7 x 288)."""
import os, sys, json, glob, collections, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402
import report  # noqa: E402

D, LIS = build.D, build.LIS
VERSION = "v1"
CLASSES = ("AC", "DC_under_150", "DC_150_plus")
MIN_DAY_COVERAGE = 90.0


def cls(p):
    if p.get("mode") != "DC":
        return "AC"
    return "DC_150_plus" if (p.get("kw") or 0) >= 150 else "DC_under_150"


def registry_on(day):
    """Registry snapshot of that day, or the nearest earlier one."""
    files = sorted(glob.glob(os.path.join(D, "registry", "2*.json.gz")))
    best = [f for f in files if os.path.basename(f)[:10] <= day.isoformat()]
    f = best[-1] if best else (files[0] if files else None)
    return (os.path.basename(f)[:10], build.rgz(f)["points"]) if f else (None, {})


def pct(a, b, d=1):
    return round(100 * a / b, d) if b else None


def status_shares(S, index, reg):
    cl = {i: cls(reg[k]) for i, k in enumerate(index) if k in reg}
    n, c, o, u = (collections.Counter() for _ in range(4))
    hc, hn = collections.defaultdict(lambda: [0] * 24), collections.defaultdict(lambda: [0] * 24)
    for t, codes in S:
        h = dt.datetime.fromtimestamp(t, LIS).hour
        for i, k in cl.items():
            x = codes[i] if i < len(codes) else " "
            if x == " ":
                continue
            for key in (k, "all"):
                n[key] += 1; hn[key][h] += 1
                if x == "C":
                    c[key] += 1; hc[key][h] += 1
                elif x == "O":
                    o[key] += 1
                elif x == "U":
                    u[key] += 1
    out = {}
    for key in ("all",) + CLASSES:
        out[key] = {"charging_pct": pct(c[key], n[key]), "out_of_service_pct": pct(o[key], n[key]),
                    "unknown_pct": pct(u[key], n[key]),
                    "hourly_charging_pct": [pct(hc[key][h], hn[key][h]) for h in range(24)]}
    return out


def daily(days):
    rows, used, left_out = [], [], []
    for d in days:
        p = os.path.join(D, "reports", d.isoformat() + ".json")
        if not os.path.exists(p):
            left_out.append({"date": d.isoformat(), "reason": "no report"}); continue
        r = json.load(open(p))
        row = {k: r.get(k) for k in ("date", "coverage_pct", "sessions", "mwh", "kwh_per_session", "charging_pct")}
        rows.append(row)
        if (r.get("coverage_pct") or 0) >= MIN_DAY_COVERAGE:
            used.append(row)
        else:
            left_out.append({"date": row["date"], "reason": f"coverage {row['coverage_pct']}%"})
    mean = lambda k, n=0: round(sum(x[k] for x in used) / len(used), n) if used else None
    return {"days": rows, "days_used": len(used), "days_left_out": left_out,
            "sessions_per_day": mean("sessions"), "mwh_per_day": mean("mwh", 1),
            "kwh_per_session": mean("kwh_per_session", 1)}


def network(start, end):
    d0, r0 = registry_on(start)
    d1, r1 = registry_on(end)
    new = [k for k in r1 if k not in r0]
    gone = [k for k in r0 if k not in r1]
    by = lambda reg, keys: {c: sum(1 for k in keys if cls(reg[k]) == c) for c in CLASSES}
    kw = [r1[k].get("kw") or 0 for k in new]
    return {"registry_start": d0, "registry_end": d1, "points_start": len(r0), "points_end": len(r1),
            "points_end_by_class": by(r1, r1.keys()), "added": len(new), "added_by_class": by(r1, new),
            "removed": len(gone), "removed_by_class": by(r0, gone),
            "added_mean_kw": round(sum(kw) / len(kw), 1) if kw else None,
            "base_mean_kw": round(sum((p.get("kw") or 0) for p in r0.values()) / len(r0), 1) if r0 else None}


def main():
    end = dt.date.fromisoformat(build.arg("--end", (dt.datetime.now(LIS).date() - dt.timedelta(days=1)).isoformat()))
    start = end - dt.timedelta(days=6)
    days = [start + dt.timedelta(days=i) for i in range(7)]
    t0 = dt.datetime.combine(start, dt.time(), LIS).timestamp()
    t1 = dt.datetime.combine(end + dt.timedelta(days=1), dt.time(), LIS).timestamp()
    index = json.load(open(os.path.join(D, "index.json")))
    _, reg = registry_on(end)
    S = build.load_samples(t0, t1)
    w = {"version": VERSION, "week_start": start.isoformat(), "week_end": end.isoformat(),
         "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
         "samples": len(S), "coverage_pct": pct(len(S), 7 * 288), "partial_samples_skipped": build.SKIPPED[0],
         "status": status_shares(S, index, reg) if S else {},
         "out_of_service_streaks": report.out_streaks(index, reg, t1) if S else {},
         "daily": daily(days), "network": network(start, end)}
    out = build.arg("--out", os.path.join(D, "weekly"))
    os.makedirs(out, exist_ok=True)
    json.dump(w, open(os.path.join(out, end.isoformat() + ".json"), "w"), indent=1)
    print(json.dumps(w, indent=1))


if __name__ == "__main__":
    main()
