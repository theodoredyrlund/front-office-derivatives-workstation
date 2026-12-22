import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from workstation.booking import Execution, TradeIdConflict, TradeRegistry
from workstation.instrument import Option, OptionType
from workstation.trade import OptionTrade, Side


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.registry = TradeRegistry()
        call = Option("XYZ", date(2027, 3, 19), 100, OptionType.CALL, Decimal("100"))
        self.first = Execution(
            trade_id="T001",
            executed_at=datetime(2026, 12, 22, 9, 30, 1, tzinfo=timezone(timedelta(hours=1))),
            trader="TD", book="EQD", counterparty="CLIENT-A",
            trade=OptionTrade(call, Side.BUY, 10, Decimal("5")),
        )

    def test_three_executions_and_replay_of_second(self):
        executions = [
            replace(self.first, trade_id=f"T00{i+1}",
                    executed_at=self.first.executed_at + timedelta(seconds=i))
            for i in range(3)
        ]
        for message in executions + [replace(executions[1])]:
            self.registry.book(message)
        self.assertEqual(len(self.registry), 3)
        trades = [self.registry.get(e.trade_id).trade for e in executions]
        self.assertEqual(sum(t.signed_quantity for t in trades), 30)
        self.assertEqual(sum(t.cash_flow for t in trades), -15000)

    def test_distinct_ids_even_at_same_instant(self):
        self.assertTrue(self.registry.book(self.first))
        self.assertTrue(self.registry.book(replace(self.first, trade_id="T002")))
        self.assertEqual(len(self.registry), 2)

    def test_same_instant_replayed_in_utc(self):
        self.registry.book(self.first)
        utc_time = datetime(2026, 12, 22, 8, 30, 1, tzinfo=timezone.utc)
        self.assertEqual(self.registry.get("T001").executed_at, utc_time)
        self.assertFalse(self.registry.book(replace(self.first, executed_at=utc_time)))

    def test_conflict_preserves_original(self):
        self.registry.book(self.first)
        for changes in (dict(book="EQD2"), dict(trader="AB"), dict(counterparty="CLIENT-B"),
                        dict(executed_at=self.first.executed_at + timedelta(seconds=1)),
                        dict(trade=replace(self.first.trade, quantity=20))):
            with self.subTest(changes=changes):
                with self.assertRaises(TradeIdConflict):
                    self.registry.book(replace(self.first, **changes))
                self.assertEqual(self.registry.get("T001"), self.first)
                self.assertEqual(len(self.registry), 1)

    def test_required_metadata(self):
        for name in ("trade_id", "trader", "book", "counterparty"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                replace(self.first, **{name: " "})
        with self.assertRaises(ValueError):
            replace(self.first, executed_at=datetime(2026, 12, 22, 9, 30))
