"""One manual EUR equity observation with flat annual model inputs."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal


@dataclass(frozen=True)
class MarketData:
    """Rates are continuously compounded. All annual inputs use decimal units."""

    underlying: str
    as_of: datetime
    spot: Decimal
    risk_free_rate: Decimal
    dividend_yield: Decimal
    volatility: Decimal

    def __post_init__(self):
        if (not isinstance(self.underlying, str) or not self.underlying.strip()
                or self.underlying != self.underlying.strip()):
            raise ValueError("Expected a non-empty symbol without surrounding spaces")
        if not isinstance(self.as_of, datetime) or self.as_of.utcoffset() is None:
            raise ValueError("Market time must include a time zone")
        object.__setattr__(self, "as_of", self.as_of.astimezone(timezone.utc))
        for field in ("spot", "risk_free_rate", "dividend_yield", "volatility"):
            value = getattr(self, field)
            if not isinstance(value, Decimal):
                raise TypeError(f"{field} must be a Decimal")
            if not value.is_finite():
                raise ValueError(f"{field} must be finite")
        if self.spot <= 0:
            raise ValueError("Equity spot must be positive")
        if self.volatility < 0:
            raise ValueError("Volatility cannot be negative")

    @property
    def net_carry_rate(self) -> Decimal:
        """Annual equity carry under a continuous dividend yield."""
        return self.risk_free_rate - self.dividend_yield
