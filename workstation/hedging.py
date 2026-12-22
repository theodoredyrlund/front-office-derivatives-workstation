"""Chronological replay of a fixed derivatives inventory with a stock hedge."""
from dataclasses import dataclass, field, replace
from datetime import datetime
from math import isfinite
from typing import Optional, Tuple

from .quality import Policy, utc
from .risk import Limits, portfolio_risk


@dataclass(frozen=True)
class Strategy:
    band: float = 0.0  # shares of residual delta
    cost_bps: float = 0.0  # one-way all-in proportional execution cost
    every: int = 1  # observation frequency
    limits: Optional[Limits] = None

    def __post_init__(self):
        if any(not isfinite(v) or v < 0 for v in (self.band, self.cost_bps)):
            raise ValueError("Invalid band or costs")
        if type(self.every) is not int or self.every < 1:
            raise ValueError("Frequency must be a positive integer")


@dataclass(frozen=True)
class Attribution:
    delta: float = 0
    gamma: float = 0
    vega: float = 0
    theta: float = 0
    rho: float = 0

    @property
    def total(self):
        return self.delta + self.gamma + self.vega + self.theta + self.rho


@dataclass(frozen=True)
class Step:
    symbol: str
    trade: int
    shares: int
    residual_delta: float
    turnover: float
    fees: float
    derivative_pnl: float
    hedge_pnl: float
    explain: Attribution
    before: Tuple[str, ...]
    after: Tuple[str, ...]

    @property
    def unexplained(self):
        return self.derivative_pnl - self.explain.total

    @property
    def net(self):
        return self.derivative_pnl + self.hedge_pnl - self.fees


@dataclass(frozen=True)
class Frame:
    at: datetime
    steps: Tuple[Step, ...]
    cumulative: float
    warnings: Tuple[str, ...] = field(default_factory=tuple)


def explain(previous, old_market, market, days):
    g = previous.greeks
    ds = float(market.spot - old_market.spot)
    return Attribution(g.delta*ds, 0.5*g.gamma*ds*ds,
                       g.vega*100*float(market.volatility-old_market.volatility),
                       g.theta*days,
                       g.rho*100*float(market.risk_free_rate-old_market.risk_free_rate))


def backtest(quantities, observations, strategy=Strategy(), policy=Policy(), liquidate=True):
    """Hold inventory fixed. Hedge at each observed spot after marking the old hedge.

    None selects the unhedged baseline. Final liquidation closes only the stock.
    """
    frames, shares = [], {}
    previous = None
    cumulative = 0.0
    for i, (at, inputs) in enumerate(observations):
        at = utc(at)
        if previous is not None and at <= last:
            raise ValueError("Observations must be strictly increasing")
        report = portfolio_risk(quantities, inputs, at, policy)
        if not report.by_symbol:
            raise ValueError("Empty inventory")
        steps = []
        for symbol, row in report.by_symbol.items():
            held = shares.get(symbol, 0)
            attribution = Attribution()
            derivative = stock = 0.0
            if previous is not None:
                old = previous.by_symbol[symbol]
                derivative = row.value - old.value
                stock = held * (row.spot - old.spot)
                attribution = explain(old, prior_inputs[symbol], inputs[symbol],
                                      (at-last).total_seconds()/86400)
            limits = strategy.limits if strategy else None
            before = limits.breaches(row, held) if limits else ()
            order = 0
            if strategy and i % strategy.every == 0:
                delta = row.greeks.delta + held
                if abs(delta) > strategy.band:
                    order = round(-row.greeks.delta) - held
            new = held + order
            shares[symbol] = new
            turnover = abs(order)*row.spot
            fees = turnover*strategy.cost_bps/10000 if strategy else 0
            after = limits.breaches(row, new) if limits else ()
            steps.append(Step(symbol, order, new, new+row.greeks.delta, turnover,
                              fees, derivative, stock, attribution, before, after))
        cumulative += sum(s.net for s in steps)
        frames.append(Frame(at, tuple(steps), cumulative, report.warnings))
        previous, prior_inputs, last = report, dict(inputs), at
    if len(frames) < 2:
        raise ValueError("At least two observations required")
    if liquidate and strategy:
        # Replace the final rebalance with a single close of the incoming hedge.
        final = frames.pop()
        closed = []
        for step in final.steps:
            row = previous.by_symbol[step.symbol]
            order = step.trade - step.shares
            turnover = abs(order)*row.spot
            closed.append(replace(step, trade=order, shares=0, residual_delta=row.greeks.delta,
                                  turnover=turnover, fees=turnover*strategy.cost_bps/10000,
                                  after=strategy.limits.breaches(row) if strategy.limits else ()))
        frames.append(Frame(final.at, tuple(closed), frames[-1].cumulative + sum(s.net for s in closed),
                            final.warnings))
    return tuple(frames)
