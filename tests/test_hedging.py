import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from math import exp

from examples.hedging import CALL, START, LIMITS, inventory, path
from workstation.book import ValuationError
from workstation.hedging import Strategy, backtest
from workstation.instrument import Future, OptionType
from workstation.risk import Limits, portfolio_risk, position_risk


class RiskTests(unittest.TestCase):
    def setUp(self):
        self.positions = inventory()
        self.market = path([100])[0][1]["XYZ"]

    def test_signed_greeks_and_cash_units(self):
        row = position_risk(CALL, -10, self.market, START)
        self.assertAlmostEqual(row.greeks.delta, -417.2505, places=3)
        self.assertAlmostEqual(row.cash_delta, -41725.05, places=2)
        self.assertAlmostEqual(row.cash_gamma_1pct, -13.7466, places=3)
        self.assertAlmostEqual(row.greeks.vega, -274.9313, places=3)
        self.assertAlmostEqual(row.greeks.theta, 17.0251, places=3)
        self.assertAlmostEqual(row.greeks.rho, -188.7968, places=3)

    def test_put_call_synthetic_forward(self):
        put = replace(CALL, option_type=OptionType.PUT)
        row = portfolio_risk({CALL: 1, put: -1}, {"XYZ": self.market}, START).by_symbol["XYZ"]
        self.assertAlmostEqual(row.greeks.delta, 100*exp(-.005))
        self.assertAlmostEqual(row.greeks.gamma, 0)
        self.assertAlmostEqual(row.greeks.vega, 0)

    def test_future_and_symbol_separation(self):
        future = Future("XYZ", CALL.expiry, 10)
        other = replace(CALL, underlying="ABC")
        inputs = {"XYZ": self.market, "ABC": replace(self.market, underlying="ABC")}
        report = portfolio_risk({CALL: -10, future: 2, other: 10}, inputs, START)
        self.assertEqual(len(report.by_symbol), 2)
        self.assertAlmostEqual(report.by_symbol["XYZ"].greeks.delta,
                               report.positions[CALL].greeks.delta + 20*exp(.01))
        self.assertAlmostEqual(report.positions[future].greeks.rho, 10*exp(.01))
        self.assertEqual(report.positions[future].greeks.gamma, 0)

    def test_limit_flags_before_and_after(self):
        s = backtest(self.positions, path([100, 101]), Strategy(limits=LIMITS))[0].steps[0]
        self.assertEqual(s.before, ("cash_delta", "vega"))
        self.assertEqual(s.after, ("vega",))
        self.assertEqual(s.shares, 417)
        self.assertLessEqual(abs(s.residual_delta), .5)

    def test_missing_and_stale(self):
        for inputs in ({}, {"XYZ": self.market}):
            with self.assertRaises(ValuationError):
                portfolio_risk(self.positions, inputs, START+timedelta(minutes=6))

    def test_invalid_parameters(self):
        for params in (dict(band=-1), dict(cost_bps=float("nan")), dict(every=0)):
            with self.assertRaises(ValueError):
                Strategy(**params)
        with self.assertRaises(ValueError):
            Limits(-1, 0, 0)

    def test_no_lookahead_and_close(self):
        a = backtest(self.positions, path([100, 102, 98]), Strategy(cost_bps=2))
        b = backtest(self.positions, path([100, 102, 110]), Strategy(cost_bps=2))
        self.assertEqual(a[:2], b[:2])
        self.assertEqual(a[1].steps[0].hedge_pnl, 417*2)
        self.assertEqual(a[-1].steps[0].shares, 0)
        self.assertEqual(a[-1].steps[0].trade, -a[1].steps[0].shares)
        self.assertAlmostEqual(a[0].cumulative, -8.34)

    def test_band_and_frequency(self):
        data = path([100, 101, 102, 103])
        for strategy in (Strategy(band=50), Strategy(every=2)):
            frames = backtest(self.positions, data, strategy, liquidate=False)
            self.assertEqual(frames[1].steps[0].trade, 0)
            self.assertGreater(frames[2].steps[0].trade, 0)
            self.assertGreater(frames[-1].steps[0].shares, 0)

    def test_reconcile_by_execution_cash_flows(self):
        spots = [100, 102, 99, 103, 98, 101, 100]
        data = path(spots)
        frames = backtest(self.positions, data, Strategy(cost_bps=2))
        unhedged = backtest(self.positions, data, None)
        trades = [f.steps[0].trade for f in frames]
        self.assertEqual(sum(trades), 0)
        stock_cash = -sum(q*s for q, s in zip(trades, spots))
        fees = sum(abs(q)*s for q, s in zip(trades, spots))*.0002
        self.assertAlmostEqual(frames[-1].cumulative, unhedged[-1].cumulative+stock_cash-fees)
        self.assertEqual(stock_cash, -878)
        self.assertAlmostEqual(frames[-1].cumulative, -903.53, places=2)

    def test_pnl_explain_units_and_residual(self):
        data = path([100, 101])
        data[1][1]["XYZ"] = replace(data[1][1]["XYZ"], volatility=D(".21"), risk_free_rate=D(".04"))
        s = backtest(self.positions, data)[1].steps[0]
        g = position_risk(CALL, -10, self.market, START).greeks
        self.assertAlmostEqual(s.explain.delta, g.delta)
        self.assertAlmostEqual(s.explain.gamma, g.gamma/2)
        self.assertAlmostEqual(s.explain.theta, g.theta/96)
        self.assertAlmostEqual(s.explain.vega, g.vega)
        self.assertAlmostEqual(s.explain.rho, g.rho)
        self.assertAlmostEqual(s.net, s.explain.total+s.unexplained+s.hedge_pnl-s.fees)

    def test_bad_history(self):
        for data in ([], path([100]), path([100, 101])[::-1]):
            with self.assertRaises(ValueError):
                backtest(self.positions, data)
