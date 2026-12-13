"""Experiment 6: channel breakout (day trade only, long only, fake money).

Buy when a 1-minute bar closes above the highest high of the previous `n` bars. Sell when a
bar closes below the lowest low of the previous `exit_n` bars, or at the end of the day.
"""

from __future__ import annotations

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong


class ChannelBreakout(DaySwingLong):
    def __init__(self, symbol: str, n: int, exit_n: int, dollars: float,
                 min_order: float = 1.0) -> None:
        if n < 1 or exit_n < 1:
            raise ValueError("n and exit_n must be >= 1")
        super().__init__(f"6 Channel breakout {symbol} {n}/{exit_n} min", symbol, dollars,
                         "day", min_order=min_order)
        self.n, self.exit_n = n, exit_n
        self.min_bars = max(n, exit_n) + 1

    def signal(self, h: History) -> tuple[bool, bool]:
        close = h.bar(self.sym, -1, "close")
        hi = h.series(self.sym, "high", self.n + 1)[:-1].max()
        lo = h.series(self.sym, "low", self.exit_n + 1)[:-1].min()
        return bool(close > hi), bool(close < lo)
