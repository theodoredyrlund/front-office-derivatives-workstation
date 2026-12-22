"""Run with python3 -m examples.book."""

from datetime import date, datetime, time, timezone
from decimal import Decimal

from workstation.booking import Execution, TradeRegistry
from workstation.book import TradingBook
from workstation.instrument import Future, Option, OptionType
from workstation.trade import FutureTrade, OptionTrade, Side


def main():
    expiry = date(2027, 3, 19)
    call = Option("XYZ", expiry, 100, OptionType.CALL, Decimal(100))
    put = Option("XYZ", expiry, 100, OptionType.PUT, Decimal(95))
    future = Future("XYZ", expiry, 10)
    registry = TradeRegistry()
    opening = Decimal(100000)
    book = TradingBook(registry, "EQD", opening)
    trades = [
        OptionTrade(call, Side.BUY, 10, Decimal(5)),
        OptionTrade(put, Side.SELL, 15, Decimal(3)),
        FutureTrade(future, Side.BUY, 4, Decimal(5000)),
    ]
    for i, trade in enumerate(trades, 1):
        timestamp = datetime(2026, 12, 22, 9, i, tzinfo=timezone.utc)
        registry.book(Execution(f"T{i:03}", timestamp, "TD", "EQD", "CLIENT-A", trade))
    day1, day2 = date(2026, 12, 22), date(2026, 12, 23)
    book.ledger.settle(day1, future, Decimal(5025))
    close1 = book.snapshot(datetime.combine(day1, time.max, timezone.utc),
                           {call: Decimal(6), put: Decimal(2), future: Decimal(5025)},
                           previous_close_nav=opening)
    marks = {call: Decimal("7.50"), put: Decimal("2.50"), future: Decimal(5045)}
    before = book.snapshot(datetime(2026, 12, 23, 11, 30, tzinfo=timezone.utc),
                           marks, previous_close_nav=close1.nav)
    book.ledger.settle(day2, future, Decimal(5045))
    after = book.snapshot(datetime.combine(day2, time.max, timezone.utc),
                          marks, previous_close_nav=close1.nav)
    print("EQD / EUR                Day 1 close    Day 2 11:30 UTC    Day 2 close")
    for field in ("cash", "option_value", "realized_options", "unrealized_options",
                  "settled_futures", "unsettled_futures", "nav", "cumulative_pnl",
                  "daily_pnl", "reconciliation_error"):
        print(f"{field:22} {getattr(close1, field):13,.2f} {getattr(before, field):17,.2f} "
              f"{getattr(after, field):14,.2f}")


if __name__ == "__main__":
    main()
