"""Contract terms for the single-currency (EUR) XYZ example."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum


class OptionType(Enum):
    CALL = "CALL"
    PUT = "PUT"


@dataclass(frozen=True)
class Instrument:
    underlying: str
    expiry: date
    multiplier: int

    def __post_init__(self):
        if (not isinstance(self.underlying, str) or not self.underlying.strip()
                or self.underlying != self.underlying.strip()):
            raise ValueError("Underlying must be a non-empty symbol")
        if type(self.expiry) is not date:
            raise TypeError("Expiry must be a calendar date")
        if type(self.multiplier) is not int or self.multiplier <= 0:
            raise ValueError("Multiplier must be a positive integer")


@dataclass(frozen=True)
class Option(Instrument):
    option_type: OptionType
    strike: Decimal

    def __post_init__(self):
        super().__post_init__()
        if not isinstance(self.option_type, OptionType):
            raise TypeError("Use OptionType.CALL or OptionType.PUT")
        if not isinstance(self.strike, Decimal):
            raise TypeError("Use Decimal for the strike")
        if not self.strike.is_finite() or self.strike <= 0:
            raise ValueError("Strike must be finite and positive")


@dataclass(frozen=True)
class Future(Instrument):
    """Multiplier is the EUR value of one price point per contract."""
