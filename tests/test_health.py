"""python -m unittest discover tests"""
import os, sys, json, gzip, tempfile, unittest, importlib, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "pipeline"))
DAY = dt.date(2026, 12, 15)          # winter: Lisbon = UTC


def make_store(root, minutes, report=True, streaks=True):
    for m in minutes:
        t = dt.datetime(2026, 12, 15, tzinfo=dt.timezone.utc) + dt.timedelta(minutes=m, seconds=4)
        d = os.path.join(root, "samples", t.date().isoformat()); os.makedirs(d, exist_ok=True)
        with gzip.open(os.path.join(d, t.strftime("%H%M") + ".json.gz"), "wt") as f:
            json.dump({"pub": t.isoformat().replace("+00:00", "Z"), "c": "A"}, f)
    os.makedirs(os.path.join(root, "reports"), exist_ok=True)
    if report:
        r = {"date": DAY.isoformat(), **({"out_of_order_streaks": {}} if streaks else {})}
        for n in (DAY.isoformat(), "latest"):
            json.dump(r, open(os.path.join(root, "reports", n + ".json"), "w"))


class HealthTest(unittest.TestCase):
    def run_check(self, **kw):
        with tempfile.TemporaryDirectory() as root:
            make_store(root, **kw)
            os.environ["DATA_DIR"] = root
            import health; importlib.reload(health)
            return health.check(DAY)

    def test_full_day_passes(self):
        r = self.run_check(minutes=range(0, 1440, 5))
        self.assertTrue(r["ok"], r); self.assertEqual(r["samples"], 288); self.assertEqual(r["warnings"], [])

    def test_gap_over_30_min_fails(self):
        r = self.run_check(minutes=[m for m in range(0, 1440, 5) if not 600 <= m < 640])
        self.assertFalse(r["ok"]); self.assertTrue(any("gap" in f for f in r["fails"]), r)

    def test_low_coverage_fails(self):
        r = self.run_check(minutes=range(0, 1440, 6))   # 240 samples, 83%, no gap over 30 min
        self.assertFalse(r["ok"]); self.assertTrue(any("coverage" in f for f in r["fails"]), r)

    def test_missing_report_fails(self):
        r = self.run_check(minutes=range(0, 1440, 5), report=False)
        self.assertIn("report missing", r["fails"])

    def test_old_report_only_warns(self):
        r = self.run_check(minutes=range(0, 1440, 5), streaks=False)
        self.assertTrue(r["ok"]); self.assertEqual(len(r["warnings"]), 1)


if __name__ == "__main__":
    unittest.main()
