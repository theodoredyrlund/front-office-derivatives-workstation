"""Configurable checks for manual, timestamped market observations."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum

from .market_data import MarketData


class Severity(Enum):
    VALID = "VALID"
    WARNING = "WARNING"
    ERROR = "ERROR"


@dataclass(frozen=True)
class Policy:
    warn_age: timedelta = timedelta(minutes=1)
    max_age: timedelta = timedelta(minutes=5)
    high_vol: Decimal = Decimal("2")

    def __post_init__(self):
        if not timedelta(0) <= self.warn_age <= self.max_age:
            raise ValueError("Invalid freshness thresholds")
        if not self.high_vol.is_finite() or self.high_vol <= 0:
            raise ValueError("Invalid volatility threshold")


@dataclass(frozen=True)
class Check:
    severity: Severity
    reason: str = ""


def utc(at: datetime) -> datetime:
    if not isinstance(at, datetime) or at.utcoffset() is None:
        raise ValueError("Timezone-aware timestamp required")
    return at.astimezone(timezone.utc)


def freshness(observed, at, policy):
    age = utc(at) - utc(observed)
    if age < timedelta(0):
        return Check(Severity.ERROR, "Future timestamp")
    if age > policy.max_age:
        return Check(Severity.ERROR, "Stale observation")
    if age > policy.warn_age:
        return Check(Severity.WARNING, "Age exceeds warning threshold")
    return Check(Severity.VALID)


def validate(market: MarketData, at: datetime, policy=Policy()) -> Check:
    if not isinstance(market, MarketData):
        return Check(Severity.ERROR, "Missing market data")
    age = freshness(market.as_of, at, policy)
    if age.severity == Severity.ERROR:
        return age
    if market.volatility == 0 or market.volatility >= policy.high_vol:
        return Check(Severity.WARNING, "Unusual volatility")
    return age


@dataclass(frozen=True)
class Quote:
    bid: Decimal
    ask: Decimal
    as_of: datetime

    def __post_init__(self):
        object.__setattr__(self, "as_of", utc(self.as_of))
        if not all(isinstance(p, Decimal) and p.is_finite() for p in (self.bid, self.ask)):
            raise ValueError("Finite Decimal prices required")
        if self.bid > self.ask:
            raise ValueError("Crossed quote")

    @property
    def mid(self):
        return (self.bid + self.ask) / 2

    @property
    def spread(self):
        return self.ask - self.bid

    def exit_price(self, quantity):
        if not quantity:
            raise ValueError("Flat position")
        return self.bid if quantity > 0 else self.ask
