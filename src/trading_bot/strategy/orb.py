"""Experiment 5: opening-range breakout (day trade only, long only, fake money).

The "opening range" is the highest and lowest price in the first `minutes` after the real
9:30 AM New York stock open. After that, buy once when a 1-minute bar closes above the range
high. Sell when a bar closes below the stop (the range low, or the middle of the range), or
at the end of the day (DaySwingLong: sold from 3:50 PM, flat by 3:55 PM). At most one trade a
day.
"""

from __future__ import annotations

from typing import Literal

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong, ny_minute

OPEN_MIN = 9 * 60 + 30


class OpeningRangeBreakout(DaySwingLong):
    def __init__(self, symbol: str, minutes: int, stop: Literal["low", "mid"], dollars: float,
                 min_order: float = 1.0) -> None:
        if minutes < 1:
            raise ValueError("minutes must be >= 1")
        super().__init__(f"5 ORB {symbol} {minutes} min, stop {stop}", symbol, dollars, "day",
                         min_order=min_order)
        self.minutes, self.stop = minutes, stop
        self.day = ""
        self.hi = self.lo = 0.0
        self.traded = False

    def signal(self, h: History) -> tuple[bool, bool]:
        if h.day != self.day:  # new day: forget yesterday's range
            self.day, self.hi, self.lo, self.traded = h.day, 0.0, 0.0, False
        end_min = ny_minute(h.end_ns(self.sym))  # when the latest bar finished
        close = h.bar(self.sym, -1, "close")
        if end_min <= OPEN_MIN + self.minutes:  # still inside the opening range
            hi, lo = h.bar(self.sym, -1, "high"), h.bar(self.sym, -1, "low")
            self.hi = hi if self.hi == 0.0 else max(self.hi, hi)
            self.lo = lo if self.lo == 0.0 else min(self.lo, lo)
            return False, False
        if self.hi == 0.0:  # no bars in the opening window (data gap): skip today
            return False, False
        stop = self.lo if self.stop == "low" else (self.hi + self.lo) / 2
        enter = close > self.hi and not self.traded
        if enter:
            self.traded = True  # one trade a day
        return enter, close < stop
