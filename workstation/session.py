"""One fictional XYZ session. Branch only at RFQs, never on a future mark."""
import csv
from dataclasses import dataclass
from datetime import datetime, time, timezone
from decimal import Decimal as D
from pathlib import Path

from .book import TradingBook
from .booking import Execution, TradeRegistry
from .hedging import explain
from .instrument import Option, OptionType
from .making import EXPIRY, FEE, FUT, LIMITS, Surface, metrics, optimize, quote
from .market_data import MarketData
from .risk import position_risk
from .trade import FutureTrade, OptionTrade, Side

DATA = Path(__file__).resolve().parents[1] / "data/session.csv"
OPENING = D(100000)


@dataclass(frozen=True)
class Event:
    surface: Surface
    option: object = None
    size: int = 0
    client: str = ""


def read_day(path=DATA):
    events = []
    with open(path, encoding="utf-8") as file:
        for row in csv.DictReader(file):
            at = datetime.fromisoformat("2026-12-22T"+row["utc"]+"+00:00")
            if events and events[-1].surface.market.as_of >= at:
                raise ValueError("Unordered observations")
            surface = Surface(MarketData("XYZ", at, D(row["spot"]), D(".03"), D(".01"), D(row["vol"])))
            if row["kind"]:
                opt = Option("XYZ", EXPIRY, 100, OptionType[row["kind"]], D(row["strike"]))
                if row["client"] not in ("BUY", "SELL") or int(row["quantity"]) <= 0:
                    raise ValueError("Invalid request")
                events.append(Event(surface, opt, int(row["quantity"]), row["client"]))
            elif any(row[k] for k in ("strike", "quantity", "client")):
                raise ValueError("Incomplete RFQ")
            else:
                events.append(Event(surface))
    if len(events) < 2 or events[0].option or events[-1].option:
        raise ValueError("Require opening and closing snapshots")
    return events


def label(c):
    return "FUT" if c == FUT else f"{c.option_type.name} {c.strike}"


def proposal(event, holdings):
    if not event.option:
        return {}, optimize(event.surface, holdings)
    c = event.option
    q = quote(event.surface, c, holdings.get(c, 0), event.size)
    signed = -event.size if event.client == "BUY" else event.size
    candidate = dict(holdings)
    candidate[c] = candidate.get(c, 0)+signed
    plan = optimize(event.surface, candidate)
    fair = event.surface.price(c)
    px = q.ask if signed < 0 else q.bid
    edge = (fair-px)*signed*c.multiplier
    cost = FEE*abs(plan.order)*FUT.multiplier if plan else None
    # Compare identical timestamps, avoiding a mixture of market and trade effects.
    spot = float(event.surface.market.spot)
    def summary(values):
        delta, gamma, vega, stress = values
        return [delta*spot, gamma, vega, min(stress)]
    before = summary(metrics(event.surface, holdings))
    traded = summary(metrics(event.surface, candidate))
    covered = summary((plan.delta, plan.gamma_cash, plan.vega, plan.stresses)) if plan else None
    blockers = []
    if abs(traded[1]) > LIMITS.cash_gamma_1pct:
        blockers.append("gamma")
    if abs(traded[2]) > LIMITS.vega:
        blockers.append("vega")
    if not plan and not blockers:
        blockers.append("contraintes de couverture")
    return dict(premium=float(px*event.size*c.multiplier), edge=float(edge),
                cost=float(cost) if plan else None, net=float(edge-cost) if plan else None,
                before=before, traded=traded, covered=covered, blockers=blockers,
                contract=label(c), size=event.size, side=event.client,
                fair=float(fair), bid=float(q.bid), ask=float(q.ask),
                possible=plan is not None, hedge=plan.order if plan else None,
                inventory=holdings.get(c, 0)), plan


def run(events, choices=""):
    """A accepts feasible requests. R declines. Unspecified decisions default to A."""
    if set(choices)-set("AR") or len(choices)>sum(bool(e.option) for e in events):
        raise ValueError("Invalid decision sequence")
    registry = TradeRegistry()
    book = TradingBook(registry, "EQD", OPENING)
    history, prior, decisions = [], None, iter(choices)
    totals = dict.fromkeys(("delta", "gamma", "vega", "theta", "rho", "residual",
                            "futures", "edge", "cost"), 0.)
    for index, event in enumerate(events):
        surface = event.surface
        m = surface.market
        at = m.as_of
        qty = book.open_quantities(at)
        residual_start = totals["residual"]
        if prior:
            days = (at-prior.market.as_of).total_seconds()/86400
            for c, n in qty.items():
                move = float((surface.price(c)-prior.price(c))*n*c.multiplier)
                if c == FUT:
                    totals["futures"] += move
                else:
                    old = prior.inputs(c)
                    attr = explain(position_risk(c, n, old, old.as_of), old, surface.inputs(c), days)
                    for key, x in vars(attr).items():
                        totals[key] += x
                    totals["residual"] += move-attr.total
        rfq, plan = proposal(event, qty)
        status = "Ouverture" if index == 0 else "Clôture"
        if rfq:
            accept = next(decisions, "A") == "A"
            if accept and plan:
                buy = event.client == "SELL"
                px = D(str(rfq["bid" if buy else "ask"]))
                trade = OptionTrade(event.option, Side.BUY if buy else Side.SELL, event.size, px)
                registry.book(Execution(f"R{index}", at, "TD", "EQD", "Client", trade))
                totals["edge"] += float((surface.price(event.option)-px)*trade.signed_quantity*trade.instrument.multiplier)
                status = "Exécutée"
            else:
                status = "Bloquée" if not plan else "Déclinée"
                plan = optimize(surface, qty)
        if not plan:
            raise ValueError("No feasible hedge for existing inventory")
        h = plan.order
        if h:
            px = surface.price(FUT)+(FEE if h > 0 else -FEE)
            trade = FutureTrade(FUT, Side.BUY if h > 0 else Side.SELL, abs(h), px)
            registry.book(Execution(f"H{index}", at, "TD", "EQD", "Hedge", trade))
            totals["cost"] -= float(FEE*abs(h)*FUT.multiplier)
        qty = book.open_quantities(at)
        marks = {c: surface.price(c) for c in qty}
        snap = book.snapshot(at, marks, previous_close_nav=OPENING)
        if index == len(events)-1:
            book.ledger.settle(at.date(), FUT, surface.price(FUT))
            close = book.snapshot(datetime.combine(at.date(), time.max, timezone.utc),
                                  marks, previous_close_nav=OPENING)
            if abs(close.nav-snap.nav) > D("0.000001"):
                raise ArithmeticError("Settlement changed NAV")
            snap = close
        gap = float(snap.daily_pnl)-sum(totals.values())
        if abs(gap)>1e-6 or abs(snap.reconciliation_error)>D("0.000001"):
            raise ArithmeticError("P&L does not reconcile")
        delta, gamma, vega, stress = metrics(surface, qty)
        residual_move = totals["residual"]-residual_start
        usage = [abs(delta*float(m.spot))/LIMITS.cash_delta,
                 abs(gamma)/LIMITS.cash_gamma_1pct, abs(vega)/LIMITS.vega]
        history.append(dict(usage=usage, residual_move=residual_move,
                            time=at.strftime("%H:%M"), spot=float(m.spot), vol=float(m.volatility),
                            rfq=rfq, status=status, hedge=h, cash=float(snap.cash),
                            nav=float(snap.nav), pnl=float(snap.daily_pnl), gap=gap,
                            option_value=float(snap.option_value), vm=float(snap.settled_futures),
                            unsettled=float(snap.unsettled_futures), delta=delta,
                            gamma=gamma, vega=vega, stress=stress, explain=totals.copy(),
                            positions={label(c): n for c,n in qty.items()},
                            fills=[(e.trade_id,label(e.trade.instrument),e.trade.signed_quantity,
                                    float(e.trade.price if isinstance(e.trade, FutureTrade)
                                          else e.trade.premium))
                                   for e in registry.executions() if e.executed_at == at]))
        prior = surface
    return history
