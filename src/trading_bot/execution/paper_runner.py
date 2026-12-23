"""Live paper-trading runner: several DAY strategies at once on the Alpaca PAPER account
(fake money), with the same strategy code and the same risk limits as the simulator.

Start (Monday, before 9:30 AM New York):   uv run python -m trading_bot.execution.paper_runner
Read-only check (no orders):               uv run python -m trading_bot.execution.paper_runner --check
Automatic weekday start (used by the 9:00 AM schedule): ... paper_runner --auto
Wait for the next weekday 9:00 AM, then --auto:          ... paper_runner --wait
Allow starts again after a risk halt (Jake only):       ... paper_runner --clear-halt
Daily ranking table for a day:                          ... paper_runner --report 2026-12-17
Dry run on a saved day (pretend broker):   uv run python -m trading_bot.execution.paper_runner --dry-run 2026-12-11
Emergency stop:                            uv run python -m trading_bot.ops.killswitch

What it does every second:
- KILL file present -> cancel all orders, sell everything, stop (within 2 seconds).
- picks up newly finished 1-minute bars (9:30-4 only) and shows them to each strategy;
- every strategy has its own label in the logs and its own pretend balance;
- turns each strategy's target into orders, through the risk manager. Paper only, approved by
  Jake 2026-12-17: the bot's balance is the real Alpaca paper balance (about $100,000), split
  equally between all strategies (config.yaml `paper`). Each strategy may use its whole slice;
  daily loss 5% of its slice, 15% drop from its peak -> that strategy alone closes and sits out
  until Jake runs --clear-halt. Whole account: up to the whole balance, one slice per order,
  daily loss 5% of the balance, 15% drop from peak; 1 order/second, 1,000/day, no orders on
  quotes older than 500 ms; buying stops when only (strategies + 5) daily orders are left.
  Orders are whole shares. Short versions sell first and buy back. Many stocks (news strategy)
  and SPY 0DTE options (at most the daily loss limit spent per day). At most one open order per
  stock, and never a single order that flips from owning to owing shares (Alpaca refuses both);
- at 4:05 PM it prints and saves the daily ranking (reports/daily/<day>.md);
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
from trading_bot.execution.broker import (
    AlpacaPaperBroker,
    Bar,
    Broker,
    FakeBroker,
    OrderState,
    is_option,
    multiplier,
)
from trading_bot.execution.daily_report import record_day
from trading_bot.execution.daily_report import save as save_ranking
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
from trading_bot.strategy.news import NewsFollow
from trading_bot.strategy.options_orb import OptionsORB
from trading_bot.strategy.orb import OpeningRangeBreakout
from trading_bot.strategy.rsi import RSI
from trading_bot.strategy.short import Short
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
    """One strategy's own share of the account, built from its own fills. It holds one thing
    at a time: shares of one stock (more than 0 = owned, less than 0 = sold short) or option
    contracts. Its pretend balance and limits are its own, even when another strategy trades
    the same stock."""

    label: str
    strategy: BarStrategy
    qty: float = 0.0  # shares (or option contracts): + owned, - sold short
    cash: float = 0.0  # money in (+) / out (-) from this strategy's fills today
    order: OrderState | None = None
    applied: float = 0.0  # filled qty of `order` already counted
    applied_cash: float = 0.0
    target: float | None = None  # this bar's target in dollars (None = leave alone; - = short)
    start: float = 50.0  # this strategy's own pretend balance
    closed: float = 0.0  # its profit on earlier days
    peak: float = 50.0
    halted: str | None = None  # its own risk halt: sells and sits out until cleared
    risk: RiskManager = field(default_factory=lambda: RiskManager(Limits()))
    key: str = ""  # what the strategy calls it: a stock, or SPY:CALL / SPY:PUT for options
    sym: str = ""  # what is really traded: the stock, or the option contract
    spent: float = 0.0  # option money paid today (capped by its daily loss limit)

    def value(self, price: float) -> float:
        """Dollar value of what it holds (- for a short). `price` is per share or contract."""
        return self.qty * price if self.qty else 0.0

    def equity(self, price: float) -> float:
        return self.start + self.closed + self.cash + self.value(price)

    def pnl(self, price: float) -> float:
        return self.cash + self.value(price)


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
    symbol: str = "SPY"  # the market clock: each new SPY minute bar drives every strategy
    kill_path: Path = ROOT / "KILL"
    risk: RiskManager = field(init=False)
    all_bars: dict[str, list[Bar]] = field(default_factory=dict)
    prices: dict[str, float] = field(default_factory=dict)  # per share, or per option contract
    news_items: list[tuple[int, tuple[str, ...]]] = field(default_factory=list)
    last_poll_ns: int = 0
    last_news_ns: int = 0
    last_reconcile_ns: int = 0
    last_status_min: int = -1
    stopped: str | None = None
    account_limits: Limits | None = None  # None: same as `limits`
    book_start: float = 50.0  # each strategy's own pretend balance
    power_check: Callable[[], bool] = lambda: False  # live runs use on_battery
    last_tick_ns: int = 0
    last_power_ns: int = 0
    battery: bool = False
    unsafe_until_ns: int = 0  # safety sell in force until then: no buying, sell everything
    fixes: dict[str, OrderState] = field(default_factory=dict)  # orders for shares no one owns
    day: str = ""  # the trading day these holdings belong to
    results_path: Path | None = None  # where each day's result per strategy is added
    handoff_min: int | None = None  # cloud shift 1: hand over to shift 2 at this minute

    def __post_init__(self) -> None:
        # account-wide limits on top of each strategy's own; a halt lasts until Jake clears it
        self.risk = RiskManager(self.account_limits or self.limits)
        self.stocks = sorted({self.symbol} | {s for b in self.books for s in b.strategy.symbols})
        self.news_syms = sorted({s for b in self.books if getattr(b.strategy, "uses_news", False)
                                 for s in b.strategy.symbols})
        for b in self.books:  # each strategy's own pretend balance, carried over from earlier days
            saved = self.state.books.get(b.label, {})
            b.risk = RiskManager(self.limits)
            b.start = self.book_start
            b.closed = saved.get("closed_pnl", 0.0)
            b.peak = saved.get("peak", b.start)
            if abs(saved.get("start", 0.0) - b.start) > 0.01:  # slices resized: new high mark
                b.peak = b.start + b.closed
            b.halted = saved.get("halted")

    @property
    def bars(self) -> list[Bar]:
        return self.all_bars.setdefault(self.symbol, [])

    @property
    def price(self) -> float:
        return self.px(self.symbol)

    def px(self, sym: str) -> float:
        return self.prices.get(sym, float("nan"))

    def _pnl(self, b: Book) -> float:
        p = self.px(b.sym)
        return b.cash if b.qty and np.isnan(p) else b.pnl(p)

    def _value(self, b: Book) -> float:
        p = self.px(b.sym)
        return 0.0 if np.isnan(p) else b.value(p)

    def _save_books(self) -> None:
        for b in self.books:
            self.state.books[b.label] = {"start": b.start, "closed_pnl": b.closed,
                                         "peak": b.peak, "halted": b.halted,
                                         "day": self.day, "qty": b.qty,
                                         "cash": b.cash, "key": b.key, "sym": b.sym,
                                         "spent": b.spent}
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
                b.key, b.sym, b.spent = saved.get("key", ""), saved.get("sym", ""), saved.get(
                    "spent", 0.0)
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
        self._option_prices()
        self._reconcile(now_ns)  # sells any shares no strategy owns, e.g. left from yesterday

    def warmup(self, now_ns: int) -> None:
        """Show the strategies the last few days of bars, exactly as in the simulator."""
        got = self.broker.bars_many(self.stocks, now_ns - 5 * 24 * 3600 * 10**9, now_ns)
        self.all_bars = {s: [b for b in got.get(s, []) if regular(b) and b.start_ns + MIN_NS
                             <= now_ns] for s in self.stocks}
        if self.news_syms:
            self.news_items = self.broker.news(self.news_syms, now_ns - 12 * 3600 * 10**9, now_ns)
            self.last_news_ns = now_ns
        h = self._history()
        for b in self.bars:
            self._reveal(h, b.start_ns + MIN_NS)
            for bk in self.books:
                h._pos = {}
                bk.strategy.on_bar(h)
        for s, lst in self.all_bars.items():
            if lst:
                self.prices[s] = lst[-1].close
        self.log.event("warmup", bars={s: len(v) for s, v in self.all_bars.items()},
                       news=len(self.news_items))

    def _history(self) -> History:
        """All finished bars of every watched stock (revealed only up to `_reveal`'s time)."""
        sb = {}
        for s in self.stocks:
            lst = self.all_bars.get(s, [])
            sb[s] = SymbolBars(
                start_ns=np.array([b.start_ns for b in lst], dtype=np.int64),
                end_ns=np.array([b.start_ns + MIN_NS for b in lst], dtype=np.int64),
                cols={f: np.array([getattr(b, f) for b in lst], dtype=np.float64)
                      for f in ("open", "high", "low", "close", "volume")})
        h = History(sb)
        h._news = self.news_items
        return h

    @staticmethod
    def _reveal(h: History, now_ns: int) -> None:
        for s, sb in h._bars.items():
            h._reveal(s, int(np.searchsorted(sb.end_ns, now_ns, side="right")), now_ns)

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
            if self.handoff_min is not None and m >= self.handoff_min:
                if not any(b.order for b in self.books) and not self.fixes:
                    self.handoff(now_ns)
                    return False
                return True  # no new orders; wait for the open ones to finish
            if m >= FORCE_SELL_MIN:
                for bk in self.books:
                    if bk.qty:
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
                               books={b.label: {"sym": b.sym, "qty": b.qty,
                                                "pnl": round(self._pnl(b), 4),
                                                "pretend_balance": round(
                                                    b.start + b.closed + self._pnl(b), 4)}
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
                               holding={b.label: b.qty for b in self.books if b.qty})
            self.unsafe_until_ns = now_ns + CALM_NS
        elif self.unsafe_until_ns and now_ns >= self.unsafe_until_ns:
            self.unsafe_until_ns = 0
            self.log.event("safety_over", note="5 calm minutes: buying allowed again")
        if self.unsafe_until_ns:
            for b in self.books:
                b.target = 0.0 if b.qty else None

    def _strategy_limits(self, day: str) -> None:
        """Each strategy's own limits: daily loss 5% of its share, 15% drop from its own peak."""
        changed = False
        for b in self.books:
            if b.halted:
                continue
            eq = b.start + b.closed + self._pnl(b)
            if eq > b.peak:
                b.peak, changed = eq, True
            why = b.risk.on_equity(eq, day)
            if not why and eq <= b.peak * (1 - self.limits.max_drawdown_frac):
                why = f"15% drop: ${eq:.2f} vs peak ${b.peak:.2f}"
            if why:
                b.halted, changed = f"{day}: {why}", True
                self.log.alert("strategy_halt", strategy=b.label, why=why, equity=round(eq, 4))
                if b.qty:
                    b.target = 0.0
        if changed:
            self._save_books()

    def _poll_bars(self, now_ns: int) -> None:
        self.last_poll_ns = now_ns
        since = (self.bars[-1].start_ns - 5 * MIN_NS if self.bars
                 else now_ns - 24 * 3600 * 10**9)
        got = self.broker.bars_many(self.stocks, since, now_ns)
        new_clock: list[Bar] = []
        for s in self.stocks:
            have = self.all_bars.setdefault(s, [])
            last = have[-1].start_ns if have else -1
            for b in sorted(got.get(s, []), key=lambda x: x.start_ns):
                if regular(b) and b.start_ns + MIN_NS + BAR_DELAY_NS <= now_ns and b.start_ns > last:
                    have.append(b)
                    last = b.start_ns
                    self.prices[s] = b.close
                    if s == self.symbol:
                        new_clock.append(b)
        self._option_prices()
        if self.news_syms and now_ns - self.last_news_ns >= MIN_NS:
            since_news = self.news_items[-1][0] + 1 if self.news_items else now_ns - 12 * 3600 * 10**9
            got_news = self.broker.news(self.news_syms, since_news, now_ns)
            known = set(self.news_items)
            self.news_items.extend(n for n in got_news if n not in known)
            self.last_news_ns = now_ns
        if not new_clock:
            return
        h = self._history()
        for b in new_clock:
            self._reveal(h, b.start_ns + MIN_NS)
            for bk in self.books:
                h._pos = {bk.key: self._value(bk)} if bk.qty else {}
                self._set_target(bk, bk.strategy.on_bar(h))
                self.log.event("decision", strategy=bk.label, bar_start_ns=b.start_ns,
                               bar=[b.open, b.high, b.low, b.close, b.volume],
                               key=bk.key, held=bk.qty, target=bk.target)

    def _option_prices(self) -> None:
        for s in {b.sym for b in self.books if b.qty and is_option(b.sym)}:
            q = self.broker.quote(s)
            self.prices[s] = q.mid * multiplier(s)

    def _set_target(self, bk: Book, tgt: dict[str, float]) -> None:
        """A strategy holds one thing at a time: while it holds (or is trading) something,
        only its target for that counts; when it holds nothing, its first non-zero target."""
        if bk.qty or bk.order is not None:
            bk.target = tgt.get(bk.key)
        else:
            pick = next(((k, v) for k, v in tgt.items() if v), None)
            bk.target = None
            if pick:
                bk.key, bk.target = pick
                if ":" not in bk.key:
                    bk.sym = bk.key
        if bk.halted:  # sitting out: only selling (or buying back a short) is allowed
            bk.target = 0.0 if bk.qty else None

    def _poll_orders(self, now_ns: int) -> None:
        for bk in self.books:
            if bk.order is None:
                continue
            o = self.broker.order(bk.order)
            mult = multiplier(o.symbol)
            new_qty = o.filled_qty - bk.applied
            new_cash = o.filled_qty * o.avg_price * mult - bk.applied_cash
            if new_qty > 1e-12:
                bk.qty += o.side * new_qty
                bk.cash -= o.side * new_cash
                bk.applied, bk.applied_cash = o.filled_qty, o.filled_qty * o.avg_price * mult
                if abs(bk.qty) < 1e-9:
                    bk.qty = 0.0
                self.prices.setdefault(o.symbol, o.avg_price * mult)
                self.log.event("fill", strategy=bk.label, symbol=o.symbol,
                               qty=o.side * new_qty, price=o.avg_price, held=bk.qty,
                               status=o.status,
                               pretend_balance=round(bk.start + bk.closed + self._pnl(bk), 4))
                self._save_books()  # a restart today picks these holdings up again
            if o.done:
                self.ledger.update(o)
                if o.status != "filled":
                    self.log.alert("order_" + o.status, strategy=bk.label, client_id=o.client_id)
                bk.order = None
            else:
                bk.order = o

    def _equity(self) -> float:
        today = sum(self._pnl(b) for b in self.books)
        eq = self.state.start_equity + self.state.closed_pnl + today
        if eq > self.state.peak:
            self.state.peak = eq
            self.state.save()
        return eq

    def _gross(self) -> float:
        return sum(abs(self._value(b)) for b in self.books)

    def _busy(self, sym: str) -> bool:
        """Alpaca refuses a sell while a buy of the same stock is open (and the other way
        round), so the bot keeps at most one open order per stock or contract."""
        return sym in self.fixes or any(b.order is not None and b.order.symbol == sym
                                        for b in self.books)

    def _to_zero(self, sym: str, side: int, n: float) -> float:
        """Alpaca can't go from owning shares to owing them (or back) in one order: stop at
        zero first; the rest goes in a later order."""
        net = sum(b.qty for b in self.books if b.sym == sym)
        if side < 0 < net < n or side > 0 > net > -n:
            return abs(net)
        return n

    def _veto(self, bk: Book, reason: str, **kw: Any) -> None:
        self.log.event("account_veto", strategy=bk.label, reason=reason, **kw)
        bk.target = None

    def _place_orders(self, now_ns: int, day: str) -> None:
        for bk in self.books:
            if bk.target is None or bk.order is not None:
                continue
            want = bk.target
            if not bk.qty and not want:
                bk.target = None
                continue
            if not bk.qty and ":" in bk.key:
                self._open_option(bk, now_ns, day)
                continue
            sym = bk.sym
            if self._busy(sym):
                continue
            closing = bool(bk.qty) and (not want or want * bk.qty < 0)
            q = self.broker.quote(sym if not is_option(sym) else bk.key.split(":")[0])
            if self.risk.stale(q.ts_ns, now_ns) and not (closing and self.unsafe_until_ns):
                self.log.event("veto", strategy=bk.label, reason="stale quote",
                               age_ms=(now_ns - q.ts_ns) / 1e6)
                continue
            if closing:  # sell everything it owns, or buy back everything it owes
                side = -1 if bk.qty > 0 else 1
                if self.risk.count_order(sym, now_ns, day):
                    self._send(bk, side, now_ns, self._to_zero(sym, side, abs(bk.qty)))
                continue
            p = self.px(sym)
            if np.isnan(p):
                p = q.mid * multiplier(sym)
            d = 1 if want > 0 else -1
            cur = abs(bk.qty) * p
            own = bk.risk.size_order(sym, abs(want), cur, {sym: cur}, now_ns, day, count=False)
            if own > 0:
                if self.risk.orders_left(day) <= len(self.books) + EXIT_SPARE:
                    self._veto(bk, "saving the last daily orders for selling", wanted=round(own, 2))
                    continue
                if d < 0 and not bk.qty and not self.broker.shortable(sym):
                    self._veto(bk, f"{sym} can't be sold short today")
                    continue
                gross = self._gross()
                n_vetoes = len(self.risk.vetoes)
                delta = self.risk.size_order(sym, gross + own, gross, {sym: gross}, now_ns, day,
                                             count=False)
                if delta <= 0:
                    why = (self.risk.vetoes[-1] if len(self.risk.vetoes) > n_vetoes
                           else "account limit reached")
                    self._veto(bk, why, wanted=round(own, 2), account_held=round(gross, 2))
                    continue
                n, side = float(int(delta // p)), d
            elif own < 0:
                n, side = float(min(abs(bk.qty), round(-own / p))), -d
            else:
                bk.target = None
                continue
            if n < 1:  # less than one whole share: nothing to do
                bk.target = None
                continue
            if self.risk.count_order(sym, now_ns, day):
                self._send(bk, side, now_ns, self._to_zero(sym, side, n))

    def _open_option(self, bk: Book, now_ns: int, day: str) -> None:
        """Buy today's calls or puts. Strict loss cap: all the option money it spends in a day
        stays within its daily loss limit, so the most it can lose is that limit."""
        under, right = bk.key.split(":")
        budget = min(bk.target or 0.0, bk.risk.limits.daily_loss - bk.spent)
        if budget < 1:
            self._veto(bk, "today's option money is used up", spent=round(bk.spent, 2))
            return
        q = self.broker.quote(under)
        if self.risk.stale(q.ts_ns, now_ns):
            self.log.event("veto", strategy=bk.label, reason="stale quote",
                           age_ms=(now_ns - q.ts_ns) / 1e6)
            return
        c = self.broker.option_contract(under, right.lower(), day, budget)
        if c is None:
            self._veto(bk, f"no {right.lower()} for today within ${budget:.0f}")
            return
        sym, ask = c
        if self._busy(sym):
            return
        each = ask * multiplier(sym)
        n = int(budget // each)
        gross = self._gross()
        delta = self.risk.size_order(sym, gross + n * each, gross, {sym: gross}, now_ns, day,
                                     count=False)
        n = min(n, int(delta // each)) if delta > 0 else 0
        if n < 1:
            self._veto(bk, "account limit reached", wanted=round(budget, 2))
            return
        if not self.risk.count_order(sym, now_ns, day):
            return
        bk.sym, bk.spent = sym, bk.spent + n * each
        self.prices[sym] = each
        self._send(bk, 1, now_ns, float(n))

    def _send(self, bk: Book, side: int, now_ns: int, qty: float) -> None:
        cid = f"{bk.label}-{now_ns}"
        bk.target = None
        o = self._submit(cid, bk.sym, side, qty=qty)
        if o is None:
            return
        self.ledger.save(o, bk.label, now_ns, None, qty)
        self.log.event("order", strategy=bk.label, symbol=bk.sym,
                       side="buy" if side > 0 else "sell", qty=qty, status=o.status,
                       client_id=cid)
        bk.order, bk.applied, bk.applied_cash = o, 0.0, 0.0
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
        """Match the strategies' books with Alpaca's real positions, stock by stock. Shares no
        strategy owns (or owes) are closed; shares a strategy thinks it has but Alpaca doesn't
        are taken off its books (counted as closed at the current price). Both raise an alert."""
        self.last_reconcile_ns = now_ns
        for sym, fo in list(self.fixes.items()):
            fo = self.broker.order(fo)
            if fo.done:
                self.ledger.update(fo)
                del self.fixes[sym]
            else:
                self.fixes[sym] = fo
        theirs = self.broker.positions()
        ours: dict[str, float] = {}
        for b in self.books:
            if b.qty:
                ours[b.sym] = ours.get(b.sym, 0.0) + b.qty
        changed = False
        for sym in sorted(set(theirs) | set(ours)):
            if self._busy(sym):
                continue
            o_, t_ = ours.get(sym, 0.0), theirs.get(sym, 0.0)
            if abs(o_ - t_) <= 1e-6:
                continue
            if o_ * t_ >= 0 and abs(t_) > abs(o_):  # Alpaca holds more than the books
                extra = t_ - o_
                side = -1 if extra > 0 else 1
                self.log.alert("extra_shares", symbol=sym, ours=o_, broker=t_,
                               action=f"closing {abs(extra):.6f} that no strategy owns")
                o = self._submit(f"fix-{now_ns}-{sym}", sym, side, qty=abs(extra))
                if o is not None:
                    self.ledger.save(o, "fix", now_ns, None, abs(extra))
                    if not o.done:
                        self.fixes[sym] = o
                continue
            gone = o_ - (t_ if o_ * t_ > 0 else 0.0)  # books have more than Alpaca
            p = self.px(sym)
            self.log.alert("missing_shares", symbol=sym, ours=o_, broker=t_,
                           action=f"taking {gone:.6f} off the books at ${p:.2f}")
            for b in sorted((b for b in self.books if b.sym == sym and b.qty * gone > 0),
                            key=lambda x: -abs(x.qty)):
                take = gone if abs(gone) < abs(b.qty) else b.qty
                b.qty -= take
                b.cash += take * p if not np.isnan(p) else 0.0
                gone -= take
                if abs(gone) < 1e-12:
                    break
            changed = True
        if changed:
            self._save_books()

    # ---------- stop ----------
    def handoff(self, now_ns: int) -> None:
        """End this shift WITHOUT selling: the next shift reads the saved books and Alpaca's
        real positions and carries on. (Cloud shift 1 -> shift 2 at 12:45 PM.)"""
        self.stopped = "handoff to the next shift"
        self._save_books()
        self.log.event("handoff", books={b.label: {"sym": b.sym, "qty": b.qty,
                                                   "cash": round(b.cash, 4)}
                                         for b in self.books if b.qty or b.cash})

    def stop(self, now_ns: int, why: str, alert: bool = False) -> None:
        """Cancel all orders and close everything (never hold overnight), then stop."""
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
        pnl = sum(self._pnl(b) for b in self.books)
        self.state.closed_pnl += pnl
        books = {}
        rows = []
        for b in self.books:
            day_pnl = self._pnl(b)
            b.closed += day_pnl
            b.peak = max(b.peak, b.start + b.closed)
            b.qty, b.cash, b.spent = 0.0, 0.0, 0.0  # all closed: today's result is in `closed`
            books[b.label] = {"day_pnl": round(day_pnl, 4),
                              "pretend_balance": round(b.start + b.closed, 4),
                              "sitting_out": b.halted}
            rows.append((b.label, b.start + b.closed - day_pnl, day_pnl))
        self._save_books()
        if self.results_path is not None and self.day:
            record_day(self.results_path, self.day, rows)
        fields: dict[str, Any] = {"why": why, "day_pnl": round(pnl, 4), "books": books}
        (self.log.alert if alert else self.log.event)("stopped", **fields)


# ---------------------------------------------------------------------------
def make_strategy(s: dict[str, Any], sym: str, dollars: float) -> BarStrategy:
    """One strategy from its config.yaml line. `short: true` makes the sell-first version."""
    base = _make(s, sym, dollars)
    return Short(base) if s.get("short") else base


def _make(s: dict[str, Any], sym: str, dollars: float) -> BarStrategy:
    k = s["kind"]
    if k == "news":
        return NewsFollow(tuple(s["stocks"]), s["wait"], s["move"], s["hold"], dollars)
    if k == "options_orb":
        return OptionsORB(sym, s["minutes"], dollars)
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
    """The strategies to run. Each trades its own `symbol` (default: `paper.symbol`) and sizes
    its trades to its own slice of the balance; the account-wide limits then decide what is
    really allowed."""
    sym = cfg["paper"]["symbol"]
    labels = [s["label"] for s in cfg["paper"]["strategies"]]
    if len(set(labels)) != len(labels):
        raise ValueError("every strategy needs its own label")
    return [Book(s["label"], make_strategy(s, s.get("symbol", sym), limits.max_position))
            for s in cfg["paper"]["strategies"]]


def paper_limits(cfg: dict[str, Any], balance: float) -> tuple[Limits, Limits, float]:
    """(each strategy's limits, the whole account's limits, each strategy's pretend balance).
    The balance is the real Alpaca paper balance, split equally between the strategies.
    Daily loss limits are a share of the balance (5%); everything not listed in config.yaml
    `paper` comes from `risk`. In config.yaml, "slice" means one strategy's share and
    "balance" the whole balance. Approved by Jake for paper trading only (2026-12-17)."""
    n = len(cfg["paper"]["strategies"])
    each = balance / n
    words = {"slice": each, "balance": balance}

    def make(over: dict[str, Any], bal: float) -> Limits:
        vals = {k: words.get(v, v) if isinstance(v, str) else v for k, v in over.items()
                if k != "daily_loss_frac"}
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
          power_check: Callable[[], bool] = lambda: False,
          results_path: Path | None = None) -> Runner:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    state = load_state(cfg, broker, data_dir)
    each_lim, acct_lim, each = paper_limits(cfg, state.start_equity)
    return Runner(make_books(cfg, each_lim), broker, each_lim, Log(logs_dir, log_name), state,
                  Ledger(data_dir / "paper.sqlite"), cfg["paper"]["symbol"], kill_path,
                  account_limits=acct_lim, book_start=each, power_check=power_check,
                  results_path=results_path)


def dry_run(day: str, out_dir: Path, download: bool = False) -> Runner:
    """Replay a past day through the runner with the pretend broker, 1 fake second a tick.
    Prices: the saved SPY bars, or (download=True) that day's bars and news from Alpaca."""
    from trading_bot.backtest.run_baselines import setup

    costs, _, _, cfg = setup()
    sym = cfg["paper"]["symbol"]
    d = date.fromisoformat(day)
    stocks = {x for s in cfg["paper"]["strategies"] for x in s.get("stocks", [])}
    news: list[tuple[int, tuple[str, ...]]] = []
    if download:
        real = AlpacaPaperBroker(ROOT)
        end = int(datetime(d.year, d.month, d.day, 16, 1, tzinfo=NY).timestamp() * 1e9)
        got = real.bars_many(sorted(stocks | {sym}), end - 7 * 24 * 3600 * 10**9, end)
        all_bars = {s: got.get(s, []) for s in stocks | {sym}}
        news = real.news(sorted(stocks), end - 7 * 3600 * 10**9, end) if stocks else []
    else:
        from trading_bot.data.bars import load_bars

        df = load_bars("1Min", sym)
        bars = [Bar(int(r[0].timestamp() * 1e9), r[1], r[2], r[3], r[4], r[5])
                for r in df.select("ts", "open", "high", "low", "close", "volume").iter_rows()
                if (d - timedelta(days=7)) <= r[0].astimezone(NY).date() <= d]
        all_bars = {sym: bars, **{x: [] for x in stocks - {sym}}}  # only SPY is saved
    fb = FakeBroker(all_bars, costs, news_items=news)
    r = build(fb, out_dir, out_dir, "paper_dryrun", kill_path=out_dir / "KILL",
              results_path=out_dir / "results.csv")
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


def run_live(lock: IO[str] | None = None, until: int | None = None) -> None:
    lock = lock or single_instance(LOCK)
    if lock is None:
        print(f"{datetime.now(NY):%Y-%m-%d %H:%M} Another paper runner is already running; "
              "this one does nothing.", flush=True)
        return
    broker = AlpacaPaperBroker(ROOT)
    r = build(broker, ROOT / "logs", ROOT / "data", power_check=on_battery,
              results_path=RESULTS)
    r.handoff_min = until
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
        return
    print(f"Stopped: {r.stopped}", flush=True)
    lock.close()
    if r.stopped and r.stopped.startswith("handoff"):
        return
    when = datetime.now(NY).replace(hour=16, minute=5, second=0, microsecond=0)
    while datetime.now(NY) < when:  # the ranking uses SPY's 4:00 PM close
        time.sleep(min(30.0, max(0.5, (when - datetime.now(NY)).total_seconds())))
    print(daily_ranking(broker, ny_day(time.time_ns())), flush=True)


RESULTS = ROOT / "reports" / "daily" / "results.csv"


def spy_moves(broker: Broker, day: str) -> tuple[float | None, float | None]:
    """SPY's % change on `day` (close vs the day before's close) and since last week's close."""
    d = date.fromisoformat(day)
    end = int(datetime(d.year, d.month, d.day, 16, 1, tzinfo=NY).timestamp() * 1e9)
    bars = [b for b in broker.bars("SPY", end - 12 * 24 * 3600 * 10**9, end) if regular(b)]
    closes: dict[str, float] = {}
    for b in bars:
        closes[ny_day(b.start_ns)] = b.close  # last regular bar of each day
    days = sorted(closes)
    if day not in closes or len(days) < 2:
        return None, None
    i = days.index(day)
    monday = (d - timedelta(days=d.weekday())).isoformat()
    before_week = [x for x in days if x < monday]
    day_pct = closes[day] / closes[days[i - 1]] - 1 if i else None
    week_pct = closes[day] / closes[before_week[-1]] - 1 if before_week else None
    return day_pct, week_pct


def daily_ranking(broker: Broker, day: str) -> str:
    """Save and return the 4:05 PM table: every strategy ranked by % gain, day and week."""
    spy_day, spy_week = spy_moves(broker, day)
    out = save_ranking(RESULTS, day, spy_day, spy_week)
    return out.read_text() + f"\n(saved: {out})"


def auto(tries: int = 20, wait_s: float = 15.0, until: int | None = None) -> None:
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
    run_live(lock, until)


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
    ap.add_argument("--until", metavar="HH:MM",
                    help="with --auto: hand over to the next shift at this time without selling")
    ap.add_argument("--download", action="store_true",
                    help="with --dry-run: fetch that day's prices from Alpaca (for the cloud)")
    ap.add_argument("--report", metavar="YYYY-MM-DD",
                    help="show (and save) the daily ranking table for a day")
    a = ap.parse_args()
    if a.report:
        print(daily_ranking(AlpacaPaperBroker(ROOT), a.report))
        return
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
        until = None
        if a.until:
            hh, mm = a.until.split(":")
            until = int(hh) * 60 + int(mm)
        auto(until=until)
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
        each_lim, _, each = paper_limits(cfg, st.start_equity)
        print(f"Bot balance: ${st.start_equity + st.closed_pnl:,.2f} (started at "
              f"${st.start_equity:,.2f}); {len(cfg['paper']['strategies'])} strategies with "
              f"${each:,.0f} each (up to ${each_lim.max_position:,.0f} held, "
              f"${each_lim.max_order:,.0f} per order, daily loss ${each_lim.daily_loss:,.0f}); "
              f"account: ${acct.max_gross:,.0f} in total, daily loss ${acct.daily_loss:,.0f}, "
              f"{acct.max_orders_per_day} orders/day")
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
        r = dry_run(a.dry_run, out, download=a.download)
        print(f"Dry run {a.dry_run}: stopped ({r.stopped}). Log: {out / 'paper_dryrun.jsonl'}")
        return
    run_live()


if __name__ == "__main__":
    main()
