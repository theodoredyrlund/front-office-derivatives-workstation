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
