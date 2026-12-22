"""Consolidated EUR valuation for a book starting with cash only."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Mapping

from .booking import TradeRegistry
from .cash import CashLedger
from .instrument import Instrument
from .position import PositionBook

ZERO = Decimal(0)


@dataclass(frozen=True)
class BookSnapshot:
    book: str
    as_of: datetime
    opening_nav: Decimal
    previous_close_nav: Decimal
    cash: Decimal
    option_value: Decimal
    realized_options: Decimal
    unrealized_options: Decimal
    settled_futures: Decimal
    unsettled_futures: Decimal

    @property
    def nav(self):
        return self.cash + self.option_value + self.unsettled_futures

    @property
    def cumulative_pnl(self):
        return self.nav - self.opening_nav

    @property
    def daily_pnl(self):
        return self.nav - self.previous_close_nav

    @property
    def reconciliation_error(self):
        components = (self.realized_options + self.unrealized_options
                      + self.settled_futures + self.unsettled_futures)
        return self.cumulative_pnl - components


class TradingBook:
    def __init__(self, registry: TradeRegistry, book: str, opening: Decimal):
        self.ledger = CashLedger(registry, book, opening)
        self._positions = PositionBook(registry)
        self._book = book
        self._opening = opening

    def snapshot(self, as_of: datetime, marks: Mapping[Instrument, Decimal],
                 *, previous_close_nav: Decimal) -> BookSnapshot:
        if not isinstance(previous_close_nav, Decimal) or not previous_close_nav.is_finite():
            raise ValueError("Supply the previous close NAV as a finite Decimal")
        rows, futures = self.ledger.replay(as_of)
        cash = rows[-1].balance if rows else self._opening
        settled = sum((r.amount for r in rows if r.kind == "variation_margin"), ZERO)

        def mark(contract, quantity):
            if not quantity:
                return ZERO
            price = marks.get(contract)
            if not isinstance(price, Decimal) or not price.is_finite():
                raise ValueError(f"Missing or invalid mark for {contract}")
            return price

        value = realized = unrealized = ZERO
        for position in self._positions.snapshot(as_of, self._book).values():
            option = position.instrument
            price = mark(option, position.quantity)
            value += position.quantity * price * option.multiplier
            realized += position.realized_pnl
            unrealized += position.unrealized_pnl(price)

        unsettled = ZERO
        for future, (qty, basis) in futures.items():
            unsettled += (qty * mark(future, qty) - basis) * future.multiplier
        return BookSnapshot(self._book, as_of, self._opening, previous_close_nav,
                            cash, value, realized, unrealized, settled, unsettled)
