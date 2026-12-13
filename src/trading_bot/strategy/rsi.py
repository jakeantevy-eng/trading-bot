"""Experiment 7: RSI (day trade only, long only, fake money).

RSI is a 0-100 score of how much of the recent movement was up. Buy when it falls below
`low` (the price has dropped a lot, bet on a bounce); sell when it rises above `exit_at`, or
at the end of the day. Uses simple averages of the last `period` 1-minute moves.
"""

from __future__ import annotations

import numpy as np

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong


def rsi(closes: np.ndarray) -> float:
    d = np.diff(closes)
    up, down = d[d > 0].sum(), -d[d < 0].sum()
    if up + down == 0:
        return 50.0
    return float(100 * up / (up + down))


class RSI(DaySwingLong):
    def __init__(self, symbol: str, period: int, low: float, exit_at: float, dollars: float,
                 min_order: float = 1.0) -> None:
        if period < 2 or not 0 < low < exit_at < 100:
            raise ValueError("need period >= 2 and 0 < low < exit_at < 100")
        super().__init__(f"7 RSI {symbol} {period} min, buy < {low:g}, sell > {exit_at:g}",
                         symbol, dollars, "day", min_order=min_order)
        self.period, self.low, self.exit_at = period, low, exit_at
        self.min_bars = period + 1

    def signal(self, h: History) -> tuple[bool, bool]:
        r = rsi(h.series(self.sym, "close", self.period + 1))
        return r < self.low, r > self.exit_at
