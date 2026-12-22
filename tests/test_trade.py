import unittest
from decimal import Decimal

from workstation.trade import OptionTrade, Side

CALL = "XYZ-20270319-C100"
PUT = "XYZ-20270319-P95"


class OptionTradeTests(unittest.TestCase):
    def test_sell_receives_premium(self):
        trade = OptionTrade(CALL, Side.SELL, 10, Decimal("5"), 100)
        self.assertEqual(trade.signed_quantity, -10)
        self.assertEqual(trade.cash_flow, 5000)

    def test_t004_buy_pays_premium(self):
        trade = OptionTrade(CALL, Side.BUY, 8, Decimal("4"), 100)
        self.assertEqual(trade.signed_quantity, 8)
        self.assertEqual(trade.cash_flow, -3200)

    def test_four_trades_cross_from_short_to_long(self):
        trades = [
            OptionTrade(CALL, Side.SELL, 10, Decimal("5"), 100),
            OptionTrade(CALL, Side.BUY, 4, Decimal("4.50"), 100),
            OptionTrade(PUT, Side.BUY, 5, Decimal("2"), 100),
            OptionTrade(CALL, Side.BUY, 8, Decimal("4"), 100),
        ]
        calls = sum(t.signed_quantity for t in trades if t.instrument == CALL)
        puts = sum(t.signed_quantity for t in trades if t.instrument == PUT)
        cash = sum(t.cash_flow for t in trades)
        self.assertEqual((calls, puts), (2, 5))
        self.assertEqual(cash, -1000)
        self.assertEqual(cash + calls * 4 * 100 + puts * 2 * 100, 800)

    def test_reject_invalid_contract_counts(self):
        for quantity in (0, -1, 1.5):
            with self.subTest(quantity=quantity), self.assertRaises(ValueError):
                OptionTrade(CALL, Side.BUY, quantity, Decimal("4"), 100)

    def test_reject_negative_premium(self):
        with self.assertRaises(ValueError):
            OptionTrade(CALL, Side.BUY, 1, Decimal("-1"), 100)
