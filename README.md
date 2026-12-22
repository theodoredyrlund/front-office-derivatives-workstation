# Front Office Derivatives Workstation

Phase 1 • Upfront option premiums from the desk's perspective.

Run `python3 -m unittest discover -v` from the repository root.
Target Python 3.12. No external dependencies.

Quantity is a positive contract count. BUY adds contracts and pays cash.
SELL removes contracts and receives cash. Premium is quoted in EUR per
unit. The multiplier converts units to contracts' underlying exposure.

The example assumes immediate settlement, no fees and zero starting cash.
The fourth trade buys eight calls at EUR 4 with a multiplier of 100.
It closes six shorts and opens two longs. Cash falls by EUR 3,200.
The tests reconcile the four trades manually. Futures require separate
settlement logic and are outside this first step.

## Step 04: Contract identity

Within this EUR-only example, each symbol refers to one product family
with fixed exercise and settlement conventions. Contract identity uses
the instrument class, underlying, expiry and multiplier. Options also
include strike and call/put type. Use consistent symbol spelling.
The execution premium belongs to each option trade.

Buying 10 calls at EUR 5 and 15 identical calls at EUR 6 gives 25 long
contracts and a cash flow of EUR -14,000 at 100 units per contract.
Futures are contract definitions only. OptionTrade rejects them.

## Step 05: Option trade booking

An immutable Execution wraps an OptionTrade with the source trade ID,
execution time (zone required, stored in UTC), trader, book and counterparty.
IDs are case-sensitive and must be unique across books for this single source.
Reuse the original ID on retransmission.

TradeRegistry.book returns True for a new ID and False for an identical
replay. Changed details under an existing ID raise TradeIdConflict and
preserve the original. Retrieve an execution with registry.get(trade_id).

The registry is in memory for one sequential session. Restarting clears
the records and duplicate protection. There is no persistent audit log,
amendment workflow or concurrent ingestion yet.

Run the three-trade replay example with
`python3 -m unittest tests.test_booking -v`.

## Step 06: Trade blotter

Run `python3 -m examples.blotter` to see the four sample trades and the
filtered call purchases. Times and calendar days use UTC.

`TradeBlotter(registry).query(...)` returns a tuple of booked executions,
ordered by time then ID. Each query reads the current registry. Use
`render(...)` with the same filters for a text table. Combine exact matches
on day (date), trade_id, book, trader, instrument (Option), side (Side)
and counterparty. All supplied filters must match. A closed position
still shows both executions. The view has no separate persistent storage.

## Step 07: Weighted-average position management

Run `python3 -m examples.positions` for the four-trade reversal example.
`PositionBook(registry).snapshot()` rebuilds rows keyed by (book, option)
in blotter order. Equal timestamps use trade ID order as a deterministic
fallback. Supply a Decimal premium to unrealized_pnl or total_pnl.

Additions use a quantity-weighted price. Reductions release proportional
cost and realize P&L on the closed quantity only. A reversal opens its
remainder at the execution price. Flat rows keep realized P&L and have
no average price. All figures are cumulative since the registry started
empty, in EUR before fees. No market feed or persistent storage is used.

## Step 08: EUR cash ledger

Run `python3 -m examples.cash` to reconcile the opening EUR 100,000
with EUR 100,500 closing cash, EUR 3,000 net option value and EUR 103,500 NAV.

Booking and the blotter now support FutureTrade alongside OptionTrade.
PositionBook remains option-only. CashLedger(registry, book, opening)
rebuilds a single book's cash history from inception. Supply a Decimal
opening balance and call settle(day, future, price) for each UTC closing
price. Identical marks are ignored and conflicting ones rejected.
entries() returns dated movements and running balances. Late executions
restate this in-memory history.

Options pay premiums immediately. Futures exchange no upfront notional.
At each supplied close, carried quantity earns the move from the previous
settlement and new signed trades earn the move from execution. The next
reference resets to that close. If a close is missing, its movement is
deferred to the next supplied mark. After settlement, add only the marked
option value to cash for this example. No fees, initial margin, interest,
exchange calendars or automatic expiry processing are modeled.

## Step 09: Trading book

Run `python3 -m examples.book` to compare day 1 close, day 2 at 11:30 UTC
and day 2 close. The EUR 800 settlement increases cash and reduces
unsettled futures P&L equally. NAV remains EUR 105,050.

TradingBook starts with cash only. Supply settlements via book.ledger.settle.
For snapshot(as_of, marks, previous_close_nav=...), use a timezone-aware
instant, Decimal prices keyed by open contract, and the previous closing
NAV (opening cash on day one). No external cash flows are assumed.
Executions are included through the cutoff. Date-only settlements take
effect at the last microsecond of the UTC day. Market prices are supplied
by the caller for that instant, with no automatic freshness checks.

NAV = cash + net option value + unsettled futures P&L.
Daily P&L uses the previous close. Cumulative P&L uses opening cash.
Reconciliation compares cumulative P&L with realized and unrealized option
P&L plus settled and unsettled futures P&L.
