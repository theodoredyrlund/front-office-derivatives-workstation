import unittest
from decimal import Decimal as D
from itertools import product

from workstation.making import FUT, LIMITS, metrics, optimize, quote
from workstation.session import read_day, run


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.events = read_day()
        self.s = self.events[1].surface
        self.call = self.events[1].option

    def test_grid_bounds_and_calendar(self):
        self.assertAlmostEqual(self.s.vol(self.call.expiry, 105), .205)
        self.assertAlmostEqual(self.s.vol(self.call.expiry, 102.5), .2075)
        with self.assertRaises(ValueError):
            self.s.vol(self.call.expiry, 150)
        self.s.grid[self.call.expiry][2] = (100, .01)
        with self.assertRaises(ValueError):
            self.s.check()

    def test_nonconvex_smile(self):
        day = max(self.s.grid)
        self.s.grid[day][2] = (100, .8)
        with self.assertRaisesRegex(ValueError, "butterfly"):
            self.s.check()

    def test_skew(self):
        bid = [quote(self.s, self.call, n, 6).bid for n in (-6, 0, 6)]
        self.assertGreater(bid[0], bid[1])
        self.assertGreater(bid[1], bid[2])
        self.assertEqual(bid[1], D("4.48"))

    def test_optimum_and_stress(self):
        plan = optimize(self.s, {self.call: -6})
        self.assertEqual(plan.order, 27)
        actual = metrics(self.s, {self.call: -6, FUT: 27})
        for a,b in zip(plan.stresses, actual[3]):
            self.assertAlmostEqual(a,b)
        self.assertIsNone(optimize(self.s, {self.call: -6}, max_order=1))
        self.assertIsNone(optimize(self.s, {self.call: -6}, max_position=2))
        self.assertIsNone(optimize(self.s, {self.call: -6}, max_loss=1))

    def test_automatic_day(self):
        rows = run(self.events)
        self.assertEqual([x["hedge"] for x in rows], [0,27,16,25,1,-42,-14,0])
        self.assertEqual(rows[1]["cash"], 102760)
        self.assertEqual(rows[4]["status"], "Bloquée")
        self.assertNotIn("R4", [f[0] for f in rows[4]["fills"]])
        self.assertEqual(rows[-1]["unsettled"], 0)
        self.assertAlmostEqual(rows[-1]["nav"], 99468.666963, places=5)
        self.assertAlmostEqual(rows[-1]["explain"]["cost"], -25)

    def test_all_paths(self):
        prefixes = {}
        for branch in product("AR", repeat=6):
            key = "".join(branch)
            rows = run(self.events, key)
            for i, row in enumerate(rows):
                prefix = (i,key[:i])
                self.assertEqual(prefixes.setdefault(prefix,row),row)
                self.assertLessEqual(abs(row["delta"]*row["spot"]), LIMITS.cash_delta)
                self.assertLessEqual(abs(row["gamma"]), LIMITS.cash_gamma_1pct)
                self.assertLessEqual(abs(row["vega"]), LIMITS.vega)
                self.assertGreaterEqual(min(row["stress"]), -2000)
                self.assertAlmostEqual(row["nav"]-100000, sum(row["explain"].values()))
        self.assertEqual(run(self.events,"RRRRRR")[-1]["nav"], 100000)

    def test_decline_and_replay(self):
        self.assertEqual(run(self.events,"R")[1]["fills"], [])
        self.assertEqual(run(self.events),run(self.events,"AAAAAA"))
        with self.assertRaises(ValueError):
            run(self.events,"X")

    def test_pretrade_estimate_matches_fill(self):
        rows = run(self.events)
        q = rows[1]["rfq"]
        self.assertEqual(q["premium"], 2760)
        self.assertAlmostEqual(q["cost"], 5.4)
        self.assertAlmostEqual(q["net"], rows[1]["pnl"])
        self.assertAlmostEqual(q["traded"][0], -27117.256024, places=5)
        for row in rows[1:-1]:
            q = row["rfq"]
            if q["possible"]:
                self.assertAlmostEqual(q["covered"][0], row["delta"]*row["spot"])
                self.assertAlmostEqual(q["covered"][3], min(row["stress"]))
            else:
                self.assertEqual(q["blockers"], ["gamma", "vega"])
                self.assertIsNone(q["net"])
                self.assertIsNone(q["covered"])

    def test_comparison_uses_one_market_snapshot(self):
        rows = run(self.events)
        q = rows[2]["rfq"]
        self.assertAlmostEqual(q["before"][0], 2761.949499, places=5)
        self.assertNotEqual(q["before"][0], rows[1]["delta"]*rows[1]["spot"])
        self.assertAlmostEqual(q["traded"][0]-q["before"][0],
                               metrics(self.events[2].surface, {self.events[2].option: 4})[0]*99)

    def test_residual_and_limit_usage(self):
        rows = run(self.events)
        self.assertEqual([r["time"] for r in rows if abs(r["residual_move"])>50], ["15:00"])
        self.assertAlmostEqual(sum(r["residual_move"] for r in rows), rows[-1]["explain"]["residual"])
        self.assertAlmostEqual(rows[1]["usage"][0], abs(rows[1]["delta"]*101)/LIMITS.cash_delta)

    def test_objective_against_independent_repricing(self):
        base = {self.call: -6}
        results = []
        for h in range(-60,61):
            d,g,v,stress = metrics(self.s, {**base, FUT:h})
            cost = .2*abs(h)
            if (abs(d*101)<=1500 and abs(g)<=40 and abs(v)<=450 and
                    min(stress)-cost>=-2000):
                results.append(((d*1.01)**2 + 5*cost, h))
        optimum = optimize(self.s, base)
        self.assertEqual(min(results)[1], optimum.order)
        self.assertAlmostEqual(min(results)[0], optimum.score)
