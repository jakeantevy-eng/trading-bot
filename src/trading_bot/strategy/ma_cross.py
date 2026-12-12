"""Experiment 3: moving-average cross (long only, fake money).

Buy when the fast average of closing prices crosses above the slow average. Sell when it
crosses back below, or:
- day version (1-minute bars): no new trades after 3:50 PM, everything sold from 3:55 PM,
  so nothing is ever held overnight;
- swing version (daily bars): sold after at most 10 trading days.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from trading_bot.strategy.base import NY, History

LAST_ENTRY_MIN = 15 * 60 + 50
FLATTEN_MIN = 15 * 60 + 55
_HOUR = 3_600_000_000_000
_OFFSET: dict[int, int] = {}


def ny_minute(ns: int) -> int:
    """Minutes after midnight, New York time (cached per hour)."""
    h = ns // _HOUR
    off = _OFFSET.get(h)
    if off is None:
        d = datetime.fromtimestamp(h * 3600, tz=NY)
        off = d.hour * 60
        _OFFSET[h] = off
    return off + int(ns % _HOUR // 60_000_000_000)


class MACross:
    def __init__(self, symbol: str, fast: int, slow: int, dollars: float,
                 mode: Literal["day", "swing"], max_hold_days: int = 10,
                 min_order: float = 1.0) -> None:
        if not 0 < fast < slow:
            raise ValueError("fast must be shorter than slow")
        unit = "min" if mode == "day" else "days"
        self.name = f"3 MA cross {mode} {symbol} {fast}/{slow} {unit}"
        self.symbols: tuple[str, ...] = (symbol,)
        self.sym, self.fast, self.slow, self.dollars = symbol, fast, slow, dollars
        self.mode, self.max_hold, self.min_order = mode, max_hold_days, min_order
        self.in_trade = False
        self.entry_k = 0

    def on_bar(self, h: History) -> dict[str, float]:
        k = h.count(self.sym)
        if k < self.slow + 1:
            return {}
        c = h.series(self.sym, "close", self.slow + 1)
        f_now, s_now = c[-self.fast:].mean(), c[-self.slow:].mean()
        f_prev, s_prev = c[-self.fast - 1:-1].mean(), c[-self.slow - 1:-1].mean()
        up = f_prev <= s_prev and f_now > s_now
        down = f_prev >= s_prev and f_now < s_now
        pos = h.position(self.sym)

        if self.mode == "day":
            m = ny_minute(h.now_ns)
            if m >= FLATTEN_MIN:
                self.in_trade = False
                return {self.sym: 0.0} if pos > 0 else {}
            if up and m < LAST_ENTRY_MIN:
                self.in_trade = True
        else:
            if up and not self.in_trade:
                self.in_trade, self.entry_k = True, k
            if self.in_trade and k - self.entry_k >= self.max_hold:
                self.in_trade = False  # 10 trading days: out, wait for the next fresh cross
                return {self.sym: 0.0}
        if down:
            self.in_trade = False
        if not self.in_trade:
            return {self.sym: 0.0} if pos > 0 else {}
        if pos >= self.dollars - self.min_order:
            return {}  # fully in: don't trim as the price drifts
        return {self.sym: self.dollars}
