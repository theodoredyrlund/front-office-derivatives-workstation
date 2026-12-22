"""Run with python3 -m examples.positions."""

from datetime import date, datetime, timezone
from decimal import Decimal

from workstation.booking import Execution, TradeRegistry
from workstation.instrument import Option, OptionType
from workstation.position import PositionBook
from workstation.trade import OptionTrade, Side


def main():
    call = Option("XYZ", date(2027, 3, 19), 100, OptionType.CALL, Decimal("100"))
    registry = TradeRegistry()
    positions = PositionBook(registry)
    print("Trade   Qty   Average   Realized EUR")
    for i, (side, qty, price) in enumerate([
        (Side.BUY, 10, 5), (Side.BUY, 20, 8),
        (Side.SELL, 15, 9), (Side.SELL, 25, 6),
    ], 1):
        trade = OptionTrade(call, side, qty, Decimal(price))
        time = datetime(2026, 12, 22, 9, i, tzinfo=timezone.utc)
        execution = Execution(f"T{i:03}", time, "TD", "EQD", "CLIENT-A", trade)
        registry.book(execution)
        row = positions.snapshot()["EQD", call]
        print(f"{execution.trade_id}   {row.quantity:+4}   {row.average_price:7.2f}   {row.realized_pnl:12.2f}")

    mark = Decimal("4")
    cash = sum(e.trade.cash_flow for e in registry.executions())
    market_value = row.quantity * mark * call.multiplier
    print(f"Mark {mark} EUR | Unrealized {row.unrealized_pnl(mark)} | Total {row.total_pnl(mark)}")
    print(f"Cash {cash} + market value ({market_value}) = {cash + market_value} EUR")


if __name__ == "__main__":
    main()
