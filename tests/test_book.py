import unittest
from datetime import date, datetime, time, timezone
from decimal import Decimal as D

from workstation.book import TradingBook
from workstation.booking import Execution, TradeRegistry
from workstation.instrument import Future, Option, OptionType
from workstation.trade import FutureTrade, OptionTrade, Side


class TradingBookTests(unittest.TestCase):
    def setUp(self):
        self.registry = TradeRegistry()
        self.book = TradingBook(self.registry, "EQD", D(100000))
        expiry = date(2027, 3, 19)
        self.call = Option("XYZ", expiry, 100, OptionType.CALL, D(100))
        self.put = Option("XYZ", expiry, 100, OptionType.PUT, D(95))
        self.future = Future("XYZ", expiry, 10)
        self.now = datetime(2026, 12, 23, 11, 30, tzinfo=timezone.utc)
        self.close = datetime.combine(self.now.date(), time.max, timezone.utc)

    def add(self, trade, book="EQD", when=None):
        timestamp = when or self.now.replace(day=22)
        self.registry.book(Execution(str(len(self.registry)), timestamp, "TD", book, "A", trade))

    def view(self, marks):
        return self.book.snapshot(self.now, marks, previous_close_nav=D(100000))

    def test_settlement_transfers_pnl_without_changing_nav(self):
        self.add(OptionTrade(self.call, Side.BUY, 10, D(5)))
        self.add(OptionTrade(self.put, Side.SELL, 15, D(3)))
        self.add(FutureTrade(self.future, Side.BUY, 4, D(5000)))
        self.book.ledger.settle(date(2026, 12, 22), self.future, D(5025))
        self.book.ledger.settle(self.close.date(), self.future, D(5045))
        marks = {self.call: D("7.5"), self.put: D("2.5"), self.future: D(5045)}
        before = self.book.snapshot(self.now, marks, previous_close_nav=D(103500))
        after = self.book.snapshot(self.close, marks, previous_close_nav=D(103500))
        self.assertEqual((before.cash, before.settled_futures, before.unsettled_futures),
                         (100500, 1000, 800))
        self.assertEqual((after.cash, after.settled_futures, after.unsettled_futures),
                         (101300, 1800, 0))
        for row in (before, after):
            self.assertEqual((row.option_value, row.unrealized_options), (3750, 3250))
            self.assertEqual((row.nav, row.daily_pnl, row.cumulative_pnl), (105050, 1550, 5050))
            self.assertEqual(row.reconciliation_error, 0)

    def test_no_later_trades_or_other_books(self):
        self.add(OptionTrade(self.call, Side.BUY, 1, D(5)), when=self.now)
        self.add(OptionTrade(self.call, Side.SELL, 1, D(7)), when=self.now.replace(hour=12))
        self.add(FutureTrade(self.future, Side.SELL, 1, D(20)), book="OTHER")
        self.assertEqual(self.view({self.call: D(6)}).nav, 100100)

    def test_closed_trades_need_no_marks(self):
        self.add(OptionTrade(self.call, Side.BUY, 1, D(5)))
        self.add(OptionTrade(self.call, Side.SELL, 1, D(7)))
        self.add(FutureTrade(self.future, Side.SELL, 2, D(100)))
        self.add(FutureTrade(self.future, Side.BUY, 2, D(105)))
        row = self.view({})
        self.assertEqual((row.realized_options, row.unsettled_futures), (200, -100))
        self.assertEqual((row.nav, row.reconciliation_error), (100100, 0))

    def test_missing_or_invalid_marks(self):
        self.add(OptionTrade(self.call, Side.BUY, 1, D(5)))
        for marks in ({}, {self.call: D(-1)}, {self.call: D("NaN")}):
            with self.assertRaises(ValueError):
                self.view(marks)
        self.add(FutureTrade(self.future, Side.BUY, 2, D(100)))
        with self.assertRaises(ValueError):
            self.view({self.call: D(5)})

    def test_no_naive_timestamp(self):
        with self.assertRaises(ValueError):
            self.book.snapshot(self.now.replace(tzinfo=None), {}, previous_close_nav=D(100000))
