"""Experiment 8: VWAP (day trade only, long only, fake money).

VWAP is today's average price weighted by volume, starting fresh at the 9:30 AM open. Buy when
the price closes back above VWAP (after the first `wait` minutes of the day); sell when it
closes below VWAP, or at the end of the day.
"""

from __future__ import annotations

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong, ny_minute

OPEN_MIN = 9 * 60 + 30


class VWAP(DaySwingLong):
    def __init__(self, symbol: str, wait: int, dollars: float, min_order: float = 1.0) -> None:
        super().__init__(f"8 VWAP {symbol} cross up, after {wait} min", symbol, dollars, "day",
                         min_order=min_order)
        self.wait = wait
        self.day = ""
        self.pv = self.v = 0.0
        self.prev_above: bool | None = None

    def signal(self, h: History) -> tuple[bool, bool]:
        if h.day != self.day:  # new day: VWAP starts again
            self.day, self.pv, self.v, self.prev_above = h.day, 0.0, 0.0, None
        hi, lo, close = (h.bar(self.sym, -1, f) for f in ("high", "low", "close"))
        vol = h.bar(self.sym, -1, "volume")
        self.pv += (hi + lo + close) / 3 * vol
        self.v += vol
        if self.v <= 0:
            return False, False
        above = close > self.pv / self.v
        crossed = self.prev_above is False and above
        self.prev_above = above
        ready = ny_minute(h.end_ns(self.sym)) >= OPEN_MIN + self.wait
        return crossed and ready, not above
