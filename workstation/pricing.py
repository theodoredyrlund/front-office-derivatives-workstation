"""European vanilla pricing. Model arithmetic uses binary64 per underlying unit."""
from dataclasses import dataclass
from datetime import datetime, time, timezone
from math import erfc, exp, isfinite, log, pi, sqrt

from .instrument import OptionType
from .quality import utc


def year_fraction(at, expiry):
    end = datetime.combine(expiry, time.max, timezone.utc)
    seconds = (end - utc(at)).total_seconds()
    if seconds < 0:
        raise ValueError("Expired contract")
    return seconds / (365 * 86400)


def forward(market, expiry, at):
    return float(market.spot) * exp(float(market.net_carry_rate) * year_fraction(at, expiry))


def cdf(x):
    return erfc(-x / sqrt(2)) / 2


@dataclass(frozen=True)
class Greeks:
    delta: float
    gamma: float
    vega: float
    theta: float
    rho: float


class European:
    def __init__(self, option, market, at):
        if option.underlying != market.underlying:
            raise ValueError("Underlying mismatch")
        if utc(at) < market.as_of:
            raise ValueError("Observation after valuation")
        self.t = year_fraction(at, option.expiry)
        self.s = float(market.spot)
        self.k = float(option.strike)
        self.r = float(market.risk_free_rate)
        self.q = float(market.dividend_yield)
        self.vol = float(market.volatility)
        self.sign = 1 if option.option_type == OptionType.CALL else -1
        self.a = self.s * exp(-self.q * self.t)
        self.b = self.k * exp(-self.r * self.t)

    def _d(self, vol):
        width = vol * sqrt(self.t)
        d1 = log(self.a / self.b) / width + width / 2
        return d1, d1 - width

    def price(self, vol=None):
        v = self.vol if vol is None else float(vol)
        if not isfinite(v) or v < 0:
            raise ValueError("Invalid volatility")
        z = self.sign
        intrinsic = max(z * (self.a - self.b), 0.0)
        if not v or not self.t:
            return intrinsic
        d1, d2 = self._d(v)
        return max(intrinsic, z * (self.a * cdf(z*d1) - self.b * cdf(z*d2)))

    def greeks(self):
        """Vega/rho per percentage point, theta per calendar day."""
        if not self.vol or not self.t:
            raise ValueError("Greeks require positive time and volatility")
        d1, d2 = self._d(self.vol)
        z = self.sign
        n = exp(-d1*d1/2) / sqrt(2*pi)
        root = sqrt(self.t)
        theta = (-self.a*n*self.vol/(2*root) + z*self.q*self.a*cdf(z*d1)
                 - z*self.r*self.b*cdf(z*d2))
        return Greeks(z*self.a/self.s*cdf(z*d1), self.a*n/(self.s**2*self.vol*root),
                      self.a*n*root/100, theta/365, z*self.t*self.b*cdf(z*d2)/100)

    def implied_vol(self, premium):
        """Invert the unit premium by bracketed bisection."""
        target = float(premium)
        low_price = self.price(0)
        cap = self.a if self.sign == 1 else self.b
        if not self.t or not low_price <= target < cap:
            raise ValueError("No identifiable finite IV within arbitrage bounds")
        if target == low_price:
            return 0.0
        lo, hi = 0.0, 1.0
        while self.price(hi) < target:
            hi *= 2
            if hi > 1024:
                raise ValueError("Could not bracket IV")
        for _ in range(100):
            mid = (lo + hi) / 2
            if self.price(mid) < target:
                lo = mid
            else:
                hi = mid
            if hi - lo < 1e-12:
                return (hi + lo) / 2
        raise ArithmeticError("IV failed to converge")
