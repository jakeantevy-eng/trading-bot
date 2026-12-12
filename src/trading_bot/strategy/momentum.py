"""Experiment 4: momentum (long only, fake money).

Look at how much the price rose over the last `lookback` bars. Buy when that rise is bigger
than `threshold` (e.g. +0.25%); sell when it turns negative. Day/swing exit rules come from
DaySwingLong.
"""

from __future__ import annotations

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong, Mode


class Momentum(DaySwingLong):
    def __init__(self, symbol: str, lookback: int, threshold: float, dollars: float,
                 mode: Mode, max_hold_days: int = 10, min_order: float = 1.0) -> None:
        if lookback < 1 or threshold < 0:
            raise ValueError("lookback must be >= 1 and threshold >= 0")
        unit = "min" if mode == "day" else "days"
        super().__init__(f"4 Momentum {mode} {symbol} {lookback} {unit} > {threshold:.2%}",
                         symbol, dollars, mode, max_hold_days, min_order)
        self.lookback, self.threshold = lookback, threshold
        self.min_bars = lookback + 1

    def signal(self, h: History) -> tuple[bool, bool]:
        c = h.series(self.sym, "close", self.lookback + 1)
        rise = c[-1] / c[0] - 1
        return bool(rise > self.threshold), bool(rise < 0)
