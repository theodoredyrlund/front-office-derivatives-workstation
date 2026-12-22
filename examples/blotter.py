"""Run from the repository root with python3 -m examples.blotter."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from workstation.blotter import TradeBlotter
from workstation.booking import Execution, TradeRegistry
from workstation.instrument import Option, OptionType
from workstation.trade import OptionTrade, Side


def main():
    expiry = date(2027, 3, 19)
    call = Option("XYZ", expiry, 100, OptionType.CALL, Decimal("100"))
    put = Option("XYZ", expiry, 100, OptionType.PUT, Decimal("95"))
    registry = TradeRegistry()
    paris_winter = timezone(timedelta(hours=1))
    for trade_id, hour, minute, option, side, qty, price in [
        ("T001", 9, 15, call, Side.SELL, 10, "5.00"),
        ("T002", 10, 30, call, Side.BUY, 4, "4.50"),
        ("T003", 11, 45, put, Side.BUY, 5, "2.00"),
        ("T004", 14, 30, call, Side.BUY, 8, "4.00"),
    ]:
        timestamp = datetime(2026, 12, 22, hour, minute, tzinfo=paris_winter)
        trade = OptionTrade(option, side, qty, Decimal(price))
        registry.book(Execution(trade_id, timestamp, "TD", "EQD", "CLIENT-A", trade))
    blotter = TradeBlotter(registry)
    print(blotter.render())
    print("\nCall purchases")
    print(blotter.render(book="EQD", instrument=call, side=Side.BUY))


if __name__ == "__main__":
    main()
