import unittest
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

from workstation.booking import Execution, TradeRegistry
from workstation.instrument import Option, OptionType
from workstation.position import Position, PositionBook
from workstation.trade import OptionTrade, Side


class PositionTests(unittest.TestCase):
    def setUp(self):
        self.call = Option("XYZ", date(2027, 3, 19), 100, OptionType.CALL, Decimal(100))
        self.start = Position(self.call)

    def trade(self, qty, price):
        return OptionTrade(self.call, Side.BUY if qty > 0 else Side.SELL, abs(qty), Decimal(price))

    def test_long_to_short_and_cash_reconciliation(self):
        pos = self.start
        cash = Decimal(0)
        mark = Decimal(4)
        for qty, price, net, avg, realized in [
            (10, 5, 10, 5, 0), (20, 8, 30, 7, 0),
            (-15, 9, 15, 7, 3000), (-25, 6, -10, 6, 1500),
        ]:
            trade = self.trade(qty, price)
            cash += trade.cash_flow
            pos = pos.apply(trade)
            self.assertEqual((pos.quantity, pos.average_price, pos.realized_pnl), (net, avg, realized))
            self.assertEqual(pos.total_pnl(mark), cash + net * mark * 100)
        self.assertEqual(pos.unrealized_pnl(mark), 2000)
        self.assertEqual(pos.total_pnl(mark), 3500)

    def test_short_increase_cover_and_reverse(self):
        pos = self.start.apply(self.trade(-2, 8)).apply(self.trade(-4, 5))
        pos = pos.apply(self.trade(2, 4))
        self.assertEqual((pos.quantity, pos.average_price, pos.realized_pnl), (-4, 6, 400))
        pos = pos.apply(self.trade(7, 8))
        self.assertEqual((pos.quantity, pos.average_price, pos.realized_pnl), (3, 8, -400))

    def test_flat_and_reopen(self):
        flat = self.start.apply(self.trade(3, 5)).apply(self.trade(-3, 6))
        self.assertIsNone(flat.average_price)
        self.assertEqual(flat.unrealized_pnl(Decimal(4)), 0)
        reopened = flat.apply(self.trade(-2, 9))
        self.assertEqual((reopened.average_price, reopened.realized_pnl), (9, 300))

    def test_repeating_average_full_close(self):
        pos = self.start.apply(self.trade(2, 1)).apply(self.trade(1, 2))
        self.assertEqual(pos.apply(self.trade(-3, 2)).realized_pnl, 200)

    def test_separate_books_contracts_replay_and_late_execution(self):
        registry = TradeRegistry()
        view = PositionBook(registry)
        a = Execution("A", datetime(2026, 12, 22, tzinfo=timezone.utc),
                      "TD", "EQD", "X", self.trade(10, 5))
        b = replace(a, trade_id="B", trade=self.trade(-10, 7))
        c = replace(a, trade_id="C", trade=self.trade(5, 9))
        put = replace(self.call, option_type=OptionType.PUT)
        for e in (c, b, a, a, replace(a, trade_id="D", book="HEDGE"),
                  replace(a, trade_id="E", trade=replace(a.trade, instrument=put))):
            registry.book(e)
        rows = view.snapshot()
        self.assertEqual(len(rows), 3)
        pos = rows["EQD", self.call]
        self.assertEqual((pos.quantity, pos.average_price, pos.realized_pnl), (5, 9, 2000))
        self.assertEqual(rows["HEDGE", self.call].quantity, 10)
        self.assertEqual(rows["EQD", put].quantity, 10)

    def test_invalid_mark_and_contract(self):
        for price in ("-1", "NaN", "Infinity"):
            with self.assertRaises(ValueError):
                self.start.total_pnl(Decimal(price))
        with self.assertRaises(ValueError):
            self.start.apply(replace(self.trade(1, 5), instrument=replace(self.call, multiplier=10)))
