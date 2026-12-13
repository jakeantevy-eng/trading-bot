"""Item 16: gap trading (day trade only, long only, fake money).

A gap is how far today's 9:30 AM open is from yesterday's last close.
- follow: if it opened at least `min_gap` higher, buy at once; sell if the price closes below
  today's open, or at the end of the day.
- fade: if it opened at least `min_gap` lower, buy at once (bet the gap closes); sell when
  the price is back to yesterday's close, if it falls another `min_gap`, or at day end.
At most one trade a day. Long only, so "fade a gap up" (which needs shorting) is left out.
"""

from __future__ import annotations

from typing import Literal

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong


class Gap(DaySwingLong):
    def __init__(self, symbol: str, mode: Literal["follow", "fade"], min_gap: float,
                 dollars: float, min_order: float = 1.0) -> None:
        if min_gap <= 0:
            raise ValueError("min_gap must be > 0")
        super().__init__(f"16 Gap {mode} {symbol} >= {min_gap:.2%}", symbol, dollars, "day",
                         min_order=min_order)
        self.gmode, self.min_gap = mode, min_gap
        self.day = ""
        self.prev_close = self.open = 0.0
        self.last_close = 0.0

    def signal(self, h: History) -> tuple[bool, bool]:
        close = h.bar(self.sym, -1, "close")
        enter = False
        if h.day != self.day:  # first bar of a new day
            self.day, self.prev_close = h.day, self.last_close
            self.open = h.bar(self.sym, -1, "open")
            if self.prev_close > 0:
                gap = self.open / self.prev_close - 1
                enter = (gap >= self.min_gap if self.gmode == "follow"
                         else gap <= -self.min_gap)
        self.last_close = close
        if self.gmode == "follow":
            exit_ = close < self.open
        else:
            exit_ = close >= self.prev_close or close < self.open * (1 - self.min_gap)
        return enter, exit_
