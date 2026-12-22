"""Position sensitivities and per-underlying limits, in EUR."""
from dataclasses import dataclass, fields
from math import exp, isfinite
from typing import Dict, Tuple

from .book import ValuationError
from .instrument import Future, Option
from .pricing import European, Greeks, year_fraction
from .quality import Policy, Severity, utc, validate


@dataclass(frozen=True)
class Exposure:
    spot: float
    value: float
    greeks: Greeks

    @property
    def cash_delta(self):
        return self.greeks.delta * self.spot

    @property
    def cash_gamma_1pct(self):
        """Second-order EUR P&L for a 1% move, including the factor 1/2."""
        return 0.5 * self.greeks.gamma * (0.01 * self.spot)**2


@dataclass(frozen=True)
class Limits:
    cash_delta: float
    cash_gamma_1pct: float
    vega: float

    def __post_init__(self):
        if any(not isfinite(x) or x < 0 for x in vars(self).values()):
            raise ValueError("Limits must be finite and nonnegative")

    def breaches(self, exposure, shares=0):
        measures = (exposure.cash_delta + shares * exposure.spot,
                    exposure.cash_gamma_1pct, exposure.greeks.vega)
        return tuple(f.name for f, x in zip(fields(self), measures)
                     if abs(x) > getattr(self, f.name))


@dataclass(frozen=True)
class RiskReport:
    positions: Dict[object, Exposure]
    by_symbol: Dict[str, Exposure]
    warnings: Tuple[str, ...]


def position_risk(contract, quantity, market, at):
    """Signed model value (futures quote exposure for futures), not book NAV."""
    if contract.underlying != market.underlying or market.as_of > utc(at):
        raise ValuationError("Inconsistent market observation")
    s = float(market.spot)
    units = quantity * contract.multiplier
    if isinstance(contract, Option):
        model = European(contract, market, at)
        price, g = model.price(), model.greeks()
    elif isinstance(contract, Future):
        t = year_fraction(at, contract.expiry)
        carry = float(market.net_carry_rate)
        factor = exp(carry*t)
        price = s * factor
        g = Greeks(factor, 0, 0, -carry*price/365, t*price/100)
    else:
        raise TypeError("Unsupported contract")
    scaled = Greeks(*(getattr(g, f.name)*units for f in fields(Greeks)))
    return Exposure(s, units*price, scaled)


def portfolio_risk(quantities, markets, at, policy=Policy()):
    """Pass book.open_quantities(at) for a live in-memory book snapshot."""
    at = utc(at)
    positions, groups, warnings = {}, {}, []
    for contract, qty in quantities.items():
        if type(qty) is not int:
            raise ValueError("Expected signed contract counts")
        if not qty:
            continue
        key = contract.underlying
        market = markets.get(key)
        check = validate(market, at, policy)
        if check.severity == Severity.ERROR:
            raise ValuationError(f"{key}: {check.reason}")
        if check.severity == Severity.WARNING and key not in groups:
            warnings.append(f"{key}: {check.reason}")
        row = position_risk(contract, qty, market, at)
        positions[contract] = row
        groups.setdefault(key, []).append(row)
    totals = {}
    for key, rows in groups.items():
        g = Greeks(*(sum(getattr(r.greeks, f.name) for r in rows) for f in fields(Greeks)))
        totals[key] = Exposure(rows[0].spot, sum(r.value for r in rows), g)
    return RiskReport(positions, totals, tuple(warnings))
