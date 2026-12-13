"""Item 20: volume-spike momentum (day trade only, long only, fake money).

Social-media buzz shows up as sudden trading volume. Buy when a 1-minute bar trades more than
`mult` times the average volume of the previous `n` bars AND closes higher than it opened.
Strict exits: sell if the price closes below that spike bar's low, after `hold` minutes, or at
the end of the day. (Uses volume only; no social-media data.)
"""

from __future__ import annotations

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong


class VolumeSpike(DaySwingLong):
    def __init__(self, symbol: str, n: int, mult: float, hold: int, dollars: float,
                 min_order: float = 1.0) -> None:
        if n < 1 or mult <= 1 or hold < 1:
            raise ValueError("need n >= 1, mult > 1, hold >= 1")
        super().__init__(f"20 Volume spike {symbol} {mult:g}x {n} min, hold {hold} min",
                         symbol, dollars, "day", min_order=min_order)
        self.n, self.mult, self.hold = n, mult, hold
        self.min_bars = n + 1
        self.spike_low, self.spike_k = 0.0, -10**9

    def signal(self, h: History) -> tuple[bool, bool]:
        k = h.count(self.sym)
        v = h.series(self.sym, "volume", self.n + 1)
        o, lo, c = (h.bar(self.sym, -1, f) for f in ("open", "low", "close"))
        avg = v[:-1].mean()
        enter = bool(avg > 0 and v[-1] > self.mult * avg and c > o)
        if enter and not self.in_trade:
            self.spike_low, self.spike_k = lo, k
        exit_ = c < self.spike_low or k - self.spike_k >= self.hold
        return enter, exit_
