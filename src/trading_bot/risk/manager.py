"""Risk manager: sits between strategy and orders and can veto or shrink any order.

Pure logic, no I/O, so the simulator and the live bot use the exact same rules.
All amounts are US dollars. Fake money only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any


@dataclass(frozen=True)
class Limits:
    max_position: float = 20.0
    max_gross: float = 30.0
    max_order: float = 10.0
    min_order: float = 1.0
    max_orders_per_second: int = 1
    max_orders_per_day: int = 200
    daily_loss: float = 2.50
    max_drawdown_frac: float = 0.15
    stale_ms: float = 500.0
    fat_finger_frac: float = 0.005

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> Limits:
        return cls(**cfg)

    def scaled(self, factor: float) -> Limits:
        """Same limits for a bigger pretend account: dollar limits grow, percentages and the
        exchange's $1 minimum order stay the same. ($50 -> $10,000 is factor 200.)"""
        return replace(self, max_position=self.max_position * factor,
                       max_gross=self.max_gross * factor, max_order=self.max_order * factor,
                       daily_loss=self.daily_loss * factor)

    def benchmark(self) -> Limits:
        """Buy-and-hold benchmark only: 100% of the balance in one symbol, no limits at all."""
        inf = math.inf
        return replace(self, max_position=inf, max_gross=inf, max_order=inf, daily_loss=inf,
                       max_drawdown_frac=inf, max_orders_per_day=10**9)

    def without_loss_limits(self) -> Limits:
        """For the buy-and-hold benchmark only: no daily loss or drawdown halts."""
        return replace(self, daily_loss=math.inf, max_drawdown_frac=math.inf)


@dataclass
class RiskManager:
    limits: Limits
    # Live: a daily-loss halt lasts until Jake restarts by hand. Simulator: Jake decided
    # (2026-12-12) it resumes the next trading day. The drawdown halt is always final.
    resume_daily_halt: bool = False
    halted: str | None = None
    halt_log: list[tuple[str, str]] = field(default_factory=list)
    _halt_kind: str | None = None
    _halt_day: str | None = None
    vetoes: list[str] = field(default_factory=list)
    _day: str | None = None
    _day_start_equity: float = 0.0
    _eq_day: str | None = None
    _last_equity: float = 0.0
    _peak: float = 0.0
    _orders_today: int = 0
    _sec: int = -1
    _orders_this_sec: int = 0

    def size_order(self, symbol: str, target: float, current: float,
                   positions: dict[str, float], now_ns: int, day: str,
                   count: bool = True) -> float:
        """Dollar amount to buy (+) or sell (-) towards `target`, after every limit. 0 = no order.
        count=False: size only, without using up the order-rate limits."""
        lim = self.limits
        if self.halted:
            return 0.0
        self._roll_day(day)
        if target < 0:
            self._veto(f"{symbol}: short {target:.2f} refused (no shorting with these limits)")
            target = 0.0
        target = min(target, lim.max_position)
        others = sum(abs(v) for s, v in positions.items() if s != symbol)
        if others + target > lim.max_gross:
            target = max(0.0, lim.max_gross - others)
        delta = target - current
        delta = max(-lim.max_order, min(lim.max_order, delta))
        closing_all = target == 0.0 and abs(delta) >= abs(current) - 1e-12
        if abs(delta) < lim.min_order and not (closing_all and abs(current) > 1e-9):
            return 0.0
        if not count:
            return delta
        return delta if self.count_order(symbol, now_ns, day) else 0.0

    def orders_left(self, day: str) -> int:
        """Orders still allowed today under the daily limit."""
        self._roll_day(day)
        return self.limits.max_orders_per_day - self._orders_today

    def count_order(self, symbol: str, now_ns: int, day: str) -> bool:
        """Order-rate limits (max per second, max per day). True = allowed, and counted."""
        lim = self.limits
        if self.halted:
            return False
        self._roll_day(day)
        if self._orders_today >= lim.max_orders_per_day:
            self._veto(f"{symbol}: daily order limit {lim.max_orders_per_day} reached")
            return False
        sec = now_ns // 1_000_000_000
        if sec != self._sec:
            self._sec, self._orders_this_sec = sec, 0
        if self._orders_this_sec >= lim.max_orders_per_second:
            self._veto(f"{symbol}: more than {lim.max_orders_per_second} order/second")
            return False
        self._orders_today += 1
        self._orders_this_sec += 1
        return True

    def on_equity(self, equity: float, day: str) -> str | None:
        """Call with every new equity value. Returns the halt reason the moment a halt starts.
        A day's loss is measured from the last equity of the previous day."""
        if self._eq_day is None:
            self._peak = self._day_start_equity = equity
        elif day != self._eq_day:
            self._day_start_equity = self._last_equity
        self._eq_day, self._last_equity = day, equity
        self._peak = max(self._peak, equity)
        if self.halted:
            return None
        if equity <= self._day_start_equity - self.limits.daily_loss:
            self._halt("daily", day, f"daily loss limit: down {self._day_start_equity - equity:.2f}")
        elif equity <= self._peak * (1 - self.limits.max_drawdown_frac):
            self._halt("drawdown", day, f"max drawdown: {equity:.2f} vs peak {self._peak:.2f}")
        return self.halted

    def maybe_resume(self, day: str) -> bool:
        """Simulator only: lift a daily-loss halt once a new trading day starts."""
        if (self.resume_daily_halt and self._halt_kind == "daily" and self.halted
                and day != self._halt_day):
            self.halted = self._halt_kind = None
            return True
        return False

    @property
    def final_halt(self) -> str | None:
        return self.halted if self._halt_kind == "drawdown" else None

    def _halt(self, kind: str, day: str, reason: str) -> None:
        self.halted, self._halt_kind, self._halt_day = reason, kind, day
        self.halt_log.append((day, reason))

    def stale(self, data_ns: int, now_ns: int) -> bool:
        return (now_ns - data_ns) / 1e6 > self.limits.stale_ms

    def fat_finger(self, limit_price: float, mid: float) -> bool:
        return abs(limit_price - mid) > self.limits.fat_finger_frac * mid

    def _roll_day(self, day: str) -> None:
        if day != self._day:
            self._day, self._orders_today = day, 0

    def _veto(self, msg: str) -> None:
        self.vetoes.append(msg)
