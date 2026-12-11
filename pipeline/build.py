"""Build the marts from the samples: sessions, modelled energy and operator revenue per site.

Usage: python pipeline/build.py [--days 7] [--end YYYY-MM-DD] [--out data/marts/latest]
Window = the N full days (Lisbon time) ending the day before --end (default: today).

Method
- Session: consecutive "C" (charging) samples on one charge point. Duration = (last - first) + 5 min.
  MOBI.E has no separate "occupied" state, so a car left plugged in after charging still counts; the energy
  model delivers nothing once the car reaches its target charge, so that time adds no kWh.
  A run that starts at the window start or right after a data gap (> 15 min) is censored: excluded from
  durations and energy, counted in "sessions_censored".
- Energy: model/curves.py (charging-curve model, assumptions in model/fleet.json).
- Revenue: operator (OPC) tariff published in the same feed: EUR/kWh x kWh + EUR/min x minutes + flat fee.
  Gross, as published; excludes the retailer (CEME) energy charge, EGME fee and taxes the driver also pays.
- Site: charge points of the same operator within ~150 m.

Outputs in --out: sites.csv, hourly.csv, summary.json"""
import os, sys, json, gzip, glob, csv, math, re, datetime as dt, collections, statistics
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from model.curves import Model  # noqa: E402

D = os.environ.get("DATA_DIR", os.path.join(ROOT, "data"))
LIS = ZoneInfo("Europe/Lisbon")
STEP, GAP = 300, 900


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def rgz(p):
    return json.loads(gzip.decompress(open(p, "rb").read()))


def load_samples(t0, t1):
    out = []
    d = dt.datetime.fromtimestamp(t0, dt.timezone.utc).date() - dt.timedelta(days=1)
    while d <= dt.datetime.fromtimestamp(t1, dt.timezone.utc).date():
        for p in sorted(glob.glob(os.path.join(D, "samples", d.isoformat(), "*.json.gz"))):
            s = rgz(p)
            ts = dt.datetime.fromisoformat(s["pub"].replace("Z", "+00:00")).timestamp()
            if t0 <= ts < t1:
                out.append((ts, s["c"]))
        d += dt.timedelta(days=1)
    # drop partial feeds (far fewer points than usual): they would split sessions and dent the status mix
    if out:
        present = [len(c) - c.count(" ") for _, c in out]
        ref = statistics.median(present)
        keep = [x for x, n in zip(out, present) if n >= 0.95 * ref]
        if len(keep) < len(out):
            print(f"skipped {len(out) - len(keep)} partial samples", file=sys.stderr)
        out = keep
    return sorted(out)


def tariffs_for(day):
    p = os.path.join(D, "tariffs", day + ".json.gz")
    if not os.path.exists(p):
        ps = sorted(glob.glob(os.path.join(D, "tariffs", "*.json.gz")))
        before = [x for x in ps if os.path.basename(x) <= day + ".json.gz"]
        if not ps: return {}
        p = (before or ps)[-1]
    t = rgz(p)
    out = {}
    for key, i in t["point"].items():
        e = m = f = 0.0
        for pol, v in t["rates"][i]:
            if pol == "pricePerDeliveryUnit": e = v
            elif pol == "pricePerChargingTime": m = v
            elif pol == "flatRate": f = v
        out[key] = (e, m, f)
    return out


def cluster(reg):
    """site id -> cluster id: same operator, within ~150 m (grid + union-find)."""
    parent = {}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    loc = {}
    for p in reg.values():
        loc.setdefault(p["site"], (p["lat"], p["lon"], p["op"]))
    cell = collections.defaultdict(list)
    for s, (la, lo, op) in loc.items():
        parent[s] = s
        cell[(op, round(la / 0.00135), round(lo / 0.0018))].append(s)
    for (op, a, b), ss in cell.items():
        for da in (-1, 0, 1):
            for db in (-1, 0, 1):
                for t in cell.get((op, a + da, b + db), []):
                    for s in ss:
                        la1, lo1, _ = loc[s]; la2, lo2, _ = loc[t]
                        dy = (la1 - la2) * 111000; dx = (lo1 - lo2) * 111000 * math.cos(math.radians(la1))
                        if dx * dx + dy * dy <= 150 * 150:
                            parent[find(s)] = find(t)
    return {s: find(s) for s in loc}


def main():
    days = int(arg("--days", "7"))
    end = dt.date.fromisoformat(arg("--end", dt.datetime.now(LIS).date().isoformat()))
    start = end - dt.timedelta(days=days)
    t0 = dt.datetime.combine(start, dt.time(), LIS).timestamp()
    t1 = dt.datetime.combine(end, dt.time(), LIS).timestamp()
    out_dir = arg("--out", os.path.join(D, "marts", "latest"))
    if "--since-first" in sys.argv:            # test mode: window starts at the first sample
        t0 = 0
    index = json.load(open(os.path.join(D, "index.json")))
    reg = rgz(os.path.join(D, "registry", "latest.json.gz"))["points"]
    S = load_samples(t0, t1)
    if not S:
        sys.exit("no samples in window")
    t0 = max(t0, S[0][0] - STEP / 2); span = (t1 if t1 < S[-1][0] + 2 * STEP else S[-1][0] + STEP) - t0
    expected = span / STEP
    model = Model()
    site_of = cluster(reg)
    tariffs = {}

    open_run = {}                               # position -> [start_ts, last_ts, censored]
    sessions = []                               # (position, start_ts, minutes, censored)
    hour_c = collections.defaultdict(lambda: [0] * 24)   # cluster -> charging point-samples per Lisbon hour
    hour_n = [0] * 24
    nat_hour = {"DC": [0] * 168, "AC": [0] * 168}
    nat_n = [0] * 168
    prev_t = None
    for t, codes in S:
        gap = prev_t is not None and t - prev_t > GAP
        lt = dt.datetime.fromtimestamp(t, LIS); h = lt.hour; how = lt.weekday() * 24 + h
        hour_n[h] += 1; nat_n[how] += 1
        now_c = {m.start() for m in re.finditer("C", codes)}
        for p in list(open_run):
            r = open_run[p]
            if gap or p not in now_c:
                sessions.append((p, r[0], (r[1] - r[0] + STEP) / 60, r[2] or gap)); del open_run[p]
        for p in now_c:
            key = index[p]; pt = reg.get(key)
            if p in open_run:
                open_run[p][1] = t
            else:
                open_run[p] = [t, t, prev_t is None or gap]
            if pt:
                hour_c[site_of[pt["site"]]][h] += 1
                nat_hour["DC" if pt["mode"] == "DC" else "AC"][how] += 1
        prev_t = t
    for p, r in open_run.items():               # still charging at window end: keep, energy so far
        sessions.append((p, r[0], (r[1] - r[0] + STEP) / 60, r[2]))

    agg = collections.defaultdict(lambda: {"n": 0, "cens": 0, "min": [], "kwh": 0.0, "eur": 0.0})
    for p, st, mins, cens in sessions:
        key = index[p]; pt = reg.get(key)
        if not pt: continue
        a = agg[site_of[pt["site"]]]
        if cens:
            a["cens"] += 1; continue
        day = dt.datetime.fromtimestamp(st, LIS).date().isoformat()
        if day not in tariffs: tariffs[day] = tariffs_for(day)
        e, m, f = tariffs[day].get(key, (0.0, 0.0, 0.0))
        kwh = model.kwh(pt["mode"], pt["kw"], mins, pt["site"])
        a["n"] += 1; a["min"].append(mins); a["kwh"] += kwh; a["eur"] += kwh * e + mins * m + f

    members = collections.defaultdict(list)
    for key, pt in reg.items():
        members[site_of[pt["site"]]].append((key, pt))
    pos = {k: i for i, k in enumerate(index)}
    per_day = 86400 / span
    rows = []
    for cid, pts in members.items():
        a = agg.get(cid)
        if not a: continue
        npts = len(pts); kws = [p["kw"] for _, p in pts]
        lat = sum(p["lat"] for _, p in pts) / npts; lon = sum(p["lon"] for _, p in pts) / npts
        p0 = pts[0][1]
        day0 = start.isoformat()
        if day0 not in tariffs: tariffs[day0] = tariffs_for(day0)
        tar = [tariffs[day0].get(k, (0, 0, 0))[0] for k, _ in pts if tariffs[day0].get(k)]
        charged = sum(hour_c[cid])
        rows.append({
            "site": cid, "operator": p0["op_name"] or p0["op"], "city": p0["city"],
            "lat": round(lat, 5), "lon": round(lon, 5), "points": npts,
            "dc_points": sum(p["mode"] == "DC" for _, p in pts), "max_kw": max(kws),
            "sessions_per_day": round(a["n"] * per_day, 2),
            "avg_minutes": round(statistics.mean(a["min"]), 1) if a["min"] else "",
            "kwh_per_session": round(a["kwh"] / a["n"], 1) if a["n"] else "",
            "kwh_per_day": round(a["kwh"] * per_day, 1), "eur_per_day": round(a["eur"] * per_day, 2),
            "utilisation_pct": round(100 * charged / (npts * len(S)), 1),
            "tariff_eur_kwh": round(statistics.median(tar), 3) if tar else "",
            "sessions_censored": a["cens"]})
    rows.sort(key=lambda r: -r["kwh_per_day"])
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "sites.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    with open(os.path.join(out_dir, "hourly.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["weekday", "hour_lisbon", "dc_points_charging", "ac_points_charging", "samples"])
        for how in range(168):
            if nat_n[how]:
                w.writerow([how // 24, how % 24, round(nat_hour["DC"][how] / nat_n[how], 1),
                            round(nat_hour["AC"][how] / nat_n[how], 1), nat_n[how]])
    done = [s for s in sessions if not s[3]]
    kwh_all = sum(r["kwh_per_day"] for r in rows)
    summary = {
        "window_lisbon": [dt.datetime.fromtimestamp(t0, LIS).isoformat(timespec="minutes"),
                          dt.datetime.fromtimestamp(t0 + span, LIS).isoformat(timespec="minutes")],
        "samples": len(S), "coverage_pct": round(100 * len(S) / expected, 1),
        "points": len(reg), "sites": len(rows),
        "sessions_complete": len(done), "sessions_censored": len(sessions) - len(done),
        "kwh_per_day": round(kwh_all), "eur_per_day": round(sum(r["eur_per_day"] for r in rows)),
        "kwh_per_session": round(kwh_all / max(1e-9, sum(r["sessions_per_day"] for r in rows)), 1),
        "avg_minutes": round(statistics.mean(s[2] for s in done), 1) if done else None,
        "calibration_target_kwh_per_session": model.cfg["calibration"]["network_kwh_per_session"]}
    json.dump(summary, open(os.path.join(out_dir, "summary.json"), "w"), indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
