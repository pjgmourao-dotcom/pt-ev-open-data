"""One status sample of every public charge point in Portugal (MOBI.E AFIR NAP, DATEX II evActualStatus).
Run every 5 minutes (GitHub Actions cron). Idempotent: a publication already stored is skipped.

Writes:
  data/index.json                       append-only list of "SITE|POINT" keys (position = column in samples)
  data/samples/YYYY-MM-DD/HHMM.json.gz  {"t": fetch epoch, "pub": publication time, "c": "AACU..."}
                                        one status code per index position (" " = absent from this publication)
                                        A available, C charging, B blocked, O out of order/inoperative,
                                        U unknown, P planned
  data/tariffs/YYYY-MM-DD.json.gz       once a day: {"rates": [[[policy, value], ...], ...], "point": {key: i}}
                                        pricePerDeliveryUnit = EUR/kWh, pricePerChargingTime = EUR/min,
                                        flatRate = EUR per session (operator tariff as published)
Usage: python pipeline/sample.py [--xml local_file.xml]"""
import re, json, gzip, os, sys, time, datetime, urllib.request

URL = "https://ev-nap.mobie.pt/integration/nap/evActualStatus"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.environ.get("DATA_DIR", os.path.join(ROOT, "data"))
N = r"(?:\w+:)?"
CODE = {"available": "A", "charging": "C", "blocked": "B", "outoforder": "O", "inoperative": "O",
        "unknown": "U", "planned": "P"}
SITE = re.compile(r'<%senergyInfrastructureSiteStatus>\s*<%sreference[^>]*id="([^"]+)"(.*?)</%senergyInfrastructureSiteStatus>' % (N, N, N), re.S)
POINT = re.compile(r'<%srefillPointStatus\b[^>]*>\s*<%sreference[^>]*id="([^"]+)"/>\s*<%sstatus>([^<]+)<(.*?)</%srefillPointStatus>' % (N, N, N, N), re.S)
RATE = re.compile(r'<%spricingPolicy>([^<]+)</%spricingPolicy>\s*<%s\w+>([^<]+)<' % (N, N, N))


def fetch():
    for k in range(4):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "pt-ev-open-data"})
            x = urllib.request.urlopen(req, timeout=240).read().decode("utf-8")
            if len(x) > 100000:
                return x
            print("short payload", len(x), x[:200], flush=True)
        except Exception as e:
            print("fetch error", e, flush=True)
        time.sleep(15 * (k + 1))
    sys.exit("status download failed")


def wgz(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(gzip.compress(json.dumps(obj, separators=(",", ":")).encode(), mtime=0))


def main(xml):
    pub = re.search(r"<%spublicationTime>([^<]+)<" % N, xml).group(1)
    pt = datetime.datetime.fromisoformat(pub.replace("Z", "+00:00"))
    out = os.path.join(D, "samples", pt.strftime("%Y-%m-%d"), pt.strftime("%H%M") + ".json.gz")
    if os.path.exists(out):
        print("already stored", pub); return
    ip = os.path.join(D, "index.json")
    index = json.load(open(ip)) if os.path.exists(ip) else []
    pos = {k: i for i, k in enumerate(index)}
    status, rates = {}, {}
    for sm in SITE.finditer(xml):
        sid = sm.group(1)
        for pid, st, rest in POINT.findall(sm.group(2)):
            key = sid + "|" + pid
            status[key] = CODE.get(st.strip().lower(), "U")
            rates[key] = [[a, float(b)] for a, b in RATE.findall(rest)]
    # MOBI.E sometimes publishes a partial feed (seen: 6k-15k of ~20k points). Storing it would split sessions.
    if index and len(status) < 0.95 * len(index):
        print("partial feed", pub, len(status), "of", len(index), "points: not stored", flush=True); return
    for key in sorted(status):
        if key not in pos:
            pos[key] = len(index); index.append(key)
    codes = [" "] * len(index)
    for key, c in status.items():
        codes[pos[key]] = c
    wgz(out, {"t": int(time.time()), "pub": pub, "c": "".join(codes)})
    with open(ip, "w") as f:
        json.dump(index, f, separators=(",", ":"))
    tp = os.path.join(D, "tariffs", pt.strftime("%Y-%m-%d") + ".json.gz")
    if not os.path.exists(tp):
        uniq, point = {}, {}
        for key, r in rates.items():
            point[key] = uniq.setdefault(json.dumps(r), len(uniq))
        wgz(tp, {"rates": [json.loads(r) for r in uniq], "point": point})
    print("sample", pub, len(status), "points", codes.count("C"), "charging")


if __name__ == "__main__":
    main(open(sys.argv[sys.argv.index("--xml") + 1], encoding="utf-8").read() if "--xml" in sys.argv else fetch())
