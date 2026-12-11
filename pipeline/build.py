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
- Data quality: stuck statuses (DC > 4 h, AC > 24 h charging) are excluded; long DC sessions at busy fast sites
  are split into back-to-back sessions (constants below). Both are counted in summary.json.

Outputs in --out: sites.csv, hourly.csv, summary.json"""
import os, sys, json, gzip, glob, csv, math, re, datetime as dt, collections, statistics
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from model.curves import Model  # noqa: E402

D = os.environ.get("DATA_DIR", os.path.join(ROOT, "data"))
LIS = ZoneInfo("Europe/Lisbon")
STEP, GAP = 300, 900
# Data-quality rules (estimates, see README "Known biases"):
STUCK_MIN = {"DC": 240, "AC": 1440}   # a run of "charging" longer than this is a stuck status: excluded
SPLIT_MIN_KW, SPLIT_MIN, SPLIT_EVERY, SPLIT_SITE_UTIL = 100, 80, 40, 0.20
# At busy fast sites a car often leaves and the next plugs in within 5 minutes, which the feed shows as one
# long session. A DC session of SPLIT_MIN+ minutes on a >= SPLIT_MIN_KW point at a site busy >= 20% of the
# time is counted as floor(minutes / SPLIT_EVERY) back-to-back sessions.


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def rgz(p):
    return json.loads(gzip.decompress(open(p, "rb").read()))


SKIPPED = [0]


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
        SKIPPED[0] = len(out) - len(keep)
        if SKIPPED[0]:
            print(f"skipped {SKIPPED[0]} partial samples", file=sys.stderr)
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

    n_members = collections.Counter(site_of[pt["site"]] for pt in reg.values())
    site_util = {cid: sum(hour_c[cid]) / (n_members[cid] * len(S)) for cid in n_members}
    agg = collections.defaultdict(lambda: {"n": 0, "cens": 0, "min": [], "kwh": 0.0, "eur": 0.0,
                                           "stuck": 0, "stuck_samples": 0, "split": 0})
    q = collections.Counter()
    for p, st, mins, cens in sessions:
        key = index[p]; pt = reg.get(key)
        if not pt: continue
        cid = site_of[pt["site"]]; a = agg[cid]; fam = "DC" if pt["mode"] == "DC" else "AC"
        if mins > STUCK_MIN[fam]:
            a["stuck"] += 1; a["stuck_samples"] += round(mins * 60 / STEP); q["stuck_" + fam] += 1; continue
        if cens:
            a["cens"] += 1; continue
        day = dt.datetime.fromtimestamp(st, LIS).date().isoformat()
        if day not in tariffs: tariffs[day] = tariffs_for(day)
        e, m, f = tariffs[day].get(key, (0.0, 0.0, 0.0))
        n = 1
        if fam == "DC" and pt["kw"] >= SPLIT_MIN_KW and mins >= SPLIT_MIN and site_util.get(cid, 0) >= SPLIT_SITE_UTIL:
            n = int(mins // SPLIT_EVERY)
        per = mins / n
        kwh = n * model.kwh(pt["mode"], pt["kw"], per, pt["site"])
        if n > 1:
            q["split_sessions"] += 1; q["split_added"] += n - 1
            q["split_kwh_added"] += kwh - model.kwh(pt["mode"], pt["kw"], mins, pt["site"])
        a["n"] += n; a["split"] += n - 1; a["min"] += [per] * n; a["kwh"] += kwh; a["eur"] += kwh * e + mins * m + f * n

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
        charged = max(0, sum(hour_c[cid]) - a["stuck_samples"])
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
            "sessions_censored": a["cens"], "sessions_split_added": a["split"], "stuck_runs_excluded": a["stuck"]})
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
    mins_all = [x for a in agg.values() for x in a["min"]]
    n_cens = sum(a["cens"] for a in agg.values())
    kwh_all = sum(r["kwh_per_day"] for r in rows)
    summary = {
        "window_lisbon": [dt.datetime.fromtimestamp(t0, LIS).isoformat(timespec="minutes"),
                          dt.datetime.fromtimestamp(t0 + span, LIS).isoformat(timespec="minutes")],
        "samples": len(S), "coverage_pct": round(100 * len(S) / expected, 1),
        "points": len(reg), "sites": len(rows),
        "sessions_complete": len(mins_all), "sessions_censored": n_cens,
        "kwh_per_day": round(kwh_all), "eur_per_day": round(sum(r["eur_per_day"] for r in rows)),
        "kwh_per_session": round(kwh_all / max(1e-9, sum(r["sessions_per_day"] for r in rows)), 1),
        "avg_minutes": round(statistics.mean(mins_all), 1) if mins_all else None,
        "calibration_target_kwh_per_session": model.cfg["calibration"]["network_kwh_per_session"],
        "quality": {"stuck_runs_excluded_dc": q["stuck_DC"], "stuck_runs_excluded_ac": q["stuck_AC"],
                    "long_sessions_split": q["split_sessions"], "sessions_added_by_split": q["split_added"],
                    "kwh_added_by_split_per_day": round(q["split_kwh_added"] * per_day),
                    "partial_samples_skipped": SKIPPED[0]}}
    json.dump(summary, open(os.path.join(out_dir, "summary.json"), "w"), indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
