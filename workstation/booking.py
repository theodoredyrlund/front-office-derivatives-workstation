"""Single-process, in-memory booking for a single execution source."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Union

from .trade import FutureTrade, OptionTrade


@dataclass(frozen=True)
class Execution:
    trade_id: str
    executed_at: datetime
    trader: str
    book: str
    counterparty: str
    trade: Union[OptionTrade, FutureTrade]

    def __post_init__(self):
        for name in ("trade_id", "trader", "book", "counterparty"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise ValueError(f"{name} must be non-empty without surrounding spaces")
        if not isinstance(self.trade, (OptionTrade, FutureTrade)):
            raise TypeError("Expected OptionTrade or FutureTrade")
        if not isinstance(self.executed_at, datetime) or self.executed_at.utcoffset() is None:
            raise ValueError("Execution time must include a time zone")
        utc_time = self.executed_at.astimezone(timezone.utc)
        if utc_time.date() > self.trade.instrument.expiry:
            raise ValueError("Execution after contract expiry")
        object.__setattr__(self, "executed_at", utc_time)


class TradeIdConflict(ValueError):
    """The same execution ID arrived with different details."""


class TradeRegistry:
    def __init__(self):
        self._entries: Dict[str, Execution] = {}

    def book(self, execution: Execution) -> bool:
        """Return True on insertion, False on an identical replay."""
        if not isinstance(execution, Execution):
            raise TypeError("Expected an Execution")
        previous = self._entries.get(execution.trade_id)
        if previous is None:
            self._entries[execution.trade_id] = execution
            return True
        if previous != execution:
            raise TradeIdConflict(f"Conflicting execution for {execution.trade_id}")
        return False

    def get(self, trade_id: str) -> Execution:
        return self._entries[trade_id]

    def __len__(self) -> int:
        return len(self._entries)

    def executions(self):
        """Return a read-only snapshot of accepted executions."""
        return tuple(self._entries.values())
