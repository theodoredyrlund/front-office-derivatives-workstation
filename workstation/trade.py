"""Option trades with upfront premiums, from the desk's perspective."""

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from .instrument import Option


class Side(Enum):
    BUY = 1
    SELL = -1


@dataclass(frozen=True)
class OptionTrade:
    instrument: Option
    side: Side
    quantity: int
    premium: Decimal

    def __post_init__(self):
        if not isinstance(self.instrument, Option):
            raise TypeError("OptionTrade requires an Option")
        if not isinstance(self.side, Side):
            raise TypeError("Use Side.BUY or Side.SELL")
        if type(self.quantity) is not int or self.quantity <= 0:
            raise ValueError("Quantity must be a positive integer")
        if not isinstance(self.premium, Decimal):
            raise TypeError("Use Decimal for the premium")
        if not self.premium.is_finite() or self.premium < 0:
            raise ValueError("Premium must be finite and non-negative")

    @property
    def signed_quantity(self) -> int:
        return self.side.value * self.quantity

    @property
    def cash_flow(self) -> Decimal:
        return -self.signed_quantity * self.premium * self.instrument.multiplier
