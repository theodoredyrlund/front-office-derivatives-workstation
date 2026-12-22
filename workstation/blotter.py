"""Read-only, chronological view of booked executions."""

from datetime import date
from typing import Optional, Tuple

from .booking import Execution, TradeRegistry
from .instrument import Instrument
from .trade import OptionTrade, Side


class TradeBlotter:
    def __init__(self, registry: TradeRegistry):
        self._registry = registry

    def query(
        self, *, day: Optional[date] = None, trade_id: Optional[str] = None,
        book: Optional[str] = None, trader: Optional[str] = None,
        instrument: Optional[Instrument] = None, side: Optional[Side] = None,
        counterparty: Optional[str] = None,
    ) -> Tuple[Execution, ...]:
        """Match every supplied criterion. Day is the UTC calendar date."""
        matches = (
            e for e in self._registry.executions()
            if (day is None or e.executed_at.date() == day)
            and (trade_id is None or e.trade_id == trade_id)
            and (book is None or e.book == book)
            and (trader is None or e.trader == trader)
            and (instrument is None or e.trade.instrument == instrument)
            and (side is None or e.trade.side == side)
            and (counterparty is None or e.counterparty == counterparty)
        )
        return tuple(sorted(matches, key=lambda e: (e.executed_at, e.trade_id)))

    def render(self, **filters) -> str:
        """Format matching executions as an aligned text table."""
        rows = [("Time (UTC)", "ID", "Book", "Trader", "Counterparty", "Instrument",
                 "Side", "Qty", "Price", "Cash EUR")]
        for e in self.query(**filters):
            trade = e.trade
            contract = trade.instrument
            if isinstance(trade, OptionTrade):
                terms = f"{contract.option_type.name} {contract.strike:f}"
                price = trade.premium
            else:
                terms = "FUT"
                price = trade.price
            label = f"{contract.underlying} {contract.expiry} {terms} x{contract.multiplier}"
            rows.append((e.executed_at.strftime("%Y-%m-%d %H:%M:%S"), e.trade_id,
                         e.book, e.trader, e.counterparty, label, trade.side.name,
                         str(trade.quantity), f"{price:f}", f"{trade.cash_flow:+f}"))
        widths = [max(map(len, column)) for column in zip(*rows)]
        return "\n".join(
            " | ".join(cell.rjust(width) if i >= 7 else cell.ljust(width)
                       for i, (cell, width) in enumerate(zip(row, widths)))
            for row in rows
        )
