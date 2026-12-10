"""Charging-curve model: expected energy (kWh) delivered in a session of a given length on a given charger.

For each vehicle archetype, start state of charge (SoC) and target SoC in model/fleet.json, it simulates the
session minute by minute: power = min(charger kW, what the car accepts at its current SoC); charging stops at
the target SoC (the car may stay plugged in, delivering nothing). The expected energy for a duration is the
average over that grid, weighted by the fleet mix. Results are cached per (mode, charger kW, mix).

    from model.curves import Model
    m = Model()
    m.kwh("DC", 150, 35, site="GLP-AZB-00022")   # -> kWh expected in 35 minutes
    m.curve("DC", 150)                            # -> average kW drawn, minute by minute
"""
import json, os, bisect
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_MIN = 720


def interp(curve, soc):
    xs = [p[0] for p in curve]
    i = bisect.bisect_right(xs, soc)
    if i == 0: return curve[0][1]
    if i >= len(curve): return curve[-1][1]
    (x0, y0), (x1, y1) = curve[i - 1], curve[i]
    return y0 + (y1 - y0) * (soc - x0) / (x1 - x0)


def simulate(charger_kw, accept, battery, soc0, soc1):
    """kWh delivered after each minute (list of length MAX_MIN + 1, cumulative)."""
    out, soc, e = [0.0], soc0, 0.0
    for _ in range(MAX_MIN):
        p = min(charger_kw, accept(soc)) if soc < soc1 else 0.0
        de = p / 60
        e += de
        soc = min(100.0, soc + 100 * de / battery)
        out.append(e)
    return out


class Model:
    def __init__(self, path=os.path.join(HERE, "fleet.json")):
        self.cfg = json.load(open(path))

    def mix_for(self, site):
        pref = (site or "").split("-")[0]
        mix = self.cfg["dc"]["mix_by_site_prefix"].get(pref, self.cfg["dc"]["mix_default"])
        return tuple(sorted(mix.items()))

    @lru_cache(maxsize=None)
    def table(self, mode, kw, mix=None):
        """Cumulative expected kWh by minute, for one charger class."""
        if mode == "DC":
            dc = self.cfg["dc"]; acc = [0.0] * (MAX_MIN + 1); wsum = 0.0
            for name, w in mix:
                a = dc["archetypes"][name]
                runs = [simulate(kw, lambda s, c=a["curve"]: interp(c, s), a["battery_kwh"], s0, s1)
                        for s0 in dc["start_soc"] for s1 in dc["target_soc"] if s1 > s0]
                for r in runs:
                    for i, v in enumerate(r): acc[i] += w * v / len(runs)
                wsum += w
            return [v / wsum for v in acc]
        ac = self.cfg["ac"]; acc = [0.0] * (MAX_MIN + 1)
        cap = ac["single_phase_max_kw"] if mode == "AC1" else kw
        for obc, w in ac["onboard_kw"].items():
            p = min(kw, cap, float(obc) if mode != "AC1" else min(float(obc), ac["single_phase_max_kw"]))
            runs = [simulate(p, lambda s: p, ac["battery_kwh"], s0, s1)
                    for s0 in ac["start_soc"] for s1 in ac["target_soc"] if s1 > s0]
            for r in runs:
                for i, v in enumerate(r): acc[i] += w * v / len(runs)
        return acc

    def _key(self, mode, kw, site):
        kw = max(3.7, round(float(kw) / 10) * 10 if kw >= 30 else round(float(kw), 1))
        return mode, kw, (self.mix_for(site) if mode == "DC" else None)

    def kwh(self, mode, kw, minutes, site=None):
        t = self.table(*self._key(mode, kw, site))
        return t[min(MAX_MIN, max(0, int(round(minutes))))]

    def curve(self, mode, kw, site=None):
        t = self.table(*self._key(mode, kw, site))
        return [round((t[i + 1] - t[i]) * 60, 1) for i in range(MAX_MIN)]


if __name__ == "__main__":
    m = Model()
    for mode, kw, site in [("DC", 50, None), ("DC", 150, None), ("DC", 300, None), ("DC", 250, "TSL-x"), ("AC3", 22, None)]:
        print(mode, kw, site or "", " ".join("%dmin=%.1fkWh" % (d, m.kwh(mode, kw, d, site)) for d in (10, 20, 30, 45, 60, 90)))
