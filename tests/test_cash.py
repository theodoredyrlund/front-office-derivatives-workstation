import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from workstation.blotter import TradeBlotter
from workstation.booking import Execution, TradeRegistry
from workstation.cash import CashLedger
from workstation.instrument import Future, Option, OptionType
from workstation.position import PositionBook
from workstation.trade import FutureTrade, OptionTrade, Side


class CashTests(unittest.TestCase):
    def setUp(self):
        self.registry = TradeRegistry()
        self.ledger = CashLedger(self.registry, "EQD", Decimal(100000))
        self.future = Future("XYZ", date(2027, 3, 19), 10)
        self.day = date(2026, 12, 22)
        self.next_day = date(2026, 12, 23)

    def add(self, trade, day=22, book="EQD"):
        time = datetime(2026, 12, day, 9, tzinfo=timezone.utc)
        e = Execution(str(len(self.registry)), time, "TD", book, "A", trade)
        self.registry.book(e)
        return e

    def test_exercise_and_independent_pnl(self):
        call = Option("XYZ", self.future.expiry, 100, OptionType.CALL, Decimal(100))
        put = Option("XYZ", self.future.expiry, 100, OptionType.PUT, Decimal(95))
        self.add(OptionTrade(call, Side.BUY, 10, Decimal(5)))
        self.add(OptionTrade(put, Side.SELL, 15, Decimal(3)))
        trade = FutureTrade(self.future, Side.BUY, 4, Decimal(5000))
        self.add(trade)
        self.assertEqual((trade.notional, trade.cash_flow), (200000, 0))
        self.assertEqual(self.ledger.balance, 99500)
        self.assertIn("FUT", TradeBlotter(self.registry).render(instrument=self.future))
        self.ledger.settle(self.day, self.future, Decimal(5025))
        rows = self.ledger.entries()
        self.assertEqual([r.balance for r in rows], [95000, 99500, 100500])
        positions = PositionBook(self.registry).snapshot()
        self.assertEqual(len(positions), 2)
        c, p = positions["EQD", call], positions["EQD", put]
        nav = self.ledger.balance + (c.quantity * 6 + p.quantity * 2) * 100
        pnl = c.total_pnl(Decimal(6)) + p.total_pnl(Decimal(2)) + rows[-1].amount
        self.assertEqual((nav, pnl, nav - pnl), (103500, 3500, 100000))

    def test_replay_conflict_and_next_day(self):
        e = self.add(FutureTrade(self.future, Side.BUY, 4, Decimal(5000)))
        self.registry.book(e)
        self.assertTrue(self.ledger.settle(self.day, self.future, Decimal(5025)))
        self.assertFalse(self.ledger.settle(self.day, self.future, Decimal(5025)))
        with self.assertRaises(ValueError):
            self.ledger.settle(self.day, self.future, Decimal(5026))
        self.ledger.settle(self.next_day, self.future, Decimal(5015))
        self.assertEqual([r.amount for r in self.ledger.entries()], [1000, -400])

    def test_short_closed_intraday(self):
        self.add(FutureTrade(self.future, Side.SELL, 2, Decimal(5000)))
        self.add(FutureTrade(self.future, Side.BUY, 2, Decimal(4990)))
        self.ledger.settle(self.day, self.future, Decimal(5010))
        self.ledger.settle(self.next_day, self.future, Decimal(5020))
        self.assertEqual([r.amount for r in self.ledger.entries()], [200])

    def test_late_partial_close_and_book_isolation(self):
        self.add(FutureTrade(self.future, Side.BUY, 2, Decimal(100)))
        self.add(FutureTrade(self.future, Side.BUY, 3, Decimal(100)), book="OTHER")
        self.ledger.settle(self.next_day, self.future, Decimal(105))
        self.ledger.settle(self.day, self.future, Decimal(110))
        self.add(FutureTrade(self.future, Side.SELL, 1, Decimal(112)), day=23)
        self.assertEqual([r.amount for r in self.ledger.entries()], [200, -30])

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.ledger.settle(self.day, self.future, Decimal("NaN"))
        with self.assertRaises(ValueError):
            FutureTrade(self.future, Side.BUY, 0, Decimal(1))
        self.assertEqual(self.ledger.balance, 100000)
