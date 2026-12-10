"""Daily registry of every public charge point in Portugal (MOBI.E AFIR NAP, DATEX II evChargingInfra).

Usage: python pipeline/registry.py [--xml local_file.xml]
Writes data/registry/YYYY-MM-DD.json.gz and data/registry/latest.json.gz:
  {"date": "...", "points": {"SITE|POINT": {"site", "op", "op_name", "city", "lat", "lon",
                                           "mode": "DC"|"AC3"|"AC1", "kw", "conn": [types]}}}
Standard library only."""
import re, json, gzip, os, sys, datetime, urllib.request

URL = "https://ev-nap.mobie.pt/integration/nap/evChargingInfra"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(os.environ.get("DATA_DIR", os.path.join(ROOT, "data")), "registry")
N = r"(?:\w+:)?"
SITE = re.compile(r'<%senergyInfrastructureSite id="([^"]+)"(.*?)</%senergyInfrastructureSite>' % (N, N), re.S)
POINT = re.compile(r'<%srefillPoint\b[^>]*\bid="([^"]+)"(.*?)</%srefillPoint>' % (N, N), re.S)
CONN = re.compile(r'<%sconnectorType>([^<]+)<.*?<%schargingMode>([^<]+)<.*?<%smaxPowerAtSocket>([^<]+)<' % (N, N, N), re.S)
MODE = {"mode4DC": "DC", "mode3AC3p": "AC3", "mode2AC1p": "AC1"}


def first(pat, s):
    m = re.search(pat, s, re.S)
    return m.group(1).strip() if m else None


def fetch():
    for k in range(4):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "pt-ev-open-data"})
            return urllib.request.urlopen(req, timeout=900).read().decode("utf-8")
        except Exception as e:  # network errors: retry with backoff
            print("fetch error", e, flush=True)
    sys.exit("registry download failed")


def parse(xml):
    pts = {}
    for sm in SITE.finditer(xml):
        sid, body = sm.group(1), sm.group(2)
        body = re.sub(r"<%sbrandsAccepted>.*?</%sbrandsAccepted>" % (N, N), "", body, flags=re.S)
        lat = first(r"<%slatitude>([^<]+)<" % N, body)
        lon = first(r"<%slongitude>([^<]+)<" % N, body)
        if lat is None or lon is None:
            continue
        op_m = re.search(r'<%soperator\b[^>]*\bid="([^"]*)".*?<%svalue(?:\s[^>]*)?>([^<]*)<' % (N, N), body, re.S)
        city = first(r"<%scity>.*?<%svalue(?:\s[^>]*)?>([^<]*)<" % (N, N), body)
        for pid, pbody in POINT.findall(body):
            conns = CONN.findall(pbody)
            if not conns:
                continue
            kw = max(float(c[2]) for c in conns) / 1000
            modes = {MODE.get(c[1], "AC1") for c in conns}
            mode = "DC" if "DC" in modes else "AC3" if "AC3" in modes else "AC1"
            pts[sid + "|" + pid] = {
                "site": sid, "op": op_m.group(1) if op_m else sid.split("-")[0],
                "op_name": op_m.group(2).strip() if op_m else "", "city": city or "",
                "lat": round(float(lat), 6), "lon": round(float(lon), 6),
                "mode": mode, "kw": round(kw, 1), "conn": sorted({c[0] for c in conns})}
    return pts


if __name__ == "__main__":
    xml = open(sys.argv[sys.argv.index("--xml") + 1], encoding="utf-8").read() if "--xml" in sys.argv else fetch()
    pts = parse(xml)
    if len(pts) < 1000:
        sys.exit("registry looks broken: only %d points" % len(pts))
    os.makedirs(OUT, exist_ok=True)
    day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    doc = json.dumps({"date": day, "points": pts}, separators=(",", ":")).encode()
    for name in (day + ".json.gz", "latest.json.gz"):
        with open(os.path.join(OUT, name), "wb") as f:
            f.write(gzip.compress(doc, mtime=0))
    n_dc = sum(p["mode"] == "DC" for p in pts.values())
    print("registry", day, len(pts), "points,", len({p["site"] for p in pts.values()}), "sites,", n_dc, "DC")
