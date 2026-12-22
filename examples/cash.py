"""Run with python3 -m examples.cash."""

from datetime import date, datetime, timezone
from decimal import Decimal

from workstation.booking import Execution, TradeRegistry
from workstation.cash import CashLedger
from workstation.instrument import Future, Option, OptionType
from workstation.position import PositionBook
from workstation.trade import FutureTrade, OptionTrade, Side


def main():
    expiry = date(2027, 3, 19)
    call = Option("XYZ", expiry, 100, OptionType.CALL, Decimal(100))
    put = Option("XYZ", expiry, 100, OptionType.PUT, Decimal(95))
    future = Future("XYZ", expiry, 10)
    registry = TradeRegistry()
    opening = Decimal(100000)
    ledger = CashLedger(registry, "EQD", opening)
    trades = [
        OptionTrade(call, Side.BUY, 10, Decimal(5)),
        OptionTrade(put, Side.SELL, 15, Decimal(3)),
        FutureTrade(future, Side.BUY, 4, Decimal(5000)),
    ]
    for i, trade in enumerate(trades, 1):
        time = datetime(2026, 12, 22, 9, i, tzinfo=timezone.utc)
        registry.book(Execution(f"T{i:03}", time, "TD", "EQD", "CLIENT-A", trade))
    print(f"Opening EUR {opening} | Futures notional {trades[-1].notional}")
    ledger.settle(date(2026, 12, 22), future, Decimal(5025))
    for row in ledger.entries():
        print(row.day, row.trade_id or "EOD", row.kind, f"{row.amount:+}", row.balance)

    marks = {call: Decimal(6), put: Decimal(2)}
    positions = PositionBook(registry).snapshot()
    value = sum(positions["EQD", opt].quantity * mark * opt.multiplier
                for opt, mark in marks.items())
    nav = ledger.balance + value
    print(f"Options {value} | NAV {nav} | P&L {nav - opening}")


if __name__ == "__main__":
    main()
