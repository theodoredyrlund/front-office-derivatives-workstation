# Phase 1 acceptance checks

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
