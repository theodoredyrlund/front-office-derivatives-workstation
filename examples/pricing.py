"""Fictional six-month call, from market observation to book NAV."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from workstation.book import TradingBook
from workstation.booking import Execution, TradeRegistry
from workstation.instrument import Future, Option, OptionType
from workstation.market_data import MarketData
from workstation.portfolio import reprice
from workstation.pricing import European, forward
from workstation.quality import Quote
from workstation.trade import FutureTrade, OptionTrade, Side


def main():
    expiry = date(2027, 6, 22)
    at = datetime(2026, 12, 22, 11, 59, 59, 999999, tzinfo=timezone.utc)
    market = MarketData("XYZ", at, D(100), D(".03"), D(".01"), D(".20"))
    call = Option("XYZ", expiry, 100, OptionType.CALL, D(105))
    future = Future("XYZ", expiry, 10)
    model = European(call, market, at)
    quote = Quote(D("3.90"), D("4.10"), at)
    print(f"T {model.t:.4f} | Forward {forward(market, expiry, at):.4f}")
    print(f"Call {model.price():.6f} | Mid {quote.mid} | IV {model.implied_vol(quote.mid):.4%}")
    for name, value in vars(model.greeks()).items():
        print(f"{name:6} {value: .6f}")
    registry = TradeRegistry()
    book = TradingBook(registry, "EQD", D(100000))
    for i, trade in enumerate([OptionTrade(call, Side.BUY, 10, D("3.80")),
                               FutureTrade(future, Side.SELL, 2, D(101))]):
        registry.book(Execution(str(i), at - timedelta(minutes=5), "TD", "EQD", "A", trade))
    quotes = {call: quote, future: Quote(D("100.95"), D("101.05"), at)}
    for mode in ("model", "mid", "exit"):
        inputs = {"XYZ": market} if mode == "model" else quotes
        result = reprice(book, at, D(100000), inputs, mode)
        row = result.snapshot
        print(f"{mode:6} NAV {row.nav:.2f} | P&L {row.daily_pnl:.2f} | gap {row.reconciliation_error:.2f}")


if __name__ == "__main__":
    main()
