import unittest
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D
from math import exp

from workstation.book import TradingBook, ValuationError
from workstation.booking import Execution, TradeRegistry
from workstation.instrument import Future, Option, OptionType
from workstation.market_data import MarketData
from workstation.portfolio import reprice
from workstation.pricing import European, forward, year_fraction
from workstation.quality import Policy, Quote, Severity, validate
from workstation.trade import FutureTrade, OptionTrade, Side


class PricingTests(unittest.TestCase):
    def setUp(self):
        self.end = datetime.combine(date(2027, 6, 22), time.max, timezone.utc)
        self.at = self.end - timedelta(days=182.5)
        self.m = MarketData("XYZ", self.at, D(100), D(".03"), D(".01"), D(".2"))
        self.call = Option("XYZ", self.end.date(), 100, OptionType.CALL, D(105))
        self.put = replace(self.call, option_type=OptionType.PUT)
        self.future = Future("XYZ", self.end.date(), 10)

    def test_quality(self):
        for age, expected in [(-1, Severity.ERROR), (60, Severity.VALID),
                              (61, Severity.WARNING), (301, Severity.ERROR)]:
            self.assertEqual(validate(self.m, self.at + timedelta(seconds=age)).severity, expected)
        for vol in ("0", "2.5"):
            self.assertEqual(validate(replace(self.m, volatility=D(vol)), self.at).severity,
                             Severity.WARNING)
        self.assertEqual(validate(None, self.at).severity, Severity.ERROR)
        self.assertEqual(validate(replace(self.m, risk_free_rate=D("-.005")), self.at).severity,
                         Severity.VALID)
        self.assertEqual(validate(self.m, self.at, Policy(high_vol=D(".1"))).severity, Severity.WARNING)

    def test_clock_and_forward(self):
        self.assertEqual(year_fraction(self.at, self.end.date()), .5)
        self.assertAlmostEqual(forward(self.m, self.end.date(), self.at), 101.0050167084)
        with self.assertRaises(ValueError):
            year_fraction(self.end + timedelta(seconds=1), self.end.date())

    def test_benchmark(self):
        at = self.end - timedelta(days=365)
        m = replace(self.m, as_of=at, dividend_yield=D(0), risk_free_rate=D(".05"))
        for contract, expected in [(self.call, 10.4505835722), (self.put, 5.5735260223)]:
            self.assertAlmostEqual(European(replace(contract, strike=D(100)), m, at).price(),
                                   expected, places=9)

    def test_parity_bounds_and_iv(self):
        for strike in (85, 100, 105, 120):
            c, p = [European(replace(o, strike=D(strike)), self.m, self.at)
                    for o in (self.call, self.put)]
            for vol in (.1, .2, .8, 2.5):
                self.assertAlmostEqual(c.price(vol)-p.price(vol),
                                       100*exp(-.005)-strike*exp(-.015), places=10)
                for model in (c, p):
                    self.assertGreaterEqual(model.price(vol), model.price(0))
                    self.assertAlmostEqual(model.implied_vol(model.price(vol)), vol, places=8)

    def test_iv_rejects_impossible_prices(self):
        model = European(self.call, self.m, self.at)
        for premium in (-1, 100, float("nan")):
            with self.assertRaises(ValueError):
                model.implied_vol(premium)

    def test_expiry_and_zero_vol(self):
        put = European(self.put, self.m, self.end)
        self.assertEqual(put.price(), 5)
        with self.assertRaises(ValueError):
            put.implied_vol(5)
        model = European(self.put, replace(self.m, volatility=D(0)), self.at)
        self.assertAlmostEqual(model.price(), 105*exp(-.015)-100*exp(-.005))
        with self.assertRaises(ValueError):
            model.greeks()

    def test_five_greeks_against_central_differences(self):
        m = replace(self.m, as_of=self.at-timedelta(days=1))
        for contract in (self.call, self.put):
            model = European(contract, m, self.at)
            g = model.greeks()

            def bump(field, dx):
                data = replace(m, **{field: getattr(m, field)+D(str(dx))})
                return European(contract, data, self.at).price()

            up, down = bump("spot", .01), bump("spot", -.01)
            self.assertAlmostEqual(g.delta, (up-down)/.02, places=6)
            self.assertAlmostEqual(g.gamma, (up+down-2*model.price())/.0001, places=6)
            for field, greek in [("volatility", g.vega), ("risk_free_rate", g.rho)]:
                self.assertAlmostEqual(greek, (bump(field, .00001)-bump(field, -.00001))/.002)
            dt = timedelta(minutes=1)
            change = (European(contract, m, self.at+dt).price()
                      - European(contract, m, self.at-dt).price())
            self.assertAlmostEqual(g.theta, change*720)

    def test_quote(self):
        q = Quote(D("3.9"), D("4.1"), self.at)
        self.assertEqual((q.mid, q.spread, q.exit_price(2), q.exit_price(-2)),
                         (4, D(".2"), q.bid, q.ask))
        with self.assertRaises(ValueError):
            replace(q, bid=D(5))

    def test_mixed_portfolio(self):
        registry = TradeRegistry()
        book = TradingBook(registry, "EQD", D(100000))
        for i, t in enumerate([OptionTrade(self.call, Side.BUY, 10, D("3.8")),
                               FutureTrade(self.future, Side.SELL, 2, D(101))]):
            registry.book(Execution(str(i), self.at, "TD", "EQD", "X", t))
        quotes = {self.call: Quote(D("3.9"), D("4.1"), self.at),
                  self.future: Quote(D("100.95"), D("101.05"), self.at)}
        for mode, expected in [("model", "165.60"), ("mid", "200"), ("exit", "99")]:
            data = {"XYZ": self.m} if mode == "model" else quotes
            row = reprice(book, self.at, D(100000), data, mode).snapshot
            self.assertEqual(round(row.daily_pnl, 2), D(expected))
            self.assertEqual(row.reconciliation_error, 0)
        for mode, data in [("model", {"XYZ": self.m}), ("mid", quotes)]:
            with self.assertRaises(ValuationError):
                reprice(book, self.at+timedelta(minutes=6), D(100000), data, mode)
            with self.assertRaises(ValuationError):
                reprice(book, self.at, D(100000), {}, mode)
        self.assertTrue(reprice(book, self.at+timedelta(minutes=2), D(100000),
                                {"XYZ": self.m}).warnings)
