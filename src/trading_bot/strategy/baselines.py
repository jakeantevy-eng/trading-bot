"""Baselines every real strategy must beat. Fake money only.

1  Buy and hold: buy $20 (the per-symbol limit) once, then never touch it. As a benchmark it
   runs with no loss limits; a second copy runs with them for comparison.
2  Coin flip: each day flip a coin: heads hold $20, tails hold nothing. Seeded, so repeatable.
B  Cash in T-bills: never trade; cash earns the 3-month Treasury rate (set on the simulator).
"""

from __future__ import annotations

import random

from trading_bot.strategy.base import History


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
        if h.position(self.sym) >= self.dollars - self.min_order:
            self.done = True  # fully bought: hold for ever, even as the price moves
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
