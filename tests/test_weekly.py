"""python -m unittest discover tests"""
import os, sys, json, gzip, tempfile, unittest, importlib, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "pipeline"))

REG = {"a": {"mode": "AC3", "kw": 22}, "b": {"mode": "DC", "kw": 60}, "c": {"mode": "DC", "kw": 300}}


def load(root):
    os.environ["DATA_DIR"] = root
    import build, report, weekly
    for m in (build, report, weekly):
        importlib.reload(m)
    return weekly


def write_registry(root, day, points):
    d = os.path.join(root, "registry"); os.makedirs(d, exist_ok=True)
    with gzip.open(os.path.join(d, day + ".json.gz"), "wt") as f:
        json.dump({"date": day, "points": points}, f)


class WeeklyTest(unittest.TestCase):
    def test_status_shares_by_class(self):
        with tempfile.TemporaryDirectory() as root:
            w = load(root)
            t = dt.datetime(2026, 12, 15, 13, tzinfo=dt.timezone.utc).timestamp()   # 13:00 Lisbon in winter
            S = [(t, "CCO"), (t + 300, "AC "), (t + 600, "AUC")]   # point c missing in the 2nd sample
            s = w.status_shares(S, ["a", "b", "c"], REG)
            self.assertEqual(s["AC"]["charging_pct"], 33.3)          # a: C, A, A
            self.assertEqual(s["DC_under_150"]["charging_pct"], 66.7)  # b: C, C, U
            self.assertEqual(s["DC_150_plus"]["out_of_service_pct"], 50.0)  # c: O, (missing), C
            self.assertEqual(s["all"]["charging_pct"], 50.0)         # 4 of 8 present point-samples
            self.assertEqual(s["all"]["hourly_charging_pct"][13], 50.0)
            self.assertIsNone(s["all"]["hourly_charging_pct"][3])

    def test_daily_leaves_out_low_coverage_days(self):
        with tempfile.TemporaryDirectory() as root:
            w = load(root)
            os.makedirs(os.path.join(root, "reports"))
            for d, cov, s in (("2026-12-14", 80.9, 100), ("2026-12-15", 96.9, 300), ("2026-12-16", 97.2, 500)):
                json.dump({"date": d, "coverage_pct": cov, "sessions": s, "mwh": 1.0, "kwh_per_session": 23.0},
                          open(os.path.join(root, "reports", d + ".json"), "w"))
            days = [dt.date(2026, 12, 13) + dt.timedelta(days=i) for i in range(4)]
            r = w.daily(days)
            self.assertEqual(r["days_used"], 2)
            self.assertEqual(r["sessions_per_day"], 400)
            self.assertEqual([x["date"] for x in r["days_left_out"]], ["2026-12-13", "2026-12-14"])

    def test_network_added_and_removed(self):
        with tempfile.TemporaryDirectory() as root:
            write_registry(root, "2026-12-10", {"a": REG["a"], "b": REG["b"]})
            write_registry(root, "2026-12-16", {"a": REG["a"], "c": REG["c"]})
            w = load(root)
            n = w.network(dt.date(2026, 12, 10), dt.date(2026, 12, 16))
            self.assertEqual((n["added"], n["removed"]), (1, 1))
            self.assertEqual(n["added_by_class"]["DC_150_plus"], 1)
            self.assertEqual(n["removed_by_class"]["DC_under_150"], 1)
            self.assertEqual(n["added_mean_kw"], 300)


if __name__ == "__main__":
    unittest.main()
