"""Reproducible, synthetic stock hedges for a short call book."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from workstation.book import TradingBook
from workstation.booking import Execution, TradeRegistry
from workstation.hedging import Strategy, backtest
from workstation.instrument import Option, OptionType
from workstation.market_data import MarketData
from workstation.risk import Limits, portfolio_risk
from workstation.trade import OptionTrade, Side

START = datetime(2026, 12, 22, 11, 59, 59, 999999, tzinfo=timezone.utc)
CALL = Option("XYZ", date(2027, 6, 22), 100, OptionType.CALL, D(105))
LIMITS = Limits(10000, 50, 250)


def inventory():
    registry = TradeRegistry()
    trade = OptionTrade(CALL, Side.SELL, 10, D("4"))
    registry.book(Execution("T001", START, "TD", "EQD", "A", trade))
    return TradingBook(registry, "EQD", D(100000)).open_quantities(START)


def path(spots):
    observations = []
    for i, spot in enumerate(spots):
        at = START + timedelta(minutes=15*i)
        market = MarketData("XYZ", at, D(spot), D(".03"), D(".01"), D(".20"))
        observations.append((at, {"XYZ": market}))
    return observations


def main():
    positions = inventory()
    initial = portfolio_risk(positions, path([100])[0][1], START).by_symbol["XYZ"]
    print("XYZ | short 10 calls | 100 units each | signed Greeks")
    for name, value in vars(initial.greeks).items():
        print(f"{name:6} {value:10.4f}")
    print(f"EUR delta {initial.cash_delta:.2f} | gamma (1%) {initial.cash_gamma_1pct:.2f}")
    print("Illustrative limits breached:", LIMITS.breaches(initial))
    scenarios = {"up": [100, 101, 102, 103, 104, 105, 106],
                 "down": [100, 99, 98, 97, 96, 95, 94],
                 "choppy": [100, 102, 99, 103, 98, 101, 100]}
    strategies = {"none": None, "15min": Strategy(0, 2, 1, LIMITS),
                  "band50": Strategy(50, 2, 1, LIMITS), "45min": Strategy(0, 2, 3, LIMITS)}
    print("\nPath    Hedge    Trades    Option     Stock      Fees       Net EUR")
    for name, spots in scenarios.items():
        for label, strategy in strategies.items():
            frames = backtest(positions, path(spots), strategy)
            steps = [f.steps[0] for f in frames]
            print(f"{name:7} {label:7} {sum(s.trade != 0 for s in steps):6}"
                  f" {sum(s.derivative_pnl for s in steps):10.2f}"
                  f" {sum(s.hedge_pnl for s in steps):9.2f}"
                  f" {sum(s.fees for s in steps):9.2f} {frames[-1].cumulative:10.2f}")
    print("\nChoppy / 15min | first interval P&L in EUR")
    frames = backtest(positions, path(scenarios["choppy"]), strategies["15min"])
    step = frames[1].steps[0]
    for name, value in vars(step.explain).items():
        print(f"{name:6} {value:10.4f}")
    print(f"Residual {step.unexplained:.4f} | stock {step.hedge_pnl:.2f} | fees {step.fees:.2f}")
    print("\nUTC     Order  Held  Cum. EUR")
    for f in frames:
        s = f.steps[0]
        print(f"{f.at:%H:%M:%S} {s.trade:5} {s.shares:5} {f.cumulative:9.2f}")


if __name__ == "__main__":
    main()
