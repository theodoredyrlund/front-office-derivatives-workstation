"""Rebuild one book's EUR cash ledger from executions and UTC closing marks."""

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Optional, Tuple

from .blotter import TradeBlotter
from .booking import TradeRegistry
from .instrument import Future, Instrument
from .trade import OptionTrade


@dataclass(frozen=True)
class CashEntry:
    day: date
    kind: str
    instrument: Instrument
    trade_id: Optional[str]
    amount: Decimal
    balance: Decimal


class CashLedger:
    def __init__(self, registry: TradeRegistry, book: str, opening: Decimal):
        if not isinstance(opening, Decimal) or not opening.is_finite():
            raise ValueError("Expected a finite Decimal opening balance")
        if not isinstance(book, str) or not book.strip() or book != book.strip():
            raise ValueError("Invalid book")
        self._opening = opening
        self._book = book
        self._blotter = TradeBlotter(registry)
        self._marks = {}

    def settle(self, day: date, future: Future, price: Decimal) -> bool:
        """Register one closing price per contract and date. Replays are harmless."""
        if type(day) is not date or not isinstance(future, Future):
            raise TypeError("Expected a calendar date and a Future")
        if day > future.expiry or not isinstance(price, Decimal) or not price.is_finite():
            raise ValueError("Invalid settlement date or price")
        key = (day, future)
        if key in self._marks:
            if self._marks[key] != price:
                raise ValueError("Conflicting settlement price")
            return False
        self._marks[key] = price
        return True

    def entries(self) -> Tuple[CashEntry, ...]:
        return self.replay()[0]

    def replay(self, as_of: Optional[datetime] = None):
        """Return entries and unsettled futures basis. Closes occur at UTC day end."""
        if as_of is not None and as_of.utcoffset() is None:
            raise ValueError("A timezone-aware cutoff is required")
        events = {}
        for e in self._blotter.query(book=self._book):
            if as_of is not None and e.executed_at > as_of:
                continue
            events.setdefault(e.executed_at.date(), []).append(e)
        closes = {}
        for (day, future), price in self._marks.items():
            if as_of is not None and datetime.combine(day, time.max, timezone.utc) > as_of:
                continue
            closes.setdefault(day, {})[future] = price

        balance = self._opening
        rows = []
        # Carry signed quantity and signed reference value in points.
        holdings = {}
        for day in sorted(events.keys() | closes.keys()):
            for e in events.get(day, ()):
                trade = e.trade
                if isinstance(trade, OptionTrade):
                    balance += trade.cash_flow
                    rows.append(CashEntry(day, "premium", trade.instrument, e.trade_id,
                                          trade.cash_flow, balance))
                else:
                    qty, basis = holdings.get(trade.instrument, (0, Decimal(0)))
                    holdings[trade.instrument] = (qty + trade.signed_quantity,
                                                  basis + trade.signed_quantity * trade.price)
            for future, price in closes.get(day, {}).items():
                if future not in holdings:
                    continue
                qty, basis = holdings[future]
                amount = (qty * price - basis) * future.multiplier
                balance += amount
                rows.append(CashEntry(day, "variation_margin", future, None, amount, balance))
                if qty:
                    holdings[future] = (qty, qty * price)
                else:
                    del holdings[future]
        return tuple(rows), holdings

    @property
    def balance(self) -> Decimal:
        rows = self.entries()
        return rows[-1].balance if rows else self._opening
