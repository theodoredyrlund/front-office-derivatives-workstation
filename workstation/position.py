"""Weighted-average option positions reconstructed from accepted executions."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Dict, Optional, Tuple

from .blotter import TradeBlotter
from .booking import TradeRegistry
from .instrument import Option
from .trade import OptionTrade


@dataclass(frozen=True)
class Position:
    instrument: Option
    quantity: int = 0
    # Signed sum of entry premiums still open, before the multiplier.
    _basis: Decimal = Decimal(0)
    realized_pnl: Decimal = Decimal(0)

    @property
    def average_price(self) -> Optional[Decimal]:
        return self._basis / self.quantity if self.quantity else None

    def apply(self, trade: OptionTrade) -> "Position":
        if trade.instrument != self.instrument:
            raise ValueError("Cannot combine different contracts")
        delta = trade.signed_quantity
        new_qty = self.quantity + delta
        realized = self.realized_pnl
        if self.quantity * delta >= 0:
            basis = self._basis + delta * trade.premium
        else:
            # Closed quantity carries the sign of the original position.
            closed = min(abs(self.quantity), abs(delta))
            if self.quantity < 0:
                closed = -closed
            if abs(delta) >= abs(self.quantity):
                released = self._basis
                basis = new_qty * trade.premium
            else:
                released = self._basis * closed / self.quantity
                basis = self._basis - released
            realized += (closed * trade.premium - released) * self.instrument.multiplier
        return Position(self.instrument, new_qty, basis, realized)

    def unrealized_pnl(self, mark: Decimal) -> Decimal:
        if not isinstance(mark, Decimal) or not mark.is_finite() or mark < 0:
            raise ValueError("Expected a finite non-negative Decimal option price")
        return (self.quantity * mark - self._basis) * self.instrument.multiplier

    def total_pnl(self, mark: Decimal) -> Decimal:
        return self.realized_pnl + self.unrealized_pnl(mark)


class PositionBook:
    def __init__(self, registry: TradeRegistry):
        self._blotter = TradeBlotter(registry)

    def snapshot(self, as_of: Optional[datetime] = None, book: Optional[str] = None) -> Dict[Tuple[str, Option], Position]:
        """Replay in UTC time and ID order, retaining realized P&L on flat rows."""
        positions: Dict[Tuple[str, Option], Position] = {}
        for execution in self._blotter.query(book=book):
            if as_of is not None and execution.executed_at > as_of:
                continue
            trade = execution.trade
            if not isinstance(trade, OptionTrade):
                continue
            key = (execution.book, trade.instrument)
            previous = positions.get(key, Position(trade.instrument))
            positions[key] = previous.apply(trade)
        return positions
