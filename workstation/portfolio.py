"""Price open positions and reuse the phase 1 accounting engine."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping, Tuple

from .book import BookSnapshot, ValuationError
from .instrument import Instrument, Option
from .pricing import European, forward
from .quality import Policy, Quote, Severity, freshness, utc, validate


@dataclass(frozen=True)
class Valuation:
    snapshot: BookSnapshot
    marks: Mapping[Instrument, Decimal]
    warnings: Tuple[str, ...]


def reprice(book, at, previous_close_nav, inputs, mode="model", policy=Policy()):
    """Model inputs keyed by symbol. Mid and exit quotes keyed by contract."""
    if mode not in ("model", "mid", "exit"):
        raise ValueError("Choose model, mid or exit")
    at = utc(at)
    marks, warnings = {}, []
    for contract, qty in book.open_quantities(at).items():
        if mode == "model":
            data = inputs.get(contract.underlying)
            check = validate(data, at, policy)
            if data is not None and getattr(data, "underlying", None) != contract.underlying:
                raise ValuationError(f"Symbol mismatch for {contract}")
        else:
            data = inputs.get(contract)
            if not isinstance(data, Quote):
                raise ValuationError(f"Missing quote for {contract}")
            if isinstance(contract, Option) and data.bid < 0:
                raise ValuationError(f"Negative option quote for {contract}")
            check = freshness(data.as_of, at, policy)
        if check.severity == Severity.ERROR:
            raise ValuationError(f"{contract}: {check.reason}")
        if check.severity == Severity.WARNING:
            warnings.append(f"{contract}: {check.reason}")
        if mode == "model":
            try:
                price = (European(contract, data, at).price() if isinstance(contract, Option)
                         else forward(data, contract.expiry, at))
                marks[contract] = Decimal(str(price))
            except (ArithmeticError, ValueError) as exc:
                raise ValuationError(f"Cannot price {contract}: {exc}") from exc
        else:
            marks[contract] = data.mid if mode == "mid" else data.exit_price(qty)
    result = book.snapshot(at, marks, previous_close_nav=previous_close_nav)
    return Valuation(result, marks, tuple(warnings))
