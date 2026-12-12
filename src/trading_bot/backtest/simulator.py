"""Fake-market tester (simulator) for daily and 1-minute bars. Fake money only.

Piece 1: costs. Every fill pays half the spread plus slippage, and the real fees:
- crypto: Alpaca taker fee (market orders) on every buy and sell
- stocks: $0 commission, but SEC + FINRA TAF fees on sells and a tiny CAT fee on both
  sides; Alpaca adds up a day's fees and rounds the total UP to the next cent.
"""

from __future__ import annotations

import bisect
import math
import random
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import numpy as np
import numpy.typing as npt
import polars as pl

from trading_bot.risk.manager import Limits, RiskManager
from trading_bot.strategy.base import FIELDS, NY, BarStrategy, History, SymbolBars


def is_crypto(symbol: str) -> bool:
    return "/" in symbol


@dataclass(frozen=True)
class Costs:
    half_spread_bps: dict[str, float]
    slippage_ticks: float = 1.0
    slippage_bps: float = 1.0
    tick: float = 0.01
    crypto_taker: float = 0.0025
    sec_per_million: float = 20.60
    taf_per_share: float = 0.000195
    taf_cap: float = 9.79
    cat_per_share: float = 0.000000333
    slip_mult: float = 1.0  # sensitivity test: 0.5 or 1.5

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> Costs:
        sf = cfg["stock_fees"]
        return cls(
            half_spread_bps=dict(cfg["half_spread_bps"]),
            slippage_ticks=cfg["slippage_ticks"], slippage_bps=cfg["slippage_bps"],
            tick=cfg["tick"], crypto_taker=cfg["crypto_fee"]["taker"],
            sec_per_million=sf["sec_per_million"], taf_per_share=sf["taf_per_share"],
            taf_cap=sf["taf_cap"], cat_per_share=sf["cat_per_share"],
        )

    def slippage(self, price: float) -> float:
        """Dollars per unit lost to a bad fill: at least 1 tick (configurable)."""
        base = max(self.slippage_ticks * self.tick, self.slippage_bps / 1e4 * price)
        return base * self.slip_mult

    def fill_price(self, symbol: str, side: int, ref_price: float) -> float:
        """side +1 buy / -1 sell. Buyers pay above the reference price, sellers get below it."""
        half = self.half_spread_bps.get(symbol, 5.0) / 1e4 * ref_price
        return ref_price + side * (half + self.slippage(ref_price))

    def fee(self, symbol: str, side: int, qty: float, price: float) -> float:
        """Fee in dollars for one fill, before any daily rounding."""
        qty = abs(qty)
        if is_crypto(symbol):
            return self.crypto_taker * qty * price
        f = self.cat_per_share * qty
        if side < 0:
            f += self.sec_per_million / 1e6 * qty * price
            f += min(self.taf_per_share * qty, self.taf_cap)
        return f


def round_up_cent(x: float) -> float:
    """Alpaca rounds a day's total stock fees UP to the cent: $0.00083 -> $0.01."""
    return math.ceil(round(x * 100, 9)) / 100 if x > 0 else 0.0


@dataclass
class StockFeeDay:
    """Collects one day's stock fees and charges the rounded-up total when the day ends."""

    day: str | None = None
    pending: float = 0.0
    charged: list[float] = field(default_factory=list)

    def add(self, day: str, fee: float) -> float:
        """Add a fee. Returns what to charge now (yesterday's rounded total, if the day changed)."""
        due = self.close_day() if day != self.day else 0.0
        self.day = day
        self.pending += fee
        return due

    def close_day(self) -> float:
        due = round_up_cent(self.pending)
        if due:
            self.charged.append(due)
        self.pending = 0.0
        return due


# ---------------------------------------------------------------------------
# Piece 2: the replay loop
# ---------------------------------------------------------------------------
# Timing rules (no peeking):
# - A bar can be seen only once it is finished (its end time).
# - An order decided at time T fills at the OPEN of the first bar that starts at or after T
#   (fill_delay_bars=2 means the bar after that: the "2x latency" test).
# - Stock daily bars open 9:30 AM and finish 4 PM New York time.
# - At most max_volume_fraction of a bar's volume fills (partial fill); some orders are
#   refused at random (reject_prob). Strategies send targets every bar, so they try again.
# - Risk check uses the worst price inside each bar (low for a long position). On a halt
#   everything is sold at that worst price and the strategy is never called again.
# - At the end everything is sold at the last close, paying normal costs.


@dataclass
class SimConfig:
    start_cash: float = 50.0
    fill_delay_bars: int = 1
    reject_prob: float = 0.01
    max_volume_fraction: float = 0.01
    seed: int = 0

    @classmethod
    def from_config(cls, cfg: dict[str, Any], **override: Any) -> SimConfig:
        keys = ("start_cash", "fill_delay_bars", "reject_prob", "max_volume_fraction")
        return cls(**{k: cfg[k] for k in keys}, **override)


@dataclass
class Fill:
    ns: int
    symbol: str
    qty: float           # + bought, - sold
    ref_price: float     # the bar's open (or worst price on a halt)
    price: float         # what we actually paid/got
    fee: float           # crypto: fee charged; stocks: share of the day's rounded-up total
    partial: bool = False

    @property
    def spread_slip_cost(self) -> float:
        return abs(self.price - self.ref_price) * abs(self.qty)


@dataclass
class SimResult:
    name: str
    equity_ns: npt.NDArray[np.int64]
    equity: npt.NDArray[np.float64]
    fills: list[Fill]
    orders: int
    rejected: int
    partial: int
    expired: int
    cash_capped: int                 # buys shrunk because there wasn't enough cash
    vetoes: list[str]
    halt: str | None                 # the 15% drop halt that ended the test, if any
    halt_ns: int | None
    halt_log: list[tuple[str, str]]  # every halt: (New York day, reason)
    interest: float
    config: SimConfig
    costs: Costs

    @property
    def pnl(self) -> float:
        return float(self.equity[-1] - self.config.start_cash)

    @property
    def total_fees(self) -> float:
        return sum(f.fee for f in self.fills)

    @property
    def total_spread_slip(self) -> float:
        return sum(f.spread_slip_cost for f in self.fills)


@dataclass
class _Order:
    symbol: str
    dollars: float
    close_all: bool
    fill_index: int


_HOUR = 3_600_000_000_000
_DAY_CACHE: dict[int, str] = {}


def ny_day(ns: int) -> str:
    """New York date of a time. Cached per hour (fast for millions of 1-minute bars)."""
    h = ns // _HOUR
    d = _DAY_CACHE.get(h)
    if d is None:
        d = datetime.fromtimestamp(h * 3600, tz=NY).date().isoformat()
        _DAY_CACHE[h] = d
    return d


def to_symbol_bars(df: pl.DataFrame, symbol: str, timeframe: str) -> SymbolBars:
    """Bars table -> arrays with honest open/finish times."""
    ts = df["ts"].dt.epoch("ns").to_numpy().astype(np.int64)
    hour = 3_600_000_000_000
    if timeframe == "1Day" and not is_crypto(symbol):
        # Alpaca stamps stock days at midnight New York. Session: 9:30 AM -> 4 PM.
        start, end = ts + int(9.5 * hour), ts + 16 * hour
    elif timeframe == "1Day":
        start, end = ts, ts + 24 * hour
    else:
        start, end = ts, ts + 60_000_000_000
    cols = {f: df[f].to_numpy().astype(np.float64) for f in FIELDS}
    return SymbolBars(start_ns=start, end_ns=end, cols=cols)


def regular_session(df: pl.DataFrame) -> pl.DataFrame:
    """Stock 1-minute bars: keep 9:30 AM - 4 PM New York only."""
    ny = df["ts"].dt.convert_time_zone("America/New_York")
    mins = ny.dt.hour().cast(pl.Int32) * 60 + ny.dt.minute().cast(pl.Int32)
    return df.filter(((mins >= 570) & (mins < 960)).to_list())


def tbill_lookup(rates: pl.DataFrame) -> tuple[list[str], list[float]]:
    return [d.isoformat() for d in rates["date"].to_list()], rates["rate_pct"].to_list()


class Simulator:
    def __init__(self, costs: Costs, limits: Limits, cfg: SimConfig,
                 cash_rates: pl.DataFrame | None = None) -> None:
        self.costs, self.limits, self.cfg = costs, limits, cfg
        self.rates = tbill_lookup(cash_rates) if cash_rates is not None else None

    def run(self, strategy: BarStrategy, bars: dict[str, SymbolBars]) -> SimResult:
        cfg, costs = self.cfg, self.costs
        rng = random.Random(cfg.seed)
        risk = RiskManager(self.limits, resume_daily_halt=True)
        hist = History(bars)
        syms = list(bars)
        qty = dict.fromkeys(syms, 0.0)
        last = dict.fromkeys(syms, math.nan)
        pending: dict[str, _Order] = {}
        cash = cfg.start_cash
        fills: list[Fill] = []
        fee_day = StockFeeDay()
        day_fills: list[Fill] = []
        n_orders = n_rej = n_part = n_exp = n_cash = 0
        interest = 0.0
        acc_day: str | None = None
        eq_ns: list[int] = []
        eq: list[float] = []
        halt_ns: int | None = None

        def charge_stock_fees(due: float) -> None:
            nonlocal cash
            if due:
                cash -= due
                raw = list(day_fills)
                share = due / len(raw) if raw else 0.0
                for f in raw:
                    f.fee += share
            day_fills.clear()

        def execute(sym: str, q: float, ref: float, ns: int, partial: bool) -> None:
            nonlocal cash
            side = 1 if q > 0 else -1
            px = costs.fill_price(sym, side, ref)
            fee = costs.fee(sym, side, q, px)
            cash -= q * px
            qty[sym] += q
            if abs(qty[sym]) < 1e-12:
                qty[sym] = 0.0
            f = Fill(ns, sym, q, ref, px, 0.0, partial)
            if is_crypto(sym):
                f.fee = fee
                cash -= fee
            else:
                charge_stock_fees(fee_day.add(ny_day(ns), fee))
                day_fills.append(f)
            fills.append(f)

        # every bar of every symbol, in the order they finish
        events = sorted(
            (int(e), s, j) for s in syms for j, e in enumerate(bars[s].end_ns)
        )
        i = 0
        while i < len(events):
            now = events[i][0]
            batch = []
            while i < len(events) and events[i][0] == now:
                batch.append(events[i])
                i += 1
            day = ny_day(now)
            risk.maybe_resume(day)  # daily-loss halt ends when the next trading day starts
            if fee_day.day is not None and day != fee_day.day:  # charge yesterday's stock fees
                charge_stock_fees(fee_day.close_day())
                fee_day.day = None
            # cash interest (Baseline B only): per calendar day, yesterday's known rate
            if self.rates is not None:
                if acc_day is not None and day > acc_day and cash > 0:
                    days = (date.fromisoformat(day) - date.fromisoformat(acc_day)).days
                    k = bisect.bisect_left(self.rates[0], day) - 1
                    if k >= 0:
                        add = cash * self.rates[1][k] / 100 * days / 360
                        cash += add
                        interest += add
                acc_day = day if acc_day is None or day > acc_day else acc_day
            for _, s, j in batch:
                b = bars[s]
                o = pending.get(s)
                if o is not None and o.fill_index == j and not risk.halted:
                    del pending[s]
                    ref = float(b.cols["open"][j])
                    if rng.random() < cfg.reject_prob:
                        n_rej += 1
                    else:
                        side = 1 if o.dollars > 0 else -1  # spend/raise exactly o.dollars
                        want = o.dollars / costs.fill_price(s, side, ref)
                        if o.close_all or (o.dollars < 0 and -want > qty[s]):
                            want = -qty[s]
                        if want > 0:  # broker refuses buys beyond the cash we have
                            px = costs.fill_price(s, 1, ref)
                            fee_rate = costs.crypto_taker if is_crypto(s) else 0.0
                            affordable = max(0.0, cash - 0.01) / (px * (1 + fee_rate))
                            if want > affordable:
                                want = affordable
                                n_cash += 1
                        cap = cfg.max_volume_fraction * float(b.cols["volume"][j])
                        part = abs(want) > cap
                        if part:
                            want = math.copysign(cap, want)
                            n_part += 1
                        if want > 1e-12 or want < 0:
                            execute(s, want, ref, int(b.start_ns[j]), part)
                elif o is not None and o.fill_index < j:
                    del pending[s]
                    n_exp += 1
                last[s] = float(b.cols["close"][j])
                hist._reveal(s, j + 1, now)
            worst = cash  # after this bar's fills
            for s in syms:
                if qty[s]:
                    lo_hi = [b for b in batch if b[1] == s]
                    if lo_hi:
                        j = lo_hi[0][2]
                        p = bars[s].cols["low" if qty[s] > 0 else "high"][j]
                    else:
                        p = last[s]
                    worst += qty[s] * float(p)
            if not risk.halted and risk.on_equity(worst, day):
                halt_ns = now
                pending.clear()
                for s in syms:
                    if qty[s]:
                        jj = next((b[2] for b in batch if b[1] == s), None)
                        p = (float(bars[s].cols["low" if qty[s] > 0 else "high"][jj])
                             if jj is not None else last[s])
                        execute(s, -qty[s], p, now, False)
            equity = cash + sum(qty[s] * last[s] for s in syms if qty[s])
            risk.on_equity(equity, day)
            eq_ns.append(now)
            eq.append(equity)
            if risk.halted:
                continue
            values = {s: qty[s] * last[s] for s in syms if qty[s]}
            hist._pos = dict(values)
            targets = strategy.on_bar(hist)
            for s, tgt in targets.items():
                if s in pending or math.isnan(last[s]):
                    continue
                cur = values.get(s, 0.0)
                d = risk.size_order(s, tgt, cur, values, now, day)
                if d:
                    k = int(np.searchsorted(bars[s].start_ns, now, "left")) + cfg.fill_delay_bars - 1
                    if k < len(bars[s].start_ns):
                        pending[s] = _Order(s, d, close_all=(tgt <= 0 and d <= -cur + 1e-12), fill_index=k)
                        n_orders += 1
                    values[s] = cur + d
        # the end: sell everything at the last close, paying normal costs
        end_ns = events[-1][0] if events else 0
        for s in syms:
            if qty[s]:
                execute(s, -qty[s], last[s], end_ns, False)
        charge_stock_fees(fee_day.close_day())
        if eq:
            eq[-1] = cash
        return SimResult(
            name=strategy.name, equity_ns=np.array(eq_ns, dtype=np.int64),
            equity=np.array(eq, dtype=np.float64), fills=fills, orders=n_orders,
            rejected=n_rej, partial=n_part, expired=n_exp, cash_capped=n_cash, vetoes=risk.vetoes,
            halt=risk.final_halt, halt_ns=halt_ns if risk.final_halt else None,
            halt_log=risk.halt_log, interest=interest, config=cfg, costs=costs,
        )
