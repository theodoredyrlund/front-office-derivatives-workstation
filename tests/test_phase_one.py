"""Cross-module acceptance tests with hand-calculated EUR results."""

import unittest
from dataclasses import replace
from datetime import date, datetime, time, timezone
from decimal import Decimal as D

from workstation.book import TradingBook, ValuationError
from workstation.booking import Execution, TradeRegistry
from workstation.instrument import Future, Option, OptionType
from workstation.trade import FutureTrade, OptionTrade, Side


def instant(day, clock=time.max):
    return datetime.combine(date(2026, 12, day), clock, timezone.utc)


class PhaseOneTests(unittest.TestCase):
    def setUp(self):
        self.registry = TradeRegistry()
        self.book = TradingBook(self.registry, "EQD", D(100000))
        self.call = Option("XYZ", date(2027, 3, 19), 100, OptionType.CALL, D(100))
        self.future = Future("XYZ", self.call.expiry, 10)

    def fill(self, day, trade):
        item = Execution(str(len(self.registry)), instant(day, time(9)),
                         "TD", "EQD", "Client", trade)
        self.registry.book(item)
        return item

    def test_three_days_reverse_close_and_replay(self):
        # Load all history first so earlier snapshots must ignore later events.
        for day, side, options, premium, futures, price, close in [
            (21, Side.BUY, 3, 5, 2, 100, 110),
            (22, Side.SELL, 4, 7, 3, 115, 112),
            (23, Side.BUY, 1, 6, 1, 109, 108),
        ]:
            self.fill(day, OptionTrade(self.call, side, options, D(premium)))
            item = self.fill(day, FutureTrade(self.future, side, futures, D(price)))
            self.assertFalse(self.registry.book(item))
            self.book.ledger.settle(instant(day).date(), self.future, D(close))

        previous = D(100000)
        for day, marks, cash, nav, daily, vm in [
            (21, {self.call: D(6), self.future: D(110)}, 98700, 100500, 500, 200),
            (22, {self.call: D(8), self.future: D(112)}, 101630, 100830, 330, 130),
            (23, {}, 101060, 101060, 230, 30),
        ]:
            with self.subTest(day=day):
                before = self.book.snapshot(instant(day, time(15)), marks, previous_close_nav=previous)
                after = self.book.snapshot(instant(day), marks, previous_close_nav=previous)
                self.assertEqual((before.unsettled_futures, after.unsettled_futures), (vm, 0))
                self.assertEqual((before.cash, after.cash), (cash - vm, cash))
                for row in (before, after):
                    self.assertEqual((row.nav, row.daily_pnl, row.reconciliation_error), (nav, daily, 0))
                previous = after.nav
        self.assertEqual((after.realized_options, after.futures_from_trades), (700, 360))

    def test_detect_15000_error_in_unsettled_or_cash(self):
        self.fill(21, FutureTrade(self.future, Side.BUY, 2, D(100)))
        row = self.book.snapshot(instant(21), {self.future: D(110)}, previous_close_nav=D(100000))
        self.assertEqual(row.reconciliation_error, 0)
        for field in ("cash", "unsettled_futures"):
            broken = replace(row, **{field: getattr(row, field) + 15000})
            self.assertEqual(broken.reconciliation_error, 15000)

    def test_negative_cash_change_positive_pnl(self):
        self.fill(21, OptionTrade(self.call, Side.BUY, 1000, D(2)))
        row = self.book.snapshot(instant(21), {self.call: D("2.50")}, previous_close_nav=D(100000))
        self.assertEqual((row.cash - row.opening_nav, row.option_value, row.daily_pnl),
                         (-200000, 250000, 50000))

    def test_missing_mark_blocks_then_recovers(self):
        self.fill(21, OptionTrade(self.call, Side.BUY, 1, D(5)))
        with self.assertRaisesRegex(ValuationError, "EQD.*XYZ"):
            self.book.snapshot(instant(21), {}, previous_close_nav=D(100000))
        row = self.book.snapshot(instant(21), {self.call: D(0)}, previous_close_nav=D(100000))
        self.assertEqual(row.nav, 99500)

    def test_expiry_and_ambiguous_symbol(self):
        with self.assertRaises(ValueError):
            replace(self.call, underlying="XYZ ")
        expired = replace(self.call, expiry=instant(21).date())
        trade = OptionTrade(expired, Side.BUY, 1, D(1))
        self.fill(21, trade)
        with self.assertRaises(ValueError):
            self.fill(22, trade)
        with self.assertRaisesRegex(ValuationError, "expired"):
            self.book.snapshot(instant(22), {expired: D(2)}, previous_close_nav=D(100000))

    def test_missing_cutoff_must_not_include_all_history(self):
        with self.assertRaises(ValueError):
            self.book.snapshot(None, {}, previous_close_nav=D(100000))
