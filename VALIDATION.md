# Workstation verification

Run `python -m unittest discover`, `python -m examples.audit` and
`python -m examples.desk` with Python 3.12. See [the scope review](AUDIT.md)
for reference values. The local review passed 78 tests. Statement coverage
was 989 of 1,037 executable statements in workstation (95.37%).
This excludes JavaScript, examples and tests.

The browser check covered automatic and individual decisions, the blocked
request, a different first decision, reset, navigation and CSV export
(11 executions plus header). The 390 px viewport had no page overflow.
The generated
HTML matched the committed demonstration byte for byte.

For timing, compare medians and 95th percentiles over 500 calls after 20
warmups. Timings are not acceptance limits.

## Phase 1 acceptance checks

Run `python3.12 -m unittest tests.test_phase_one -v` from the repository root.
Run the full suite and all examples before releasing. Inspect the Actions
run for the commit being released.

## Three-day replay

Start with EUR 100,000. Each day trades one option and one future in EQD.
The option multiplier is 100 and the futures multiplier is 10. A negative
quantity denotes a sale. The same history is queried before and after each
settlement, with later events already loaded and duplicate messages replayed.

| Day | Option fill | Future fill | Closing marks (option, future) | Margin | Closing cash | NAV | Daily P&L |
|---|---|---|---|---:|---:|---:|---:|
| 1 | +3 at 5 | +2 at 100 | 6, 110 | 200 | 98,700 | 100,500 | 500 |
| 2 | −4 at 7 | −3 at 115 | 8, 112 | 130 | 101,630 | 100,830 | 330 |
| 3 | +1 at 6 | +1 at 109 | flat, 108 | 30 | 101,060 | 101,060 | 230 |

Day 2 closes two long futures at a gain of 100 and opens one short that
earns another 30. Day 3 closes the short at 109. Final option P&L is 700,
futures P&L is 360 and no market marks are needed for flat positions.

## Failure cases and independent checks

- Inject EUR 15,000 separately into cash and unsettled futures P&L.
  The reported discrepancy must equal EUR 15,000 in each case.
- Pay EUR 200,000 for calls then mark them at EUR 250,000. P&L is positive
  EUR 50,000 even though cash fell. Negative cash is allowed in this model.
- Omit an open option mark, then retry with a valid zero premium.
- Reject ambiguous symbols, post-expiry executions and missing cutoffs.
- Check expired open contracts stop valuation pending lifecycle handling.

Decimal arithmetic can leave fractional-cent residuals. Compare at the
reporting precision when investigating rounding. The API returns raw values.

## Phase 2 acceptance checks

Run `python -m unittest tests.test_pricing -v`. The one-year ATM benchmark
(S = K = 100, r = 5%, q = 0, volatility = 20%) gives a 10.4505835722 call
and a 5.5735260223 put. Check discounted put-call parity at four strikes
and four volatilities. Compare all five Greeks on calls and puts against
central differences, including a one-minute time bump. In the mixed book,
model, mid and exit P&L round to EUR 165.60, 200 and 99 respectively.
All three must reconcile. Missing or stale data must block repricing.

## Phase 3 acceptance checks

Run `python -m examples.hedging`. The inventory is short ten XYZ calls
(strike 105, multiplier 100, half a year initially, spot 100, vol 20%,
rate 3%, yield 1%). Initial delta is −417.2505 shares. Buying 417 shares
removes the EUR 10,000 cash delta breach but leaves the EUR 250 per point
vega breach. The illustrative gamma limit is EUR 50 per 1% move.

Every path has seven observations 15 minutes apart. Stock execution costs
are 2 bps per side. All scenarios close the stock hedge at the last tick.

| Spot path | No hedge | 15 min | 15 min, 50-share band | 45 min |
|---|---:|---:|---:|---:|
| 100 to 106 in unit steps | −2994.37 | −103.23 | −184.15 | −264.02 |
| 100 to 94 in unit steps | 2021.26 | −95.00 | −174.98 | −253.97 |
| 100, 102, 99, 103, 98, 101, 100 | 1.06 | −903.53 | −903.53 | −267.99 |

For the last path, the 15-minute hedge trades +417, +55, −82, +110,
−137, +82, −445 shares. Net shares are zero. Signed stock cash flows sum
to −878 before fees. Subtract EUR 26.59 in costs and add the option mark
change of EUR 1.06 to get EUR −903.53. A short-gamma hedge buys after
rises and sells after falls. A return to the opening spot need not undo
those losses. The three paths are illustrative, not a strategy ranking.

## Integrated acceptance test

Run `python -m unittest tests.test_session -v` and `python -m examples.desk`.
Test every six-letter accept/refuse path, verifying prefix independence,
cash delta, gamma, vega, stress bounds and attribution. On the automatic
path R4 is absent and H4 adjusts existing inventory. Futures turnover
is 125, net quantity is +13, and the final futures settlement is EUR
−1,086.34. Cash of EUR 99,058.66 plus options of EUR 410.01 yields NAV
of EUR 99,468.67. Declining all requests preserves EUR 100,000.
