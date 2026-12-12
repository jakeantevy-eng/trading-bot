"""Shared rules for long-only day and swing strategies (fake money).

A strategy only says when it wants in (`enter`) and when it wants out (`exit`). This base adds:
- day: no new trades after 3:45 PM New York, everything sold from 3:50 PM, so all is flat
  by 3:55 PM (never overnight);
- swing: sold after at most 10 trading days; after such a forced sale it won't buy again
  until its entry signal has switched off at least once;
- once fully in, it doesn't trim or top up as the price drifts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from trading_bot.strategy.base import NY, History

Mode = Literal["day", "swing"]
LAST_ENTRY_MIN = 15 * 60 + 45  # no new trades from 3:45 PM
FLATTEN_MIN = 15 * 60 + 50     # start selling at 3:50 PM: flat by 3:55 PM with time to retry
_HOUR = 3_600_000_000_000
_OFFSET: dict[int, int] = {}


def ny_minute(ns: int) -> int:
    """Minutes after midnight, New York time (cached per hour)."""
    h = ns // _HOUR
    off = _OFFSET.get(h)
    if off is None:
        off = datetime.fromtimestamp(h * 3600, tz=NY).hour * 60
        _OFFSET[h] = off
    return off + int(ns % _HOUR // 60_000_000_000)


class DaySwingLong:
    min_bars = 1  # bars needed before the signal can be computed

    def __init__(self, name: str, symbol: str, dollars: float, mode: Mode,
                 max_hold_days: int = 10, min_order: float = 1.0) -> None:
        self.name = name
        self.symbols: tuple[str, ...] = (symbol,)
        self.sym, self.dollars, self.mode = symbol, dollars, mode
        self.max_hold, self.min_order = max_hold_days, min_order
        self.in_trade = False
        self.armed = True
        self.entry_k = 0

    def signal(self, h: History) -> tuple[bool, bool]:
        """(enter, exit) for the latest finished bar."""
        raise NotImplementedError

    def on_bar(self, h: History) -> dict[str, float]:
        k = h.count(self.sym)
        if k < self.min_bars:
            return {}
        enter, exit_ = self.signal(h)
        if not enter:
            self.armed = True
        pos = h.position(self.sym)
        if self.mode == "day":
            m = ny_minute(h.now_ns)
            if m >= FLATTEN_MIN:
                self.in_trade = False
                return {self.sym: 0.0} if pos > 0 else {}
            if enter and not self.in_trade and m < LAST_ENTRY_MIN:
                self.in_trade = True
        else:
            if enter and not self.in_trade and self.armed:
                self.in_trade, self.entry_k = True, k
            if self.in_trade and k - self.entry_k >= self.max_hold:
                self.in_trade = self.armed = False  # 10 trading days: out
                return {self.sym: 0.0}
        if exit_:
            self.in_trade = False
        if not self.in_trade:
            return {self.sym: 0.0} if pos > 0 else {}
        if pos >= self.dollars - self.min_order:
            return {}
        return {self.sym: self.dollars}
