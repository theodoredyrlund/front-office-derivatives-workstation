"""Consolidated EUR valuation for a book starting with cash only."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Mapping

from .booking import TradeRegistry
from .cash import CashLedger
from .instrument import Instrument, Option
from .trade import FutureTrade
from .position import PositionBook

ZERO = Decimal(0)


class ValuationError(ValueError):
    """Stop the snapshot and identify the affected book and instrument."""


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
    futures_from_trades: Decimal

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
                      + self.futures_from_trades)
        return self.cumulative_pnl - components


class TradingBook:
    def __init__(self, registry: TradeRegistry, book: str, opening: Decimal):
        self.ledger = CashLedger(registry, book, opening)
        self._registry = registry
        self._positions = PositionBook(registry)
        self._book = book
        self._opening = opening

    def open_quantities(self, as_of: datetime):
        """Signed option and futures contracts requiring a market mark."""
        if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
            raise ValueError("A timezone-aware valuation timestamp is required")
        quantities = {}
        for e in self._registry.executions():
            if e.book == self._book and e.executed_at <= as_of:
                contract = e.trade.instrument
                quantities[contract] = quantities.get(contract, 0) + e.trade.signed_quantity
        return {key: qty for key, qty in quantities.items() if qty}

    def snapshot(self, as_of: datetime, marks: Mapping[Instrument, Decimal],
                 *, previous_close_nav: Decimal) -> BookSnapshot:
        if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
            raise ValueError("A timezone-aware valuation timestamp is required")
        as_of = as_of.astimezone(timezone.utc)
        if not isinstance(previous_close_nav, Decimal) or not previous_close_nav.is_finite():
            raise ValueError("Supply the previous close NAV as a finite Decimal")
        rows, futures = self.ledger.replay(as_of)
        cash = rows[-1].balance if rows else self._opening
        settled = sum((r.amount for r in rows if r.kind == "variation_margin"), ZERO)

        def mark(contract, quantity):
            if not quantity:
                return ZERO
            if as_of.date() > contract.expiry:
                raise ValuationError(f"{self._book}: expired open contract {contract}")
            price = marks.get(contract)
            if (not isinstance(price, Decimal) or not price.is_finite()
                    or (isinstance(contract, Option) and price < 0)):
                raise ValuationError(f"{self._book} at {as_of}: missing or invalid mark for {contract}")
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
        # Independent check: reprice all fills without using the settlement ledger.
        fills = {}
        for execution in self._registry.executions():
            trade = execution.trade
            if (execution.book != self._book or execution.executed_at > as_of
                    or not isinstance(trade, FutureTrade)):
                continue
            qty, cost = fills.get(trade.instrument, (0, ZERO))
            fills[trade.instrument] = (qty + trade.signed_quantity,
                                       cost + trade.signed_quantity * trade.price)
        from_trades = sum(
            ((qty * mark(contract, qty) - cost) * contract.multiplier
             for contract, (qty, cost) in fills.items()), ZERO
        )
        return BookSnapshot(self._book, as_of, self._opening, previous_close_nav,
                            cash, value, realized, unrealized, settled, unsettled, from_trades)
