"""Item 44: same-day (0DTE) options (day trade only, fake money).

Uses SPY's opening range (first `minutes` after 9:30 AM). If SPY closes above the range, buy
call options that expire today; if it closes below, buy puts. Sell when SPY closes back past
the middle of the range, or at 3:45 PM. One trade a day.

Strict loss cap: options can lose everything, so the runner spends at most the strategy's
daily loss limit (5% of its share) on them per day; the most it can lose is what it paid.
The strategy only says "calls" or "puts" (SPY:CALL / SPY:PUT); the runner picks the contract.
"""

from __future__ import annotations

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import LAST_ENTRY_MIN, ny_minute

OPEN_MIN = 9 * 60 + 30


class OptionsORB:
    def __init__(self, symbol: str, minutes: int, dollars: float) -> None:
        if minutes < 1:
            raise ValueError("minutes must be >= 1")
        self.name = f"44 0DTE options {symbol} opening range {minutes} min"
        self.symbols: tuple[str, ...] = (symbol,)
        self.sym, self.minutes, self.dollars = symbol, minutes, dollars
        self.call, self.put = f"{symbol}:CALL", f"{symbol}:PUT"
        self.day = ""
        self.hi = self.lo = 0.0
        self.traded = False
        self.side: str | None = None

    def on_bar(self, h: History) -> dict[str, float]:
        if not h.count(self.sym):
            return {}
        if h.day != self.day:
            self.day, self.hi, self.lo, self.traded, self.side = h.day, 0.0, 0.0, False, None
        end_min = ny_minute(h.end_ns(self.sym))
        close = h.bar(self.sym, -1, "close")
        if end_min <= OPEN_MIN + self.minutes:
            hi, lo = h.bar(self.sym, -1, "high"), h.bar(self.sym, -1, "low")
            self.hi = hi if self.hi == 0.0 else max(self.hi, hi)
            self.lo = lo if self.lo == 0.0 else min(self.lo, lo)
            return {}
        if self.hi == 0.0:
            return {}
        mid = (self.hi + self.lo) / 2
        if self.side:
            done = (end_min >= LAST_ENTRY_MIN or (self.side == self.call and close < mid)
                    or (self.side == self.put and close > mid))
            if done:
                side, self.side = self.side, None
                return {side: 0.0}
            return {}
        if self.traded or end_min >= LAST_ENTRY_MIN:
            return {}
        if close > self.hi:
            self.side = self.call
        elif close < self.lo:
            self.side = self.put
        else:
            return {}
        self.traded = True
        return {self.side: self.dollars}
