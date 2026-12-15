"""Daily report: one Lisbon day of the Portuguese public charging network, as Markdown + an SVG chart.

Usage: python pipeline/report.py [--date YYYY-MM-DD]   (default: yesterday, Lisbon time)
Writes in DATA_DIR: marts/daily/DATE/ (build.py outputs for that day), reports/DATE.md, reports/DATE.svg,
reports/DATE.json, and copies them to reports/latest.{md,svg,json}.
Test mode: --since-first builds from the first sample available instead of a full day."""
import os, sys, json, csv, shutil, subprocess, collections, datetime as dt, re

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402

D, LIS = build.D, build.LIS
CODES = {"C": "charging", "A": "available", "O": "out_of_order", "U": "unknown", "B": "blocked", "P": "planned"}
SHORT = [(r"^Galp Power OPC$", "Galp"), (r"^EDP Comercial", "EDP"), (r"Continente", "Continente"),
         (r"^Powerdot", "Powerdot"), (r"^Iberdrola \| BP Pulse", "Iberdrola · BP Pulse"), (r"^REPSOL", "Repsol")]


def short(op):
    for pat, s in SHORT:
        if re.search(pat, op): return s
    return re.sub(r",?\s*(S\.?\s?A\.?|Lda\.?|Unipessoal|GmbH)\s*$", "", op).replace("|", "·").strip() or op


def town(c):
    return " ".join(w if i and w in ("da", "de", "do", "das", "dos", "e") else w.capitalize()
                    for i, w in enumerate((c or "").lower().split()))


def num(x, d=0):
    return f"{x:,.{d}f}".replace(",", " ") if isinstance(x, (int, float)) else "–"


def delta(cur, prev, d=0, pct=False):
    if not isinstance(cur, (int, float)) or not isinstance(prev, (int, float)) or not prev:
        return ""
    if pct:
        v = cur - prev
        return f"{'+' if v >= 0 else '−'}{abs(v):.{d}f} pp"
    v = 100 * (cur - prev) / prev
    return f"{'+' if v >= 0 else '−'}{abs(v):.0f}%"


def svg_chart(hours, path):
    """Share of DC and AC points charging, by Lisbon hour. hours: {h: (dc_pct, ac_pct)}."""
    W, H, L, R, T, B = 720, 320, 48, 70, 56, 36
    hs = sorted(hours)
    top = max([5.0] + [max(v) for v in hours.values()])
    top = (int(top / 5) + 1) * 5
    x = lambda h: L + (W - L - R) * h / 23
    y = lambda v: T + (H - T - B) * (1 - v / top)
    g = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="Inter Tight, Inter, Helvetica, Arial, sans-serif">',
         f'<rect width="{W}" height="{H}" rx="12" fill="#0E0E0E"/>',
         f'<text x="{L}" y="26" fill="#F6F3EE" font-size="15" font-weight="600">Share of charge points charging, by hour (Lisbon)</text>',
         f'<line x1="{L}" y1="40" x2="{L+16}" y2="40" stroke="#3DFF9A" stroke-width="2"/>'
         f'<text x="{L+22}" y="44" fill="#A3A19B" font-size="12">DC (fast)</text>'
         f'<line x1="{L+100}" y1="40" x2="{L+116}" y2="40" stroke="#A3A19B" stroke-width="2" stroke-dasharray="5 3"/>'
         f'<text x="{L+122}" y="44" fill="#A3A19B" font-size="12">AC</text>']
    for v in range(0, top + 1, 5 if top <= 30 else 10):
        g.append(f'<line x1="{L}" y1="{y(v):.1f}" x2="{W-R}" y2="{y(v):.1f}" stroke="#2A2A28" stroke-width="1"/>'
                 f'<text x="{L-8}" y="{y(v)+4:.1f}" fill="#5A5A57" font-size="11" text-anchor="end">{v}%</text>')
    for h in range(0, 24, 3):
        g.append(f'<text x="{x(h):.1f}" y="{H-14}" fill="#5A5A57" font-size="11" text-anchor="middle">{h:02d}h</text>')
    for i, (col, dash, name) in enumerate([("#3DFF9A", "", "DC"), ("#A3A19B", ' stroke-dasharray="5 3"', "AC")]):
        pts = [(x(h), y(hours[h][i])) for h in hs]
        if not pts: continue
        g.append(f'<polyline fill="none" stroke="{col}" stroke-width="2" stroke-linejoin="round"{dash} points="'
                 + " ".join(f"{a:.1f},{b:.1f}" for a, b in pts) + '"/>')
        pk = max(hs, key=lambda h: hours[h][i])
        g.append(f'<circle cx="{x(pk):.1f}" cy="{y(hours[pk][i]):.1f}" r="4" fill="{col}" stroke="#0E0E0E" stroke-width="2"/>'
                 f'<text x="{x(pk):.1f}" y="{y(hours[pk][i])-10:.1f}" fill="#F6F3EE" font-size="11" text-anchor="middle">'
                 f'{hours[pk][i]:.1f}% at {pk:02d}h</text>')
        lx, ly = pts[-1]
        g.append(f'<text x="{lx+8:.1f}" y="{ly+4:.1f}" fill="#A3A19B" font-size="12">{name}</text>')
    g.append("</svg>")
    open(path, "w").write("\n".join(g))


OUT_DAYS = (1, 3, 7)


def out_streaks(index, reg, t_end):
    """Points out of order or inoperative (code O) in every sample up to the day's end, by how long, per class.
    Looks back up to 8 days; a streak is capped by the data that exists, so the 7-day count needs 7 days of samples."""
    S = build.load_samples(t_end - 8 * 86400, t_end)
    if not S:
        return {}
    t_last, span = S[-1][0], (S[-1][0] - S[0][0]) / 86400
    cls = lambda p: "AC" if p["mode"] != "DC" else ("DC_150_plus" if (p.get("kw") or 0) >= 150 else "DC_under_150")
    res = {k: {"points": 0, **{f"{d}d": 0 for d in OUT_DAYS}} for k in ("DC_150_plus", "DC_under_150", "AC")}
    for i, key in enumerate(index):
        p = reg.get(key)
        if not p:
            continue
        since, present = None, False
        for t, c in reversed(S):
            x = c[i] if i < len(c) else " "
            if x == " ":                        # not in this sample: neither breaks nor extends the streak
                continue
            present = True
            if x != "O":
                break
            since = t
        if not present:
            continue
        r = res[cls(p)]; r["points"] += 1
        if since is not None:
            for d in OUT_DAYS:
                r[f"{d}d"] += (t_last - since) / 86400 >= d - 0.01   # tolerance: samples land ~45 s after the 5-min mark
    return {"data_days": round(span, 1), **res}


def main():
    test = "--since-first" in sys.argv
    day = dt.date.fromisoformat(build.arg("--date", (dt.datetime.now(LIS).date() - dt.timedelta(days=1)).isoformat()))
    ds = day.isoformat()
    mart = os.path.join(D, "marts", "daily", ds)
    cmd = [sys.executable, os.path.join(HERE, "build.py"), "--days", "1",
           "--end", (day + dt.timedelta(days=1)).isoformat(), "--out", mart] + (["--since-first"] if test else [])
    subprocess.run(cmd, check=True, env=dict(os.environ, DATA_DIR=D))
    summ = json.load(open(os.path.join(mart, "summary.json")))
    sites = list(csv.DictReader(open(os.path.join(mart, "sites.csv"), encoding="utf-8")))
    hourly = list(csv.DictReader(open(os.path.join(mart, "hourly.csv"))))
    reg = build.rgz(os.path.join(D, "registry", "latest.json.gz"))["points"]
    index = json.load(open(os.path.join(D, "index.json")))

    # status mix, averaged over the day's samples (points present in the feed)
    t0 = 0 if test else dt.datetime.combine(day, dt.time(), LIS).timestamp()
    t1 = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(), LIS).timestamp()
    S = build.load_samples(t0, t1)
    mix = collections.Counter()
    for _, c in S:
        mix.update(ch for ch in c if ch != " ")
    tot = sum(mix.values()) or 1
    mix_pct = {CODES[k]: round(100 * v / tot, 1) for k, v in mix.items() if k in CODES}
    n_mode = collections.Counter("DC" if p["mode"] == "DC" else "AC" for p in reg.values())
    hours = {}
    for r in hourly:
        h = int(r["hour_lisbon"])
        hours[h] = (100 * float(r["dc_points_charging"]) / n_mode["DC"], 100 * float(r["ac_points_charging"]) / n_mode["AC"])
    peak_h = max(hours, key=lambda h: hours[h][0] * n_mode["DC"] + hours[h][1] * n_mode["AC"]) if hours else None
    peak_pts = round(hours[peak_h][0] * n_mode["DC"] / 100 + hours[peak_h][1] * n_mode["AC"] / 100) if hours else None

    # operators
    ops = collections.defaultdict(lambda: {"sessions": 0.0, "kwh": 0.0, "eur": 0.0})
    for s in sites:
        o = ops[short(s["operator"])]
        o["sessions"] += float(s["sessions_per_day"]); o["kwh"] += float(s["kwh_per_day"]); o["eur"] += float(s["eur_per_day"])
    op_pts = collections.Counter(short(p["op_name"] or p["op"]) for p in reg.values())
    all_sess = sum(o["sessions"] for o in ops.values()) or 1

    cov = summ["coverage_pct"] if test else round(100 * len(S) / 288, 1)   # vs a full day of 5-min samples
    m = {"date": ds, "coverage_pct": cov, "samples": len(S), "points": summ["points"],
         "sessions": round(sum(float(s["sessions_per_day"]) for s in sites)), "avg_minutes": summ["avg_minutes"],
         "kwh_per_session": summ["kwh_per_session"], "mwh": round(summ["kwh_per_day"] / 1000, 1),
         "eur": summ["eur_per_day"], "charging_pct": mix_pct.get("charging"), "out_of_order_pct": mix_pct.get("out_of_order"),
         "unknown_pct": mix_pct.get("unknown"), "peak_hour": peak_h, "peak_points": peak_pts, "status_mix_pct": mix_pct,
         "quality": summ.get("quality", {}), "out_of_order_streaks": out_streaks(index, reg, t1)}
    rep = os.path.join(D, "reports"); os.makedirs(rep, exist_ok=True)
    prev_p = os.path.join(rep, (day - dt.timedelta(days=1)).isoformat() + ".json")
    p = json.load(open(prev_p)) if os.path.exists(prev_p) else {}

    wd = day.strftime("%a %d %b %Y")
    L = [f"# Portugal public EV charging: {wd}", ""]
    if m["coverage_pct"] < 90:
        L += [f"> ⚠️ Partial day: {m['samples']} of 288 samples ({m['coverage_pct']}% coverage). Daily totals are scaled up from the hours sampled, so read them as indicative.", ""]
    if m["coverage_pct"] < 50:
        L += ["Not enough of the day was sampled for reliable daily totals; the status mix below is measured.", ""]
    else:
        L += [f"**{num(m['sessions'])} charging sessions**, about **{num(m['mwh'], 1)} MWh** delivered (modelled) and "
          f"**€{num(m['eur'])}** of operator revenue at published tariffs. "
          + (f"Busiest hour: **{peak_h:02d}:00**, with {num(peak_pts)} points charging." if peak_h is not None else ""), ""]
    L += [f"![Share of charge points charging by hour]({ds}.svg)", "",
          "| Metric | Day | vs previous day |", "|---|---:|---:|",
          f"| Charge points in the registry | {num(m['points'])} | {delta(m['points'], p.get('points'))} |",
          f"| Points charging, day average | {num(m['charging_pct'], 1)}% | {delta(m['charging_pct'], p.get('charging_pct'), 1, True)} |",
          f"| Sessions completed | {num(m['sessions'])} | {delta(m['sessions'], p.get('sessions'))} |",
          f"| Average session (plugged-in time) | {num(m['avg_minutes'], 0)} min | {delta(m['avg_minutes'], p.get('avg_minutes'))} |",
          f"| Energy per session (modelled) | {num(m['kwh_per_session'], 1)} kWh | {delta(m['kwh_per_session'], p.get('kwh_per_session'))} |",
          f"| Energy delivered (modelled) | {num(m['mwh'], 1)} MWh | {delta(m['mwh'], p.get('mwh'))} |",
          f"| Operator revenue (OPC tariff) | €{num(m['eur'])} | {delta(m['eur'], p.get('eur'))} |",
          f"| Out of order or inoperative | {num(m['out_of_order_pct'], 1)}% | {delta(m['out_of_order_pct'], p.get('out_of_order_pct'), 1, True)} |",
          f"| Status unknown | {num(m['unknown_pct'], 1)}% | {delta(m['unknown_pct'], p.get('unknown_pct'), 1, True)} |",
          f"| Data coverage | {num(m['coverage_pct'], 1)}% | |", ""]
    st = m["out_of_order_streaks"]
    if st:
        L += ["## Points out of service, consecutive", "",
              f"Out of order or inoperative in every sample up to the end of the day. Data history: {num(st['data_days'], 1)} days, "
              "so a longer streak can't be measured yet (shown as —).", "",
              "| Class | Points | " + " | ".join(f"≥ {d} day{'s' if d > 1 else ''}" for d in OUT_DAYS) + " |",
              "|---|---:|" + "---:|" * len(OUT_DAYS)]
        for k, label in (("DC_150_plus", "DC ≥ 150 kW"), ("DC_under_150", "DC < 150 kW"), ("AC", "AC")):
            r = st[k]
            cells = [f"{num(r[f'{d}d'])} ({100 * r[f'{d}d'] / max(1, r['points']):.1f}%)" if st["data_days"] >= d - 0.01 else "—"
                     for d in OUT_DAYS]
            L.append(f"| {label} | {num(r['points'])} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["## Top 10 sites by energy", "",
          "| # | Operator | City | Points (DC) | Max kW | Sessions | Avg min | kWh | € |", "|---:|---|---|---:|---:|---:|---:|---:|---:|"]
    for i, s in enumerate(sites[:10], 1):
        L.append(f"| {i} | {short(s['operator'])} | {town(s['city'])} | {s['points']} ({s['dc_points']}) | {num(float(s['max_kw']))} | "
                 f"{num(float(s['sessions_per_day']))} | {s['avg_minutes'] and num(float(s['avg_minutes']))} | "
                 f"{num(float(s['kwh_per_day']))} | {num(float(s['eur_per_day']))} |")
    L += ["", "## Operators by sessions", "",
          "| Operator | Points | Sessions | Share | Sessions per point | MWh | € |", "|---|---:|---:|---:|---:|---:|---:|"]
    for name, o in sorted(ops.items(), key=lambda kv: -kv[1]["sessions"])[:10]:
        L.append(f"| {name} | {num(op_pts[name])} | {num(o['sessions'])} | {100*o['sessions']/all_sess:.0f}% | "
                 f"{o['sessions']/max(1, op_pts[name]):.2f} | {num(o['kwh']/1000, 1)} | {num(o['eur'])} |")
    lo, hi = summ["calibration_target_kwh_per_session"]
    q = summ.get("quality", {})
    L += ["", "## How to read this", "",
          "- **Measured:** status of every public charge point in MOBI.E's AFIR open-data feed, sampled every 5 minutes. "
          "A session is a run of consecutive *charging* samples on one point, so times are ±5 min and very short sessions can be missed.",
          "- **Plugged-in time, not charging time:** the feed has no separate *occupied* state, so a car left plugged in after it finished still counts.",
          f"- **Modelled:** energy comes from a charging-curve model (charger power vs what typical cars accept as they fill up). "
          f"Calibration target: {lo}–{hi} kWh per session network-wide (MOBI.E public figures).",
          "- **Revenue:** the operator's (OPC) published tariff × modelled energy and time. Excludes the retailer (CEME) charge, "
          "network fees and VAT the driver also pays.",
          "- **Data quality:** partial feeds are skipped; a status stuck on *charging* (DC over 4 h, AC over 24 h) is excluded; "
          "at busy fast sites a DC session over 80 min is counted as back-to-back sessions of ~40 min, since a car leaving and "
          "the next plugging in within 5 minutes looks like one session. "
          f"Today: {q.get('partial_samples_skipped', 0)} partial samples skipped, "
          f"{q.get('stuck_runs_excluded_dc', 0) + q.get('stuck_runs_excluded_ac', 0)} stuck statuses excluded, "
          f"{q.get('long_sessions_split', 0)} long sessions split (+{q.get('sessions_added_by_split', 0)} sessions).",
          "- A session that runs past midnight is counted on the day it starts (energy up to midnight). Sessions already under way at midnight "
          "or after a gap in the data are left out of the averages.",
          "", "Source: MOBI.E AFIR open data (ev-nap.mobie.pt). Method and code: [github.com/pjgmourao-dotcom/pt-ev-open-data](https://github.com/pjgmourao-dotcom/pt-ev-open-data)."]
    open(os.path.join(rep, ds + ".md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    svg_chart(hours, os.path.join(rep, ds + ".svg"))
    json.dump(m, open(os.path.join(rep, ds + ".json"), "w"), indent=1)
    for ext in ("svg", "json"):
        shutil.copy(os.path.join(rep, f"{ds}.{ext}"), os.path.join(rep, f"latest.{ext}"))
    open(os.path.join(rep, "latest.md"), "w", encoding="utf-8").write(
        "\n".join(L).replace(f"]({ds}.svg)", "](latest.svg)") + "\n")
    print(json.dumps(m))


if __name__ == "__main__":
    main()
