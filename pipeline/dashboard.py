"""Dashboard extracts: small CSVs for the network dashboard, from the samples, registry, marts and reports.

Usage: python pipeline/dashboard.py [--days 7] [--out DATA_DIR/dashboard]
Writes:
  timeseries.csv  every 5-min sample in the last N days: points charging (DC, AC), out of order, unknown (measured)
  hourly.csv      average share of DC / AC points charging by Lisbon hour of day over the window (measured)
  sites.csv       top 300 sites by modelled kWh/day over the window (build.py, rolling, includes today so far)
  operators.csv   every operator: points, DC points, sessions/day, modelled kWh/day and EUR/day
  daily.csv       one row per reported day (data/reports/*.json)
  summary.csv     one row: window, samples, coverage and network totals"""
import os, sys, csv, json, glob, subprocess, tempfile, collections, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build   # noqa: E402
from report import short, town   # noqa: E402

D, LIS = build.D, build.LIS


def write(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def main():
    days = int(build.arg("--days", "7"))
    out = build.arg("--out", os.path.join(D, "dashboard"))
    os.makedirs(out, exist_ok=True)
    reg = build.rgz(os.path.join(D, "registry", "latest.json.gz"))["points"]
    index = json.load(open(os.path.join(D, "index.json")))
    mode = ["DC" if reg.get(k, {}).get("mode") == "DC" else ("AC" if k in reg else "") for k in index]
    n_dc = sum(m == "DC" for m in mode); n_ac = sum(m == "AC" for m in mode)

    now = dt.datetime.now(LIS)
    t1 = now.timestamp() + 600
    t0 = (now - dt.timedelta(days=days)).timestamp()
    S = build.load_samples(t0, t1)
    if not S:
        sys.exit("no samples")
    ts_rows, hour = [], collections.defaultdict(lambda: [0, 0, 0])
    for t, codes in S:
        c = collections.Counter(); dc = ac = 0
        for m, ch in zip(mode, codes):
            if ch == " ": continue
            c[ch] += 1
            if ch == "C":
                if m == "DC": dc += 1
                elif m == "AC": ac += 1
        total = sum(c.values())
        lt = dt.datetime.fromtimestamp(t, LIS)
        ts_rows.append({"time": lt.isoformat(timespec="minutes"), "dc_charging": dc, "ac_charging": ac,
                        "charging": c["C"], "dc_pct": round(100 * dc / n_dc, 2), "ac_pct": round(100 * ac / n_ac, 2),
                        "out_of_order": c["O"], "unknown": c["U"], "available": c["A"], "points": total})
        h = hour[lt.hour]; h[0] += dc; h[1] += ac; h[2] += 1
    write(os.path.join(out, "timeseries.csv"), ts_rows, list(ts_rows[0]))
    write(os.path.join(out, "hourly.csv"),
          [{"hour": h, "dc_pct": round(100 * v[0] / v[2] / n_dc, 2), "ac_pct": round(100 * v[1] / v[2] / n_ac, 2), "samples": v[2]}
           for h, v in sorted(hour.items())], ["hour", "dc_pct", "ac_pct", "samples"])

    # rolling build over the same window, today so far included
    mart = tempfile.mkdtemp()
    end = (now.date() + dt.timedelta(days=1)).isoformat()
    subprocess.run([sys.executable, os.path.join(HERE, "build.py"), "--days", str(days + 1), "--end", end, "--out", mart],
                   check=True, env=dict(os.environ, DATA_DIR=D), stdout=subprocess.DEVNULL)
    sites = list(csv.DictReader(open(os.path.join(mart, "sites.csv"), encoding="utf-8")))
    summ = json.load(open(os.path.join(mart, "summary.json")))
    for s in sites:
        s["operator"] = short(s["operator"]); s["city"] = town(s["city"])
    cols = ["site", "operator", "city", "lat", "lon", "points", "dc_points", "max_kw", "sessions_per_day", "avg_minutes",
            "kwh_per_session", "kwh_per_day", "eur_per_day", "utilisation_pct", "tariff_eur_kwh", "sessions_split_added",
            "stuck_runs_excluded"]
    write(os.path.join(out, "sites.csv"), sites[:300], cols)

    ops = collections.defaultdict(lambda: {"points": 0, "dc_points": 0, "sessions_per_day": 0.0, "kwh_per_day": 0.0, "eur_per_day": 0.0})
    for p in reg.values():
        o = ops[short(p["op_name"] or p["op"])]; o["points"] += 1; o["dc_points"] += p["mode"] == "DC"
    for s in sites:
        o = ops[s["operator"]]
        for k in ("sessions_per_day", "kwh_per_day", "eur_per_day"):
            o[k] += float(s[k])
    op_rows = [{"operator": k, "points": v["points"], "dc_points": v["dc_points"],
                "sessions_per_day": round(v["sessions_per_day"], 1), "kwh_per_day": round(v["kwh_per_day"]),
                "eur_per_day": round(v["eur_per_day"]),
                "sessions_per_point": round(v["sessions_per_day"] / v["points"], 3) if v["points"] else 0}
               for k, v in ops.items()]
    op_rows.sort(key=lambda r: -r["sessions_per_day"])
    write(os.path.join(out, "operators.csv"), op_rows, list(op_rows[0]))

    daily = []
    for p in sorted(glob.glob(os.path.join(D, "reports", "2*.json"))):
        r = json.load(open(p))
        daily.append({k: r.get(k) for k in ("date", "coverage_pct", "samples", "sessions", "avg_minutes", "kwh_per_session",
                                             "mwh", "eur", "charging_pct", "out_of_order_pct", "unknown_pct", "peak_hour", "peak_points")})
    write(os.path.join(out, "daily.csv"), daily, ["date", "coverage_pct", "samples", "sessions", "avg_minutes", "kwh_per_session",
                                                  "mwh", "eur", "charging_pct", "out_of_order_pct", "unknown_pct", "peak_hour", "peak_points"])

    last = ts_rows[-1]
    sess = sum(float(s["sessions_per_day"]) for s in sites)
    write(os.path.join(out, "summary.csv"), [{
        "window_start": summ["window_lisbon"][0], "window_end": summ["window_lisbon"][1], "samples": summ["samples"],
        "coverage_pct": summ["coverage_pct"], "last_sample": last["time"], "points": len(reg), "dc_points": n_dc, "ac_points": n_ac,
        "sessions_per_day": round(sess), "avg_minutes": summ["avg_minutes"], "kwh_per_session": summ["kwh_per_session"],
        "mwh_per_day": round(summ["kwh_per_day"] / 1000, 1), "eur_per_day": summ["eur_per_day"],
        "sites_with_sessions": len(sites), "calibration_low": summ["calibration_target_kwh_per_session"][0],
        "calibration_high": summ["calibration_target_kwh_per_session"][1],
        **{k: v for k, v in summ.get("quality", {}).items()}}],
        ["window_start", "window_end", "samples", "coverage_pct", "last_sample", "points", "dc_points", "ac_points",
         "sessions_per_day", "avg_minutes", "kwh_per_session", "mwh_per_day", "eur_per_day", "sites_with_sessions",
         "calibration_low", "calibration_high", "partial_samples_skipped", "stuck_runs_excluded_dc", "stuck_runs_excluded_ac",
         "long_sessions_split", "sessions_added_by_split", "kwh_added_by_split_per_day"])
    print(open(os.path.join(out, "summary.csv")).read())


if __name__ == "__main__":
    main()
