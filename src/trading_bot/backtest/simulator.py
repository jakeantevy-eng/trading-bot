"""Fake-market tester (simulator) for daily and 1-minute bars. Fake money only.

Piece 1: costs. Every fill pays half the spread plus slippage, and the real fees:
- crypto: Alpaca taker fee (market orders) on every buy and sell
- stocks: $0 commission, but SEC + FINRA TAF fees on sells and a tiny CAT fee on both
  sides; Alpaca adds up a day's fees and rounds the total UP to the next cent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


def is_crypto(symbol: str) -> bool:
    return "/" in symbol


@dataclass(frozen=True)
class Costs:
    half_spread_bps: dict[str, float]
    slippage_ticks: float = 1.0
    slippage_bps: float = 1.0
    tick: float = 0.01
    crypto_taker: float = 0.0025
    sec_per_million: float = 20.60
    taf_per_share: float = 0.000195
    taf_cap: float = 9.79
    cat_per_share: float = 0.000000333
    slip_mult: float = 1.0  # sensitivity test: 0.5 or 1.5

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> Costs:
        sf = cfg["stock_fees"]
        return cls(
            half_spread_bps=dict(cfg["half_spread_bps"]),
            slippage_ticks=cfg["slippage_ticks"], slippage_bps=cfg["slippage_bps"],
            tick=cfg["tick"], crypto_taker=cfg["crypto_fee"]["taker"],
            sec_per_million=sf["sec_per_million"], taf_per_share=sf["taf_per_share"],
            taf_cap=sf["taf_cap"], cat_per_share=sf["cat_per_share"],
        )

    def slippage(self, price: float) -> float:
        """Dollars per unit lost to a bad fill: at least 1 tick (configurable)."""
        base = max(self.slippage_ticks * self.tick, self.slippage_bps / 1e4 * price)
        return base * self.slip_mult

    def fill_price(self, symbol: str, side: int, ref_price: float) -> float:
        """side +1 buy / -1 sell. Buyers pay above the reference price, sellers get below it."""
        half = self.half_spread_bps.get(symbol, 5.0) / 1e4 * ref_price
        return ref_price + side * (half + self.slippage(ref_price))

    def fee(self, symbol: str, side: int, qty: float, price: float) -> float:
        """Fee in dollars for one fill, before any daily rounding."""
        qty = abs(qty)
        if is_crypto(symbol):
            return self.crypto_taker * qty * price
        f = self.cat_per_share * qty
        if side < 0:
            f += self.sec_per_million / 1e6 * qty * price
            f += min(self.taf_per_share * qty, self.taf_cap)
        return f


def round_up_cent(x: float) -> float:
    """Alpaca rounds a day's total stock fees UP to the cent: $0.00083 -> $0.01."""
    return math.ceil(round(x * 100, 9)) / 100 if x > 0 else 0.0


@dataclass
class StockFeeDay:
    """Collects one day's stock fees and charges the rounded-up total when the day ends."""

    day: str | None = None
    pending: float = 0.0
    charged: list[float] = field(default_factory=list)

    def add(self, day: str, fee: float) -> float:
        """Add a fee. Returns what to charge now (yesterday's rounded total, if the day changed)."""
        due = self.close_day() if day != self.day else 0.0
        self.day = day
        self.pending += fee
        return due

    def close_day(self) -> float:
        due = round_up_cent(self.pending)
        if due:
            self.charged.append(due)
        self.pending = 0.0
        return due
