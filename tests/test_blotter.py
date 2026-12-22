import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from workstation.blotter import TradeBlotter
from workstation.booking import Execution, TradeRegistry
from workstation.instrument import Option, OptionType
from workstation.trade import OptionTrade, Side


class BlotterTests(unittest.TestCase):
    def setUp(self):
        self.registry = TradeRegistry()
        self.view = TradeBlotter(self.registry)
        self.call = Option("XYZ", date(2027, 3, 19), 100, OptionType.CALL, Decimal("100"))
        trade = OptionTrade(self.call, Side.BUY, 10, Decimal("5.00"))
        local = datetime(2026, 12, 22, 0, 30, tzinfo=timezone(timedelta(hours=1)))
        self.buy = Execution("T001", local, "TD", "EQD", "A", trade)
        self.sell = replace(self.buy, trade_id="T002", executed_at=local + timedelta(hours=1),
                            trade=replace(trade, side=Side.SELL, premium=Decimal("6.00")))

    def test_round_trip_and_replay(self):
        for e in (self.sell, self.buy, self.buy):
            self.registry.book(e)
        rows = self.view.query()
        self.assertEqual(rows, (self.buy, self.sell))
        self.assertEqual(sum(e.trade.signed_quantity for e in rows), 0)
        self.assertEqual(sum(e.trade.cash_flow for e in rows), 1000)

    def test_each_filter_and_utc_midnight(self):
        other = replace(self.sell, book="OTHER", trader="AB", counterparty="B",
                        trade=replace(self.sell.trade, instrument=replace(self.call, strike=Decimal("105"))))
        self.registry.book(self.buy)
        self.registry.book(other)
        for key, value in dict(day=date(2026, 12, 21), trade_id="T001", book="EQD",
                               trader="TD", counterparty="A", instrument=self.call, side=Side.BUY).items():
            with self.subTest(key=key):
                self.assertEqual(self.view.query(**{key: value}), (self.buy,))

    def test_filters_combine_without_changing_registry(self):
        self.registry.book(self.buy)
        self.registry.book(self.sell)
        self.assertEqual(self.view.query(trade_id="T001", side=Side.SELL), ())
        self.assertEqual(self.view.query(book="EQD", side=Side.BUY), (self.buy,))
        self.assertEqual(len(self.registry), 2)

    def test_snapshot_and_equal_time_order(self):
        self.registry.book(replace(self.buy, trade_id="T003"))
        snapshot = self.view.query()
        self.registry.book(self.buy)
        self.assertEqual(len(snapshot), 1)
        self.assertEqual(self.view.query()[0], self.buy)

    def test_render_filtered_cash(self):
        self.registry.book(self.buy)
        self.registry.book(self.sell)
        table = self.view.render(side=Side.SELL)
        self.assertIn("+6000.00", table)
        self.assertIn("2026-12-22 00:30:00", table)
        self.assertNotIn("T001", table)
