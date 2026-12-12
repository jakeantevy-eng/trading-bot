"""Experiment 3: moving-average cross (long only, fake money).

Buy when the fast average of closing prices crosses above the slow average; sell when it
crosses back below. Day/swing exit rules come from DaySwingLong.
"""

from __future__ import annotations

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong, Mode, ny_minute

__all__ = ["MACross", "ny_minute"]


class MACross(DaySwingLong):
    def __init__(self, symbol: str, fast: int, slow: int, dollars: float, mode: Mode,
                 max_hold_days: int = 10, min_order: float = 1.0) -> None:
        if not 0 < fast < slow:
            raise ValueError("fast must be shorter than slow")
        unit = "min" if mode == "day" else "days"
        super().__init__(f"3 MA cross {mode} {symbol} {fast}/{slow} {unit}", symbol, dollars,
                         mode, max_hold_days, min_order)
        self.fast, self.slow = fast, slow
        self.min_bars = slow + 1

    def signal(self, h: History) -> tuple[bool, bool]:
        c = h.series(self.sym, "close", self.slow + 1)
        f_now, s_now = c[-self.fast:].mean(), c[-self.slow:].mean()
        f_prev, s_prev = c[-self.fast - 1:-1].mean(), c[-self.slow - 1:-1].mean()
        return bool(f_prev <= s_prev and f_now > s_now), bool(f_prev >= s_prev and f_now < s_now)
