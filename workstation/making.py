"""Simulated EUR desk. Surface nodes, RFQ prices and exact integer hedge search."""
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from math import exp, log, sqrt

from .instrument import Future, Option, OptionType
from .pricing import European, forward, year_fraction
from .quality import Quote
from .risk import Limits, position_risk

EXPIRY = date(2027, 6, 22)
FUT = Future("XYZ", EXPIRY, 10)
LIMITS = Limits(1500, 40, 450)
SHOCKS = ((-.05, .05), (.05, .05), (-.03, -.03), (.03, -.03))
FEE = D("0.02")  # adverse points per future


def interpolate(nodes, x):
    if not nodes[0][0] <= x <= nodes[-1][0]:
        raise ValueError("Outside surface")
    for (a, y), (b, z) in zip(nodes, nodes[1:]):
        if x <= b:
            return y + (z-y)*(x-a)/(b-a)
    raise ValueError("Missing surface interval")


class Surface:
    """Synthetic sticky-strike smiles. Check prices on the quoted grid."""
    def __init__(self, market):
        self.market = market
        self.grid = {}
        for maturity, shift in [(date(2027, 3, 19), .01), (EXPIRY, 0), (date(2027, 12, 17), -.005)]:
            t = year_fraction(market.as_of, maturity)
            if t <= 0:
                raise ValueError("Expired surface slice")
            self.grid[maturity] = [(k, float(market.volatility)+shift+skew)
                                   for k, skew in [(85,.035),(95,.01),(100,0),(105,-.005),(115,0)]]
        self.check()

    def vol(self, expiry, strike):
        t = year_fraction(self.market.as_of, expiry)
        nodes = []
        for day, smile in self.grid.items():
            tau = year_fraction(self.market.as_of, day)
            sigma = interpolate(smile, float(strike))
            nodes.append((tau, tau*sigma**2))
        return sqrt(interpolate(nodes, t)/t)

    def inputs(self, contract):
        if contract.underlying != self.market.underlying:
            raise ValueError("Wrong underlying")
        if isinstance(contract, Future):
            return self.market
        return replace(self.market, volatility=D(str(self.vol(contract.expiry, contract.strike))))

    def price(self, contract):
        m = self.inputs(contract)
        p = (forward(m, contract.expiry, m.as_of) if isinstance(contract, Future)
             else European(contract, m, m.as_of).price())
        return D(str(p))

    def check(self):
        previous = {}
        for day, smile in self.grid.items():
            t = year_fraction(self.market.as_of, day)
            last_slope = -exp(-float(self.market.risk_free_rate)*t)
            prior = None
            for k, v in smile:
                if not 0 < v < 10 or t*v*v < previous.get(k, 0):
                    raise ValueError("Invalid volatility or decreasing variance at strike")
                previous[k] = t*v*v
                call = Option("XYZ", day, 100, OptionType.CALL, D(k))
                price = float(self.price(call))
                if prior:
                    slope = (price-prior[1])/(k-prior[0])
                    if slope < last_slope-1e-9 or slope > 1e-9:
                        raise ValueError("Call spread or butterfly violation")
                    last_slope = slope
                prior = (k, price)


def quote(surface, option, inventory, size):
    if type(size) is not int or size <= 0:
        raise ValueError("Invalid RFQ size")
    fair = surface.price(option)
    half = D(".04")+D(".002")*size
    center = fair - D(".003")*max(-10, min(10, inventory))
    model = European(option, surface.inputs(option), surface.market.as_of)
    floor = D(str(model.price(0)))
    cap = D(str(model.a if option.option_type == OptionType.CALL else model.b))
    tick = D(".01")
    bid = max((center-half).quantize(tick, rounding=ROUND_FLOOR),
              floor.quantize(tick, rounding=ROUND_CEILING))
    ask = min((center+half).quantize(tick, rounding=ROUND_CEILING),
              cap.quantize(tick, rounding=ROUND_FLOOR))
    if not bid < fair < ask:
        raise ValueError("No admissible two-sided price")
    return Quote(bid, ask, surface.market.as_of)


@dataclass(frozen=True)
class Plan:
    order: int
    delta: float
    gamma_cash: float
    vega: float
    stresses: tuple
    score: float


def metrics(surface, holdings):
    m = surface.market
    rows = [position_risk(c, n, surface.inputs(c), m.as_of) for c, n in holdings.items() if n]
    delta = sum(r.greeks.delta for r in rows)
    gamma = sum(r.cash_gamma_1pct for r in rows)
    vega = sum(r.greeks.vega for r in rows)
    shocks = []
    for ds, dv in SHOCKS:
        pnl = 0.
        for c, n in holdings.items():
            if not n:
                continue
            base = surface.inputs(c)
            stressed = replace(base, spot=m.spot*(1+D(str(ds))),
                               volatility=base.volatility+D(str(dv)))
            if stressed.volatility <= 0:
                raise ValueError("Stress requires positive volatility")
            pnl += (position_risk(c, n, stressed, m.as_of).value -
                    position_risk(c, n, base, m.as_of).value)
        shocks.append(pnl)
    return delta, gamma, vega, tuple(shocks)


def optimize(surface, holdings, max_order=60, max_position=80, max_loss=2000):
    """Minimize squared 1% delta loss plus a cost penalty on a finite grid."""
    delta, gamma, vega, shocks = metrics(surface, holdings)
    if abs(gamma) > LIMITS.cash_gamma_1pct or abs(vega) > LIMITS.vega:
        return None
    spot = float(surface.market.spot)
    unit = float(surface.price(FUT))*FUT.multiplier
    feasible = []
    for h in range(-max_order, max_order+1):
        if abs(holdings.get(FUT, 0)+h) > max_position:
            continue
        residual = delta+h*unit/spot
        cost = float(FEE)*abs(h)*FUT.multiplier
        stress = tuple(p+h*unit*ds for p, (ds, _) in zip(shocks, SHOCKS))
        if abs(residual*spot) > LIMITS.cash_delta or min(stress)-cost < -max_loss:
            continue
        score = (.01*spot*residual)**2 + 5*cost
        feasible.append(Plan(h, residual, gamma, vega, stress, score))
    return min(feasible, key=lambda x: (x.score, abs(x.order)), default=None)
