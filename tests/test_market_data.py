import unittest
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from workstation.market_data import MarketData


class MarketDataTests(unittest.TestCase):
    def setUp(self):
        local = datetime(2026, 12, 22, 11, 30, tzinfo=timezone(timedelta(hours=1)))
        self.market = MarketData("XYZ", local, Decimal("100"), Decimal("0.03"),
                                 Decimal("0.01"), Decimal("0.20"))

    def test_annual_decimal_units(self):
        self.assertEqual(self.market.net_carry_rate, Decimal("0.02"))
        self.assertEqual(format(self.market.volatility, ".0%"), "20%")

    def test_negative_rate_and_carry(self):
        market = replace(self.market, risk_free_rate=Decimal("-0.005"))
        self.assertEqual(market.net_carry_rate, Decimal("-0.015"))

    def test_utc_timestamp(self):
        self.assertEqual(self.market.as_of.isoformat(), "2026-12-22T10:30:00+00:00")
        with self.assertRaises(ValueError):
            replace(self.market, as_of=datetime(2026, 12, 22))

    def test_snapshot_is_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            self.market.spot = Decimal(101)

    def test_numeric_inputs(self):
        for field in ("spot", "risk_free_rate", "dividend_yield", "volatility"):
            with self.subTest(field=field), self.assertRaises(TypeError):
                replace(self.market, **{field: 0.1})
            with self.subTest(field=field), self.assertRaises(ValueError):
                replace(self.market, **{field: Decimal("NaN")})

    def test_contract_boundaries(self):
        for change in (dict(underlying=" XYZ"), dict(spot=Decimal(0)),
                       dict(volatility=Decimal("-0.01"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(self.market, **change)
        self.assertEqual(replace(self.market, volatility=Decimal(0)).volatility, 0)
