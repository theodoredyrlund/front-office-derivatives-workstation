"""Run with python -m examples.market_data."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from workstation.market_data import MarketData


def main():
    market = MarketData(
        underlying="XYZ",
        as_of=datetime(2026, 12, 22, 11, 30, tzinfo=timezone(timedelta(hours=1))),
        spot=Decimal("100.00"),
        risk_free_rate=Decimal("0.03"),
        dividend_yield=Decimal("0.01"),
        volatility=Decimal("0.20"),
    )
    print(f"{market.underlying} | {market.as_of:%Y-%m-%d %H:%M UTC} | Manual example")
    print(f"Spot              EUR {market.spot:.2f}")
    print(f"Risk-free rate    {market.risk_free_rate:.2%}")
    print(f"Dividend yield    {market.dividend_yield:.2%}")
    print(f"Volatility        {market.volatility:.2%}")
    print(f"Net carry rate    {market.net_carry_rate:.2%}")


if __name__ == "__main__":
    main()
