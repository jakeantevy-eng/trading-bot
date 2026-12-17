"""Live paper-trading runner: several DAY strategies at once on the Alpaca PAPER account
(fake money), with the same strategy code and the same risk limits as the simulator.

Start (Monday, before 9:30 AM New York):   uv run python -m trading_bot.execution.paper_runner
Read-only check (no orders):               uv run python -m trading_bot.execution.paper_runner --check
Automatic weekday start (used by the 9:00 AM schedule): ... paper_runner --auto
Wait for the next weekday 9:00 AM, then --auto:          ... paper_runner --wait
Allow starts again after a risk halt (Jake only):       ... paper_runner --clear-halt
Dry run on a saved day (pretend broker):   uv run python -m trading_bot.execution.paper_runner --dry-run 2026-12-11
Emergency stop:                            uv run python -m trading_bot.ops.killswitch

What it does every second:
- KILL file present -> cancel all orders, sell everything, stop (within 2 seconds).
- picks up newly finished 1-minute bars (9:30-4 only) and shows them to each strategy;
- every strategy has its own label in the logs and its own pretend balance;
- turns each strategy's target into orders, through the risk manager. Paper only, approved by
  Jake 2026-12-15: the bot's balance is the real Alpaca paper balance (about $100,000), split
  equally between the strategies. Each strategy: up to $5,000 held, $2,000 per order, daily
  loss 5% of its share, 15% drop from its peak -> that strategy alone sells and sits out until
  Jake runs --clear-halt. Whole account: up to $20,000 held in total, $2,000 per order, daily
  loss 5% of the balance, 15% drop from peak; 1 order/second, 200/day, no orders on quotes
  older than 500 ms; buying stops when only (strategies + 5) of the 200 daily orders are left,
  so every strategy can still sell. Buys past a limit are refused and logged as "account_veto" with why;
- 3:45 PM no new trades; 3:50 PM strategies sell; 3:53 PM runner sells anything left;
  3:55 PM if anything is still held, it closes the whole account and raises an alert;
  then it cancels all orders and stops.
Daily-loss or 15%-drop halt -> sell everything and stop until restarted by hand: the halt is
saved, and every later start (including the automatic one) refuses until --clear-halt is run.
Safety sell (2026-12-17): on battery, prices more than 2 minutes late, or the bot stalled for
over 2 minutes (computer asleep) -> no buying, every strategy sells; buying resumes after 5 calm
minutes. Orders: each has its own id; if Alpaca's answer is lost, the bot asks Alpaca for that id
before retrying, so an order is never sent twice. At start and every 5 minutes the strategies'
books are matched with Alpaca's real positions: shares no strategy owns are sold, shares the
books have but Alpaca doesn't are taken off the books; both raise an alert.
--auto only trades full days (9:30-4:00); holidays and short days are skipped. It retries the
check for up to 5 minutes, since the internet can take a moment after the Mac wakes up.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import sqlite3
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import IO, Any

import numpy as np
import yaml

from trading_bot.data.recorder import Log
from trading_bot.execution.broker import AlpacaPaperBroker, Bar, Broker, FakeBroker, OrderState
from trading_bot.ops.power import on_battery
from trading_bot.risk.manager import Limits, RiskManager
from trading_bot.strategy.base import NY, BarStrategy, History, SymbolBars
from trading_bot.strategy.baselines import CoinFlipDay
from trading_bot.strategy.bollinger import Bollinger
from trading_bot.strategy.channel import ChannelBreakout
from trading_bot.strategy.day_swing import ny_minute
from trading_bot.strategy.gap import Gap
from trading_bot.strategy.ma_cross import MACross
from trading_bot.strategy.ml import MLPredict
from trading_bot.strategy.momentum import Momentum
from trading_bot.strategy.orb import OpeningRangeBreakout
from trading_bot.strategy.rsi import RSI
from trading_bot.strategy.volume_spike import VolumeSpike
from trading_bot.strategy.vwap import VWAP

ROOT = Path(__file__).resolve().parents[3]
MIN_NS = 60_000_000_000
OPEN_MIN, CLOSE_MIN = 9 * 60 + 30, 16 * 60
FORCE_SELL_MIN = 15 * 60 + 53   # runner sells whatever a strategy still holds
MUST_BE_FLAT_MIN = 15 * 60 + 55  # anything left: close the whole account, alert
BAR_DELAY_NS = 3_000_000_000     # wait 3 s after a minute ends before asking for its bar
POLL_NS = 5_000_000_000
RECONCILE_NS = 300_000_000_000  # match our books with Alpaca's real positions every 5 minutes
LATE_NS = 120_000_000_000  # prices (or the bot itself) more than 2 minutes behind -> safety sell
POWER_NS = 30_000_000_000  # how often to ask whether the computer is on battery
CALM_NS = 300_000_000_000  # after a safety sell, buy again only after 5 calm minutes
EXIT_SPARE = 5  # daily orders kept for selling: one per strategy plus this many


def ny_day(ns: int) -> str:
    return datetime.fromtimestamp(ns / 1e9, tz=NY).date().isoformat()


def regular(b: Bar) -> bool:
    return OPEN_MIN <= ny_minute(b.start_ns) < CLOSE_MIN


@dataclass
class Book:
    """One strategy's own share of the account, built from its own fills."""

    label: str
    strategy: BarStrategy
    qty: float = 0.0
    cash: float = 0.0  # money in (+) / out (-) from this strategy's fills
    order: OrderState | None = None
    applied: float = 0.0  # filled qty of `order` already counted
    applied_cash: float = 0.0
    target: float | None = None  # this bar's target in dollars (None = leave alone)
    start: float = 50.0  # this strategy's own pretend balance
    closed: float = 0.0  # its profit on earlier days
    peak: float = 50.0
    halted: str | None = None  # its own risk halt: sells and sits out until cleared
    risk: RiskManager = field(default_factory=lambda: RiskManager(Limits()))

    def value(self, price: float) -> float:
        return self.qty * price

    def equity(self, price: float) -> float:
        held = self.qty * price if self.qty else 0.0
        return self.start + self.closed + self.cash + held

    def pnl(self, price: float) -> float:
        return self.cash + self.qty * price


class Ledger:
    """SQLite record of every order and fill (data/paper.sqlite)."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS orders (client_id TEXT PRIMARY KEY, "
                        "order_id TEXT, strategy TEXT, ts_ns INTEGER, symbol TEXT, side INTEGER, "
                        "notional REAL, qty REAL, status TEXT, filled_qty REAL, avg_price REAL)")
        self.db.commit()

    def save(self, o: OrderState, strategy: str, ts_ns: int, notional: float | None,
             qty: float | None) -> None:
        self.db.execute("INSERT OR REPLACE INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (o.client_id, o.order_id, strategy, ts_ns, o.symbol, o.side, notional,
                         qty, o.status, o.filled_qty, o.avg_price))
        self.db.commit()

    def update(self, o: OrderState) -> None:
        self.db.execute("UPDATE orders SET status=?, filled_qty=?, avg_price=? WHERE client_id=?",
                        (o.status, o.filled_qty, o.avg_price, o.client_id))
        self.db.commit()


@dataclass
class State:
    """Survives restarts (data/paper_state.json): the equity peak for the 15% drop rule."""

    path: Path
    start_equity: float
    peak: float = 0.0
    closed_pnl: float = 0.0  # profit of all finished days
    halted: str | None = None  # set by a risk halt; blocks every start until Jake clears it
    books: dict[str, dict[str, Any]] = field(default_factory=dict)  # each strategy's own $50

    @classmethod
    def load(cls, path: Path, start_equity: float) -> State:
        if path.exists():
            d = json.loads(path.read_text())
            return cls(path, d.get("start_equity", start_equity), d["peak"], d["closed_pnl"],
                       d.get("halted"), d.get("books", {}))
        return cls(path, start_equity, start_equity, 0.0)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"_": "state: paper runner, do not edit by hand",
                                         "start_equity": self.start_equity,
                                         "peak": self.peak, "closed_pnl": self.closed_pnl,
                                         "halted": self.halted, "books": self.books}))


@dataclass
class Runner:
    books: list[Book]
    broker: Broker
    limits: Limits
    log: Log
    state: State
    ledger: Ledger
    symbol: str = "SPY"
    kill_path: Path = ROOT / "KILL"
    risk: RiskManager = field(init=False)
    bars: list[Bar] = field(default_factory=list)
    last_poll_ns: int = 0
    last_reconcile_ns: int = 0
    last_status_min: int = -1
    price: float = float("nan")
    stopped: str | None = None
    account_limits: Limits | None = None  # None: same as `limits`
    book_start: float = 50.0  # each strategy's own pretend balance
    power_check: Callable[[], bool] = lambda: False  # live runs use on_battery
    last_tick_ns: int = 0
    last_power_ns: int = 0
    battery: bool = False
    unsafe_until_ns: int = 0  # safety sell in force until then: no buying, sell everything
    fix_order: OrderState | None = None  # an order that sells shares no strategy owns

    day: str = ""  # the trading day these holdings belong to

    def __post_init__(self) -> None:
        # account-wide limits (paper.account_limits; Jake approved 2026-12-13); a halt lasts
        # until restarted by hand. Each strategy keeps the $50-sized `limits` for itself.
        self.risk = RiskManager(self.account_limits or self.limits)
        for b in self.books:  # each strategy's own pretend $50, carried over from earlier days
            saved = self.state.books.get(b.label, {})
            b.risk = RiskManager(self.limits)
            b.start = self.book_start
            b.closed = saved.get("closed_pnl", 0.0)
            b.peak = saved.get("peak", b.start)
            b.halted = saved.get("halted")

    def _save_books(self) -> None:
        for b in self.books:
            self.state.books[b.label] = {"closed_pnl": b.closed, "peak": b.peak,
                                         "halted": b.halted, "day": self.day,
                                         "qty": b.qty, "cash": b.cash}
        self.state.save()

    # ---------- start ----------
    def preflight(self, now_ns: int) -> None:
        if self.kill_path.exists():
            raise SystemExit(f"KILL file exists ({self.kill_path}). Delete it by hand to restart.")
        if self.state.halted:
            raise SystemExit(f"Halted by a risk limit ({self.state.halted}). Only Jake can allow "
                             "a restart: paper_runner --clear-halt")
        self.log.event("start", account=self.broker.check_paper(),
                       strategies=[b.label for b in self.books])
        self.broker.cancel_all()
        self.day = ny_day(now_ns)
        for b in self.books:  # holdings saved earlier today (e.g. a restart mid-day)
            saved = self.state.books.get(b.label, {})
            if saved.get("day") == self.day:
                b.qty, b.cash = saved.get("qty", 0.0), saved.get("cash", 0.0)
        equity = self.state.start_equity + self.state.closed_pnl
        if equity <= self.state.peak * (1 - self.risk.limits.max_drawdown_frac):
            raise SystemExit(f"Stopped for good: equity ${equity:.2f} is 15%+ below the peak "
                             f"${self.state.peak:.2f}. Only Jake can decide what happens next.")
        self.risk.on_equity(equity, ny_day(now_ns))
        for b in self.books:
            eq = b.start + b.closed
            if not b.halted and eq <= b.peak * (1 - self.limits.max_drawdown_frac):
                b.halted = f"15% drop: ${eq:.2f} vs peak ${b.peak:.2f}"
            b.risk.on_equity(eq, ny_day(now_ns))
            if b.halted:
                self.log.alert("strategy_sitting_out", strategy=b.label, why=b.halted)
        self._save_books()
        self.warmup(now_ns)
        self._reconcile(now_ns)  # sells any shares no strategy owns, e.g. left from yesterday

    def warmup(self, now_ns: int) -> None:
        """Show the strategies the last few days of bars, exactly as in the simulator."""
        got = self.broker.bars(self.symbol, now_ns - 5 * 24 * 3600 * 10**9, now_ns)
        warm = [b for b in got if regular(b) and b.start_ns + MIN_NS <= now_ns]
        for i in range(len(warm)):
            self.bars = warm[: i + 1]
            for bk in self.books:
                bk.strategy.on_bar(self._history(self.bars[-1].start_ns + MIN_NS, bk))
        self.bars = warm
        if warm:
            self.price = warm[-1].close
        self.log.event("warmup", bars=len(warm))

    # ---------- every second ----------
    def tick(self, now_ns: int) -> bool:
        """One pass. Returns False once the runner has stopped."""
        if self.stopped:
            return False
        if self.kill_path.exists():
            self.stop(now_ns, "KILL file found", alert=True)
            return False
        m = ny_minute(now_ns)
        day = ny_day(now_ns)
        paused = now_ns - self.last_tick_ns if self.last_tick_ns else 0
        self.last_tick_ns = now_ns
        try:
            self._poll_orders(now_ns)
            if now_ns - self.last_poll_ns >= POLL_NS:
                self._poll_bars(now_ns)
            self._safety(now_ns, m, paused)
            equity = self._equity()
            if self.risk.on_equity(equity, day):
                self.state.halted = f"{day}: {self.risk.halted}"  # saved by stop()
                self.stop(now_ns, f"risk halt: {self.risk.halted}", alert=True)
                return False
            self._strategy_limits(day)
            if m >= FORCE_SELL_MIN:
                for bk in self.books:
                    if bk.qty > 1e-12:
                        bk.target = 0.0
            if m >= MUST_BE_FLAT_MIN:
                if self.broker.positions():
                    self.log.alert("not_flat_at_355", positions=self.broker.positions())
                self.stop(now_ns, "end of day: flat by 3:55 PM")
                return False
            if OPEN_MIN <= m < CLOSE_MIN:
                self._place_orders(now_ns, day)
            if now_ns - self.last_reconcile_ns >= RECONCILE_NS and OPEN_MIN <= m < CLOSE_MIN:
                self._reconcile(now_ns)
            if m != self.last_status_min and OPEN_MIN <= m < CLOSE_MIN:
                self.last_status_min = m
                self.log.event("status", equity=round(equity, 4), price=self.price,
                               books={b.label: {"qty": b.qty, "pnl": round(b.pnl(self.price), 4),
                                                "pretend_balance": round(b.equity(self.price), 4)}
                                      for b in self.books})
        except Exception as e:  # noqa: BLE001 - network trouble: log it, retry next second
            self.log.alert("tick_error", error=repr(e))
        return True

    def _safety(self, now_ns: int, m: int, paused: int) -> None:
        """On battery, prices more than 2 minutes late, or the bot itself stalled for over 2
        minutes (e.g. the computer slept): stop buying and sell everything. Buying resumes
        after 5 calm minutes."""
        if now_ns - self.last_power_ns >= POWER_NS:
            self.last_power_ns = now_ns
            self.battery = self.power_check()
        why = []
        if self.battery:
            why.append("computer is on battery")
        if paused > LATE_NS:
            why.append(f"bot was paused {paused / 1e9:.0f} s (computer asleep?)")
        if OPEN_MIN + 3 <= m < CLOSE_MIN:  # from 9:33 a fresh bar should arrive every minute
            last = self.bars[-1].start_ns + MIN_NS if self.bars else 0
            if now_ns - last > LATE_NS:
                why.append(f"prices {(now_ns - last) / 1e9:.0f} s late")
        if why:
            if now_ns >= self.unsafe_until_ns:
                self.log.alert("safety_sell", why=why,
                               holding={b.label: b.qty for b in self.books if b.qty > 1e-12})
            self.unsafe_until_ns = now_ns + CALM_NS
        elif self.unsafe_until_ns and now_ns >= self.unsafe_until_ns:
            self.unsafe_until_ns = 0
            self.log.event("safety_over", note="5 calm minutes: buying allowed again")
        if self.unsafe_until_ns:
            for b in self.books:
                b.target = 0.0 if b.qty > 1e-12 else None

    def _strategy_limits(self, day: str) -> None:
        """Each strategy's own $50 limits: daily loss $2.50, 15% drop from its own peak."""
        changed = False
        for b in self.books:
            if b.halted:
                continue
            eq = b.equity(self.price)
            if eq > b.peak:
                b.peak, changed = eq, True
            why = b.risk.on_equity(eq, day)
            if not why and eq <= b.peak * (1 - self.limits.max_drawdown_frac):
                why = f"15% drop: ${eq:.2f} vs peak ${b.peak:.2f}"
            if why:
                b.halted, changed = f"{day}: {why}", True
                self.log.alert("strategy_halt", strategy=b.label, why=why, equity=round(eq, 4))
                if b.qty > 1e-12:
                    b.target = 0.0
        if changed:
            self._save_books()

    def _history(self, now_ns: int, bk: Book) -> History:
        sb = SymbolBars(
            start_ns=np.array([b.start_ns for b in self.bars], dtype=np.int64),
            end_ns=np.array([b.start_ns + MIN_NS for b in self.bars], dtype=np.int64),
            cols={f: np.array([getattr(b, f) for b in self.bars], dtype=np.float64)
                  for f in ("open", "high", "low", "close", "volume")})
        h = History({self.symbol: sb})
        h._reveal(self.symbol, len(self.bars), now_ns)
        h._pos = {self.symbol: bk.value(self.bars[-1].close)} if bk.qty else {}
        return h

    def _poll_bars(self, now_ns: int) -> None:
        self.last_poll_ns = now_ns
        since = self.bars[-1].start_ns + 1 if self.bars else now_ns - 24 * 3600 * 10**9
        new = [b for b in self.broker.bars(self.symbol, since, now_ns)
               if regular(b) and b.start_ns + MIN_NS + BAR_DELAY_NS <= now_ns
               and (not self.bars or b.start_ns > self.bars[-1].start_ns)]
        for b in sorted(new, key=lambda x: x.start_ns):
            self.bars.append(b)
            self.price = b.close
            seen_at = b.start_ns + MIN_NS
            for bk in self.books:
                tgt = bk.strategy.on_bar(self._history(seen_at, bk))
                bk.target = tgt.get(self.symbol)
                if bk.halted:  # sitting out: only selling is allowed
                    bk.target = 0.0 if bk.qty > 1e-12 else None
                self.log.event("decision", strategy=bk.label, bar_start_ns=b.start_ns,
                               bar=[b.open, b.high, b.low, b.close, b.volume],
                               held=bk.qty, target=bk.target)

    def _poll_orders(self, now_ns: int) -> None:
        for bk in self.books:
            if bk.order is None:
                continue
            o = self.broker.order(bk.order)
            new_qty = o.filled_qty - bk.applied
            new_cash = o.filled_qty * o.avg_price - bk.applied_cash
            if new_qty > 1e-12:
                bk.qty += o.side * new_qty
                bk.cash -= o.side * new_cash
                bk.applied, bk.applied_cash = o.filled_qty, o.filled_qty * o.avg_price
                if abs(bk.qty) < 1e-9:
                    bk.qty = 0.0
                self.log.event("fill", strategy=bk.label, qty=o.side * new_qty,
                               price=o.avg_price, held=bk.qty, status=o.status,
                               pretend_balance=round(bk.equity(o.avg_price), 4))
                self._save_books()  # a restart today picks these holdings up again
            if o.done:
                self.ledger.update(o)
                if o.status != "filled":
                    self.log.alert("order_" + o.status, strategy=bk.label, client_id=o.client_id)
                bk.order = None
            else:
                bk.order = o

    def _equity(self) -> float:
        today = sum(b.pnl(self.price) for b in self.books) if self.price == self.price else 0.0
        eq = self.state.start_equity + self.state.closed_pnl + today
        if eq > self.state.peak:
            self.state.peak = eq
            self.state.save()
        return eq

    def _place_orders(self, now_ns: int, day: str) -> None:
        for bk in self.books:
            if bk.target is None or bk.order is not None:
                continue
            want, cur = bk.target, bk.value(self.price)
            total = sum(b.value(self.price) for b in self.books)
            if want <= 0 and bk.qty <= 1e-12:
                bk.target = None
                continue
            q = self.broker.quote(self.symbol)
            if self.risk.stale(q.ts_ns, now_ns) and not (want <= 0 and self.unsafe_until_ns):
                self.log.event("veto", strategy=bk.label, reason="stale quote",
                               age_ms=(now_ns - q.ts_ns) / 1e6)
                continue
            if want <= 0:  # sell everything this strategy holds (allowed even under $1)
                if not self.risk.count_order(self.symbol, now_ns, day):
                    continue
                self._send(bk, -1, now_ns, qty=bk.qty)
                continue
            # first this strategy's own $50 limits, then the real account-wide limits
            own = bk.risk.size_order(self.symbol, want, cur, {self.symbol: cur}, now_ns, day,
                                     count=False)
            delta = 0.0
            if own > 0 and self.risk.orders_left(day) <= len(self.books) + EXIT_SPARE:
                # keep enough of the 200 daily orders for every strategy to sell
                self.log.event("account_veto", strategy=bk.label, wanted=round(own, 2),
                               account_held=round(total, 2),
                               reason="saving the last daily orders for selling")
                bk.target = None
                continue
            if own > 0:
                n_vetoes = len(self.risk.vetoes)
                delta = self.risk.size_order(self.symbol, total + own, total,
                                             {self.symbol: total}, now_ns, day)
                if delta <= 0:
                    why = (self.risk.vetoes[-1] if len(self.risk.vetoes) > n_vetoes
                           else "account limit reached")
                    self.log.event("account_veto", strategy=bk.label, wanted=round(own, 2),
                                   account_held=round(total, 2), reason=why)
            elif own < 0 and self.risk.count_order(self.symbol, now_ns, day):
                delta = own
            if delta > 0:
                self._send(bk, +1, now_ns, notional=delta)
            elif delta < 0:
                self._send(bk, -1, now_ns, qty=min(bk.qty, -delta / q.mid))
            else:
                bk.target = None  # nothing allowed or needed this bar

    def _send(self, bk: Book, side: int, now_ns: int, *, notional: float | None = None,
              qty: float | None = None) -> None:
        cid = f"{bk.label}-{now_ns}"
        bk.target = None
        o = self._submit(cid, self.symbol, side, notional=notional, qty=qty)
        if o is None:
            return
        self.ledger.save(o, bk.label, now_ns, notional, qty)
        self.log.event("order", strategy=bk.label, side="buy" if side > 0 else "sell",
                       notional=notional, qty=qty, status=o.status, client_id=cid)
        bk.order, bk.applied, bk.applied_cash = o, 0.0, 0.0
        bk.target = None
        self._poll_orders(now_ns)

    def _submit(self, cid: str, symbol: str, side: int, *, notional: float | None = None,
                qty: float | None = None) -> OrderState | None:
        """Send an order once. If the answer is lost (e.g. a timeout), ask Alpaca whether it
        got the order before trying again, with the same id, so no order is ever doubled."""
        for attempt in range(2):
            try:
                return self.broker.submit(cid, symbol, side, notional=notional, qty=qty)
            except Exception as e:  # noqa: BLE001 - the order may or may not have arrived
                self.log.alert("submit_error", client_id=cid, attempt=attempt, error=repr(e))
            for _ in range(3):
                try:
                    found = self.broker.find(cid)
                except Exception as e:  # noqa: BLE001 - can't tell yet: ask again
                    self.log.alert("lookup_error", client_id=cid, error=repr(e))
                    time.sleep(0.5)
                    continue
                if found is not None:
                    self.log.event("order_found", client_id=cid, status=found.status)
                    return found
                break  # Alpaca never got it: safe to try again
            else:
                return None  # can't tell whether it arrived: don't risk a duplicate
        return None

    def _reconcile(self, now_ns: int) -> None:
        """Match our strategies' books with Alpaca's real positions. Shares no strategy owns
        are sold; shares a strategy thinks it has but Alpaca doesn't are taken off its books
        (counted as sold at the current price). Both raise an alert."""
        self.last_reconcile_ns = now_ns
        if self.fix_order is not None:
            self.fix_order = self.broker.order(self.fix_order)
            if not self.fix_order.done:
                return
            self.ledger.update(self.fix_order)
            self.fix_order = None
        if any(b.order for b in self.books):
            return
        ours = sum(b.qty for b in self.books)
        theirs = self.broker.positions().get(self.symbol, 0.0)
        extra = theirs - ours
        if abs(extra) <= 1e-6:
            return
        if extra > 0:
            self.log.alert("extra_shares", symbol=self.symbol, ours=ours, broker=theirs,
                           action=f"selling {extra:.6f} shares no strategy owns")
            o = self._submit(f"fix-{now_ns}", self.symbol, -1, qty=extra)
            if o is not None:
                self.ledger.save(o, "fix", now_ns, None, extra)
                self.fix_order = None if o.done else o
            return
        missing, price = -extra, self.price
        self.log.alert("missing_shares", symbol=self.symbol, ours=ours, broker=theirs,
                       action=f"taking {missing:.6f} shares off the books at ${price:.2f}")
        for b in sorted(self.books, key=lambda x: -x.qty):
            take = min(b.qty, missing)
            if take <= 0:
                break
            b.qty -= take
            b.cash += take * price if not np.isnan(price) else 0.0
            missing -= take
        self._save_books()

    # ---------- stop ----------
    def stop(self, now_ns: int, why: str, alert: bool = False) -> None:
        """Cancel all orders and sell everything (never hold overnight), then stop."""
        if self.stopped:
            return
        self.stopped = why
        for attempt in range(3):
            try:
                self.broker.cancel_all()
                self.broker.close_all()
                break
            except Exception as e:  # noqa: BLE001 - keep trying to get flat
                self.log.alert("stop_error", attempt=attempt, error=repr(e))
                time.sleep(0.2)
        pnl = sum(b.pnl(self.price) for b in self.books) if self.price == self.price else 0.0
        self.state.closed_pnl += pnl
        books = {}
        for b in self.books:
            day_pnl = b.pnl(self.price) if self.price == self.price else 0.0
            b.closed += day_pnl
            b.peak = max(b.peak, b.start + b.closed)
            b.qty, b.cash = 0.0, 0.0  # all sold: today's result is now in `closed`
            books[b.label] = {"day_pnl": round(day_pnl, 4),
                              "pretend_balance": round(b.start + b.closed, 4),
                              "sitting_out": b.halted}
        self._save_books()
        fields: dict[str, Any] = {"why": why, "day_pnl": round(pnl, 4), "books": books}
        (self.log.alert if alert else self.log.event)("stopped", **fields)


# ---------------------------------------------------------------------------
def make_strategy(s: dict[str, Any], sym: str, dollars: float) -> BarStrategy:
    """One strategy from its config.yaml line."""
    k = s["kind"]
    if k == "coin_flip":
        return CoinFlipDay(sym, s["every"], dollars, s.get("seed", 0))
    if k == "ma_cross":
        return MACross(sym, s["fast"], s["slow"], dollars, "day")
    if k == "momentum":
        return Momentum(sym, s["lookback"], s["threshold"], dollars, "day")
    if k == "orb":
        return OpeningRangeBreakout(sym, s["minutes"], s["stop"], dollars)
    if k == "channel":
        return ChannelBreakout(sym, s["n"], s["exit_n"], dollars)
    if k == "rsi":
        return RSI(sym, s["period"], s["low"], s["exit_at"], dollars)
    if k == "vwap":
        return VWAP(sym, s["wait"], dollars)
    if k == "bollinger":
        return Bollinger(sym, s["n"], s["k"], dollars)
    if k == "gap":
        return Gap(sym, s["mode"], s["min_gap"], dollars)
    if k == "volume_spike":
        return VolumeSpike(sym, s["n"], s["mult"], s["hold"], dollars)
    if k == "ml":
        return MLPredict(sym, s["horizon"], s["enter_p"], s["exit_p"], dollars)
    raise ValueError(f"unknown strategy kind {k}")


def make_books(cfg: dict[str, Any], limits: Limits) -> list[Book]:
    """The strategies to run. Each sizes its trades as if it had its own pretend $50 (up to the
    $20 per-symbol limit); the account-wide limits then decide what is really allowed."""
    sym = cfg["paper"]["symbol"]
    labels = [s["label"] for s in cfg["paper"]["strategies"]]
    if len(set(labels)) != len(labels):
        raise ValueError("every strategy needs its own label")
    return [Book(s["label"], make_strategy(s, sym, limits.max_position))
            for s in cfg["paper"]["strategies"]]


def paper_limits(cfg: dict[str, Any], balance: float) -> tuple[Limits, Limits, float]:
    """(each strategy's limits, the whole account's limits, each strategy's pretend balance).
    The balance is the real Alpaca paper balance, split equally between the strategies.
    Daily loss limits are a share of the balance (5%); everything not listed in config.yaml
    `paper` comes from `risk`. Approved by Jake for paper trading only (2026-12-15)."""
    n = len(cfg["paper"]["strategies"])
    each = balance / n

    def make(over: dict[str, float], bal: float) -> Limits:
        vals = {k: v for k, v in over.items() if k != "daily_loss_frac"}
        return Limits.from_config({**cfg["risk"], **vals,
                                   "daily_loss": over["daily_loss_frac"] * bal})

    return (make(cfg["paper"]["strategy_limits"], each),
            make(cfg["paper"]["account_limits"], balance), each)


def load_state(cfg: dict[str, Any], broker: Broker, data_dir: Path) -> State:
    """Saved state; on the very first run, start from the real paper account balance."""
    path = data_dir / "paper_state.json"
    if path.exists() and "start_equity" in json.loads(path.read_text()):
        return State.load(path, 0.0)
    return State.load(path, broker.equity())


def build(broker: Broker, logs_dir: Path, data_dir: Path, log_name: str = "paper",
          kill_path: Path = ROOT / "KILL",
          power_check: Callable[[], bool] = lambda: False) -> Runner:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    state = load_state(cfg, broker, data_dir)
    each_lim, acct_lim, each = paper_limits(cfg, state.start_equity)
    return Runner(make_books(cfg, each_lim), broker, each_lim, Log(logs_dir, log_name), state,
                  Ledger(data_dir / "paper.sqlite"), cfg["paper"]["symbol"], kill_path,
                  account_limits=acct_lim, book_start=each, power_check=power_check)


def dry_run(day: str, out_dir: Path) -> Runner:
    """Replay a saved day through the runner with the pretend broker, 1 fake second a tick."""
    from trading_bot.backtest.run_baselines import setup
    from trading_bot.data.bars import load_bars

    costs, _, _, cfg = setup()
    sym = cfg["paper"]["symbol"]
    d = date.fromisoformat(day)
    df = load_bars("1Min", sym)
    bars = [Bar(int(r[0].timestamp() * 1e9), r[1], r[2], r[3], r[4], r[5])
            for r in df.select("ts", "open", "high", "low", "close", "volume").iter_rows()
            if (d - timedelta(days=7)) <= r[0].astimezone(NY).date() <= d]
    fb = FakeBroker({sym: bars}, costs)
    r = build(fb, out_dir, out_dir, "paper_dryrun", kill_path=out_dir / "KILL")
    start = int(datetime(d.year, d.month, d.day, 9, 25, tzinfo=NY).timestamp() * 1e9)
    fb.now_ns = start
    r.preflight(start)
    t = start
    while r.tick(t):
        t += 1_000_000_000
        fb.now_ns = t
    return r


def problems(broker: Broker, state: State, kill_path: Path) -> list[str]:
    """Reasons the bot must not start (empty list = OK to start)."""
    out = []
    try:
        broker.check_paper()
    except Exception as e:  # noqa: BLE001 - any failure here means do not start
        return [f"paper account check failed: {e!r}"]
    if kill_path.exists():
        out.append("KILL file present")
    if state.halted:
        out.append(f"halted by a risk limit ({state.halted}); needs --clear-halt by Jake")
    if state.start_equity + state.closed_pnl <= state.peak * 0.85:
        out.append("15% drop from peak reached: stopped for good")
    return out


def full_day(broker: Broker, day: str) -> str | None:
    """None if `day` is a normal 9:30-4:00 trading day, else why the bot sits it out."""
    hours = broker.session(day)
    if hours is None:
        return f"market closed on {day}"
    if hours != ("09:30", "16:00"):
        return f"short trading day on {day} ({hours[0]}-{hours[1]}): skipped to stay safe"
    return None


def single_instance(path: Path) -> IO[str] | None:
    """Hold a lock so only one runner trades at a time. None if another one already runs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    f = path.open("w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    return f


def next_start(now: datetime) -> datetime:
    """The next weekday 9:00 AM New York at or after `now`."""
    t = now.astimezone(NY).replace(hour=9, minute=0, second=0, microsecond=0)
    if t < now:
        t += timedelta(days=1)
    while t.weekday() >= 5:
        t += timedelta(days=1)
    return t


LOCK = ROOT / "data" / "paper_runner.lock"


def run_live(lock: IO[str] | None = None) -> None:
    lock = lock or single_instance(LOCK)
    if lock is None:
        print(f"{datetime.now(NY):%Y-%m-%d %H:%M} Another paper runner is already running; "
              "this one does nothing.", flush=True)
        return
    broker = AlpacaPaperBroker(ROOT)
    r = build(broker, ROOT / "logs", ROOT / "data", power_check=on_battery)
    now = time.time_ns()
    if ny_minute(now) >= MUST_BE_FLAT_MIN or datetime.now(NY).weekday() >= 5:
        sys.exit("The stock market is closed now. Start this on a weekday before 9:30 AM.")
    r.preflight(now)
    print(f"Running {[b.label for b in r.books]} on the PAPER account. Waiting for 9:30 AM. "
          "Stop: Ctrl+C, or the kill switch.", flush=True)
    try:
        while r.tick(time.time_ns()):
            time.sleep(1 - (time.time() % 1))
    except KeyboardInterrupt:
        r.stop(time.time_ns(), "stopped by hand (Ctrl+C)")
    print(f"Stopped: {r.stopped}", flush=True)
    lock.close()


def auto(tries: int = 20, wait_s: float = 15.0) -> None:
    """Weekday start: same checks as --check, then run, or explain why not."""
    stamp = f"{datetime.now(NY):%Y-%m-%d %H:%M}"
    lock = single_instance(LOCK)
    if lock is None:
        print(f"{stamp} Another paper runner is already running; this one does nothing.",
              flush=True)
        return
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    for attempt in range(tries):  # just after waking, the internet may not be back yet
        try:
            broker = AlpacaPaperBroker(ROOT)
            why = full_day(broker, datetime.now(NY).date().isoformat())
            bad = [] if why else problems(broker, load_state(cfg, broker, ROOT / "data"),
                                           ROOT / "KILL")
            if not any("check failed" in b for b in bad):
                break
        except Exception as e:  # noqa: BLE001 - network not up yet: wait and retry
            bad, why = [f"could not reach Alpaca: {e!r}"], None
        print(f"{datetime.now(NY):%H:%M:%S} try {attempt + 1}: {bad[0]}; retrying", flush=True)
        time.sleep(wait_s)
    if why:
        print(f"{stamp} Not trading today: {why}.", flush=True)
        return
    if bad:
        Log(ROOT / "logs", "paper").alert("auto_start_refused", problems=bad)
        print(f"{stamp} NOT STARTED: " + "; ".join(bad), flush=True)
        sys.exit(1)
    print(f"{stamp} Check passed (paper account, no KILL file, no halt). Starting.",
          flush=True)
    run_live(lock)


def main() -> None:
    ap = argparse.ArgumentParser(description="Paper-trading runner (fake money, day trades only)")
    ap.add_argument("--dry-run", metavar="YYYY-MM-DD",
                    help="replay a saved day with a pretend broker; no orders are sent")
    ap.add_argument("--check", action="store_true",
                    help="read-only check of the paper account and price data; places no orders")
    ap.add_argument("--auto", action="store_true",
                    help="weekday start: run the check, then trade only if it passes")
    ap.add_argument("--wait", action="store_true",
                    help="wait until the next weekday 9:00 AM New York, then --auto")
    ap.add_argument("--clear-halt", action="store_true",
                    help="Jake only: allow starts again after a risk halt")
    a = ap.parse_args()
    if a.clear_halt:
        cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
        st = State.load(ROOT / "data" / "paper_state.json", 0.0)
        print(f"Cleared account halt: {st.halted}")
        st.halted = None
        for label, saved in st.books.items():
            if saved.get("halted"):
                print(f"Cleared {label}: {saved['halted']}")
                saved["halted"] = None
        st.save()
        return
    if a.wait:
        when = next_start(datetime.now(NY))
        print(f"{datetime.now(NY):%Y-%m-%d %H:%M} Waiting until {when:%A %Y-%m-%d %H:%M} "
              "New York time.", flush=True)
        while datetime.now(NY) < when:
            time.sleep(min(60.0, max(0.5, (when - datetime.now(NY)).total_seconds())))
        auto()
        return
    if a.auto:
        auto()
        return
    if a.check:
        b = AlpacaPaperBroker(ROOT)
        now = time.time_ns()
        print("Account:", b.check_paper())
        print("Positions:", b.positions() or "none",
              "(at start, shares no strategy owns are sold)")
        bars = b.bars("SPY", now - 5 * 24 * 3600 * 10**9, now)
        print(f"SPY 1-minute bars, last 5 days: {len(bars)}")
        q = b.quote("SPY")
        print(f"SPY quote: bid {q.bid} ask {q.ask}, {(time.time_ns() - q.ts_ns) / 1e6:,.0f} ms old "
              "(must be under 500 ms during market hours to trade)")
        print("KILL file:", "PRESENT - delete it to allow a start" if (ROOT / "KILL").exists()
              else "none (good)")
        cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
        st = load_state(cfg, b, ROOT / "data")
        acct = paper_limits(cfg, st.start_equity)[1]
        print(f"Bot balance: ${st.start_equity + st.closed_pnl:,.2f} (started at "
              f"${st.start_equity:,.2f}); limits: ${acct.max_order:,.0f} per order, "
              f"${paper_limits(cfg, st.start_equity)[0].max_position:,.0f} per strategy, "
              f"${acct.max_gross:,.0f} in total, daily loss ${acct.daily_loss:,.0f}")
        bad = problems(b, st, ROOT / "KILL")
        sitting = [k for k, v in st.books.items() if v.get("halted")]
        print("Strategies sitting out after their own halt:", ", ".join(sitting) or "none")
        print("Result:", "PASS" if not bad else "FAIL - " + "; ".join(bad))
        if bad:
            sys.exit(1)
        return
    if a.dry_run:
        out = ROOT / "logs" / "dryrun"
        for f in ("paper_dryrun.jsonl", "paper.sqlite", "paper_state.json"):
            (out / f).unlink(missing_ok=True)
        r = dry_run(a.dry_run, out)
        print(f"Dry run {a.dry_run}: stopped ({r.stopped}). Log: {out / 'paper_dryrun.jsonl'}")
        return
    run_live()


if __name__ == "__main__":
    main()
