import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal

from workstation.instrument import Future, Option, OptionType
from workstation.trade import OptionTrade, Side


class InstrumentTests(unittest.TestCase):
    def setUp(self):
        self.call = Option("XYZ", date(2027, 3, 19), 100, OptionType.CALL, Decimal("100"))

    def test_two_prices_one_contract(self):
        first = OptionTrade(self.call, Side.BUY, 10, Decimal("5"))
        same_call = Option("XYZ", date(2027, 3, 19), 100, OptionType.CALL, Decimal("100.00"))
        second = OptionTrade(same_call, Side.BUY, 15, Decimal("6"))
        self.assertEqual(len({first.instrument, second.instrument}), 1)
        self.assertEqual(first.signed_quantity + second.signed_quantity, 25)
        self.assertEqual(first.cash_flow + second.cash_flow, -14000)

    def test_contract_terms_distinguish_instruments(self):
        contracts = {
            self.call,
            replace(self.call, underlying="ABC"),
            replace(self.call, expiry=date(2027, 6, 18)),
            replace(self.call, multiplier=10),
            replace(self.call, option_type=OptionType.PUT),
            replace(self.call, strike=Decimal("105")),
        }
        self.assertEqual(len(contracts), 6)

    def test_future_cannot_generate_an_option_premium(self):
        future = Future("XYZ", self.call.expiry, 10)
        with self.assertRaises(TypeError):
            OptionTrade(future, Side.BUY, 2, Decimal("5000"))

    def test_invalid_terms(self):
        for changes in (dict(multiplier=0), dict(underlying=" "), dict(strike=Decimal("-1"))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.call, **changes)
        with self.assertRaises(TypeError):
            replace(self.call, expiry="2027-03-19")
        with self.assertRaises(TypeError):
            replace(self.call, option_type="CALL")
