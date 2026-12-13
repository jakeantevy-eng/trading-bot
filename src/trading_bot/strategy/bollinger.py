"""Experiment 9: Bollinger bands (day trade only, long only, fake money).

The bands sit `k` standard deviations around the average of the last `n` closes. Buy when the
price closes below the lower band (unusually low, bet on a bounce); sell when it gets back to
the average, or at the end of the day.
"""

from __future__ import annotations

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong


class Bollinger(DaySwingLong):
    def __init__(self, symbol: str, n: int, k: float, dollars: float,
                 min_order: float = 1.0) -> None:
        if n < 2 or k <= 0:
            raise ValueError("need n >= 2 and k > 0")
        super().__init__(f"9 Bollinger {symbol} {n} min, {k:g} sd", symbol, dollars, "day",
                         min_order=min_order)
        self.n, self.k = n, k
        self.min_bars = n

    def signal(self, h: History) -> tuple[bool, bool]:
        c = h.series(self.sym, "close", self.n)
        mid, sd = c.mean(), c.std()
        return bool(c[-1] < mid - self.k * sd), bool(c[-1] >= mid)
