# Front Office Derivatives Workstation

A Python 3.12 desk simulator for EUR options and futures. It books executions,
tracks cash and positions, and checks whether trading P&L explains changes in
net asset value. All prices and trades in the examples are fictional.

## Quick start

From the repository root, use Python 3.12 with the standard library only.

```sh
python3.12 -m venv .venv
.venv/bin/python -m unittest discover -v
.venv/bin/python -m examples.book
```

Other runnable modules are `examples.blotter` (seven filters),
`examples.positions` (weighted-average cost and reversal) and
`examples.cash` (premiums and variation margin). GitHub Actions runs tests
and all six examples on pushes to develop and main and pull requests to main.

## What changes at settlement?

The example starts with EUR 100,000, buys ten calls at 5, sells fifteen
puts at 3 and buys four futures at 5,000. Option multipliers are 100 and
the future pays EUR 10 per point. Day 1 closes at 6, 2 and 5,025.
Day 2 marks are 7.50, 2.50 and 5,045 throughout the comparison.

| EUR | Day 1 close | Day 2 11:30 UTC | Day 2 close |
|---|---:|---:|---:|
| Cash | 100,500 | 100,500 | 101,300 |
| Net option value | 3,000 | 3,750 | 3,750 |
| Unsettled futures P&L | 0 | 800 | 0 |
| NAV | 103,500 | 105,050 | 105,050 |
| Daily P&L | 3,500 | 1,550 | 1,550 |
| Cumulative P&L | 3,500 | 5,050 | 5,050 |

Settlement moves EUR 800 to cash. Adding that gain again would overstate NAV.

## Data flow and conventions

1. Define an Option or Future with a symbol, expiry and positive integer
   multiplier. Options also have a call/put type and positive strike.
   Use Decimal prices and positive integer quantities. BUY adds contracts,
   SELL subtracts them. The desk pays a bought option's premium immediately.
2. Submit an immutable Execution to TradeRegistry.book. One source supplies
   globally unique, case-sensitive IDs. Identical retries return False.
   Conflicting details raise TradeIdConflict without overwriting the first fill.
3. TradeBlotter.query combines exact filters for UTC day, ID, book, trader,
   contract, side and counterparty. Execution time then ID define replay order.
   PositionBook groups options by book and contract. Increases use weighted
   cost, reductions release proportional basis, and reversals open the remainder
   at the fill price. Flat rows keep realized P&L and have no average price.
4. Create TradingBook(registry, book, opening) with cash only. Supply daily
   futures prices via book.ledger.settle(day, future, price). Initial notional
   does not move cash. Variation margin covers carried quantity since the
   previous settlement plus each new signed fill since its execution price.
   Repeated marks are ignored and conflicts rejected. Missing settlements
   defer cash movements until the next supplied close.
5. Call book.snapshot(as_of, marks, previous_close_nav=...) with an aware
   timestamp, a contract-to-Decimal mapping and the prior closing NAV.
   Use starting cash on day one. Executions through the cutoff are included.
   Date-only settlements take effect at the final microsecond of the UTC day.

## Financial controls

NAV equals cash plus net option value plus unsettled futures P&L. Subtract
opening cash for cumulative P&L or previous close NAV for daily P&L.
The reconciliation error subtracts realized and unrealized option P&L and
futures P&L rebuilt directly from signed executions from cumulative P&L.
For each future, gross trading P&L equals the multiplier times
(net quantity times current price minus the sum of signed fill costs).

A missing or invalid open-contract mark raises ValuationError with the book
and contract. Stop publishing the snapshot, check the price source and
retry. No external alert is sent. A zero option premium is valid.
For a discrepancy, compare the same book and cutoff, then check fill IDs,
sides, multipliers, marks, cash movements and settlement references.
A balanced result cannot detect every shared input error. See
[acceptance scenarios](VALIDATION.md).

## Scope

Single-process, in-memory replay. Restarting clears trades and settlements.
Late fills restate history. Users provide consistent symbols, current marks
and prior NAV. No feed, freshness check, exchange calendar, fees, interest,
external capital flows, initial margin or automatic exercise/expiry processing.
Open positions beyond expiry block valuation. This is a training simulator.

## Phase 2, step 01 — Market data

Run `python -m examples.market_data` for one fictional XYZ observation.
MarketData is an immutable snapshot for one EUR equity. Its symbol matches
Instrument.underlying. Supply a timezone-aware observation time (stored in
UTC) and Decimal values. Spot is EUR per share. The flat risk-free rate
and continuous dividend yield are annual rates. Volatility is a single
annualized model input. Enter 20% as Decimal("0.20").

At EUR 100 spot, r = 3%, q = 1% and volatility = 20%, the annual net carry
rate is r − q = 2%. This is a rate, not a forward price or forecast.
Create a new observation for a new timestamp. These inputs are independent
of the option and futures marks used by TradingBook. No live feed, freshness
check, volatility surface or pricing engine is involved in this step.

## Phase 2 — Market data and pricing

Run `python -m examples.pricing` for a six-month European call and a hedged
book. Run `python -m unittest tests.test_pricing -v` for numerical checks.

| Step | Implementation and conventions |
|---|---|
| 01 | MarketData provides a manual, timestamped EUR equity observation. |
| 02 | quality.validate flags observations older than 1 minute and blocks ages above 5 minutes or future timestamps. Zero volatility and volatility at or above 200% warn. Policy thresholds are illustrative and configurable. Invalid input types, nonpositive spot and negative volatility fail at construction. |
| 03 | year_fraction uses ACT/365 Fixed, including intraday seconds. Expiry is the final UTC microsecond of the expiry date. |
| 04 | forward uses S exp((r − q)T). Futures use this proxy under deterministic rates. |
| 05 | European.price returns a Black–Scholes–Merton premium per unit. Expiry gives intrinsic value. Zero volatility gives discounted deterministic payoff. |
| 06 | greeks returns unit delta, gamma, vega per volatility point, theta per calendar day and rho per rate point. Multiply by signed contracts and multiplier for position sensitivities. Zero time or volatility disables Greeks. |
| 07 | implied_vol inverts a unit premium by bisection. The discounted intrinsic bound maps to zero. At or above the discounted upper bound, or at expiry, there is no identifiable finite IV. |
| 08 | Quote requires finite ordered bid and ask. Mid is their mean. Exit uses bid for longs and ask for shorts, without fees, depth or slippage. |
| 09 | portfolio.reprice takes symbol-keyed MarketData in model mode or contract-keyed Quote in mid/exit modes. It checks freshness, returns warnings, marks and the existing BookSnapshot. |
| 10 | Tests cover analytic benchmarks, parity, bounds, IV round trips, finite differences and mixed-book reconciliation. |

For a call with S=100, K=105, T=0.5, r=3%, q=1%, sigma=20%, the model
premium is 3.965696. A 3.90/4.10 quote implies 20.1247% volatility at mid.
The example buys ten calls at 3.80 (multiplier 100) and sells two futures
at 101 (multiplier 10). At 100.95/101.05 on the future, crossing both
spreads reduces marked P&L by EUR 101 relative to mid.

The low-level model is a mathematical calculator. Use reprice for freshness
controls. Manual phase 1 snapshots still accept caller-provided marks.
Pricing uses binary64 and converts marks to Decimal for accounting. Extremely
deep ITM/OTM premiums may lose time value at machine precision. No live data,
volatility smile, discrete dividends, exchange calendars or order routing.
