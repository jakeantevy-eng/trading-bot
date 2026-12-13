"""Baselines every real strategy must beat. Fake money only.

1  Buy and hold SPY: the benchmark to beat. Puts 100% of the balance in once, never touches it,
   and runs with no risk limits (Limits.benchmark()).
2  Coin flip: each day flip a coin: heads hold $20, tails hold nothing. Seeded, so repeatable.
   CoinFlipDay: the day-trade version (a flip every N minutes, flat by 3:55 PM).
B  Cash in T-bills: never trade; cash earns the 3-month Treasury rate (set on the simulator).
"""

from __future__ import annotations

import random

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import DaySwingLong, ny_minute


class BuyAndHold:
    def __init__(self, symbol: str, dollars: float = 20.0, min_order: float = 1.0) -> None:
        self.name = f"1 Buy and hold {symbol}"
        self.symbols: tuple[str, ...] = (symbol,)
        self.sym, self.dollars, self.min_order = symbol, dollars, min_order
        self.done = False

    def on_bar(self, h: History) -> dict[str, float]:
        if self.done and h.position(self.sym) == 0.0:
            self.done = False  # sold by a daily-loss halt: buy back in after the restart
        if self.done:
            return {}
        if h.position(self.sym) > 0:
            self.done = True  # bought: hold for ever, never top up or trim
            return {}
        return {self.sym: self.dollars}


class CoinFlip:
    def __init__(self, symbol: str, dollars: float = 20.0, seed: int = 0) -> None:
        self.name = f"2 Coin flip {symbol} (seed {seed})"
        self.symbols: tuple[str, ...] = (symbol,)
        self.sym, self.dollars = symbol, dollars
        self.rng = random.Random(seed)

    def on_bar(self, h: History) -> dict[str, float]:
        return {self.sym: self.dollars if self.rng.random() < 0.5 else 0.0}


class Cash:
    def __init__(self, symbol: str) -> None:
        self.name = "B Cash in T-bills"
        self.symbols: tuple[str, ...] = (symbol,)

    def on_bar(self, h: History) -> dict[str, float]:
        return {}


class CoinFlipDay(DaySwingLong):
    """2 Coin flip, day version: every `every` minutes flip a coin: heads in, tails out.
    The coin is seeded by the date and minute, so a rerun gives the same flips."""

    def __init__(self, symbol: str, every: int, dollars: float, seed: int = 0,
                 min_order: float = 1.0) -> None:
        super().__init__(f"2 Coin flip day {symbol} every {every} min (seed {seed})", symbol,
                         dollars, "day", min_order=min_order)
        self.every, self.seed = every, seed

    def signal(self, h: History) -> tuple[bool, bool]:
        m = ny_minute(h.end_ns(self.sym))
        if m % self.every:
            return False, False
        heads = random.Random(f"{self.seed}-{h.day}-{m}").random() < 0.5
        return heads, not heads
