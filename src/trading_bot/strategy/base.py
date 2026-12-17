"""What every strategy looks like, and the History window it is allowed to see.

Strategies are pure and deterministic: no I/O, no clock, no network. Random strategies
(coin flip) use their own seeded random generator, so every run is repeatable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt

NY = ZoneInfo("America/New_York")
Arr = npt.NDArray[np.float64]
FIELDS = ("open", "high", "low", "close", "volume")


class LookAheadError(Exception):
    """A strategy tried to read a bar that has not finished yet."""


@dataclass
class SymbolBars:
    start_ns: npt.NDArray[np.int64]  # when each bar opens (fills happen at this price/time)
    end_ns: npt.NDArray[np.int64]    # when each bar is finished and may be seen
    cols: dict[str, Arr]


class History:
    """Read-only window onto finished bars. Anything after `now_ns` raises LookAheadError."""

    def __init__(self, bars: dict[str, SymbolBars]) -> None:
        self._bars = bars
        self._seen = dict.fromkeys(bars, 0)
        self._pos: dict[str, float] = {}
        self.now_ns = 0
        self._news: list[tuple[int, tuple[str, ...]]] = []  # (published ns, symbols), by time

    # -- used by the simulator --
    def _reveal(self, symbol: str, upto: int, now_ns: int) -> None:
        self._seen[symbol] = upto
        self.now_ns = now_ns

    # -- used by strategies --
    @property
    def symbols(self) -> list[str]:
        return list(self._bars)

    @property
    def day(self) -> str:
        """Today's date in New York (stock days and the crypto loss-limit day both use it)."""
        return datetime.fromtimestamp(self.now_ns / 1e9, tz=NY).date().isoformat()

    def position(self, symbol: str) -> float:
        """What we hold right now, in dollars at the latest finished close (account state)."""
        return self._pos.get(symbol, 0.0)

    def count(self, symbol: str) -> int:
        return self._seen[symbol]

    def series(self, symbol: str, field: str = "close", n: int | None = None) -> Arr:
        """The last n finished values (all of them if n is None). A read-only copy."""
        k = self._seen[symbol]
        a = self._bars[symbol].cols[field][:k]
        out = a if n is None else a[max(0, k - n):]
        return out.copy()

    def bar(self, symbol: str, i: int, field: str = "close") -> float:
        """Value of bar i: i >= 0 counts from the first bar, i < 0 from the latest (-1)."""
        k = self._seen[symbol]
        j = i if i >= 0 else k + i
        if j >= k:
            raise LookAheadError(f"{symbol} bar {j} is in the future (only {k} finished)")
        if j < 0:
            raise IndexError(f"{symbol} bar {i} is before the start of the data")
        return float(self._bars[symbol].cols[field][j])

    def news(self) -> list[tuple[int, tuple[str, ...]]]:
        """News items published so far: (time in ns, stocks it is about). Never later ones."""
        return [n for n in self._news if n[0] <= self.now_ns]

    def end_ns(self, symbol: str, i: int = -1) -> int:
        k = self._seen[symbol]
        j = i if i >= 0 else k + i
        if j >= k:
            raise LookAheadError(f"{symbol} bar {j} is in the future (only {k} finished)")
        return int(self._bars[symbol].end_ns[j])


class BarStrategy(Protocol):
    name: str
    symbols: tuple[str, ...]

    def on_bar(self, h: History) -> dict[str, float]:
        """Return target position in dollars per symbol for this bar. Leave a symbol out to
        leave its position alone. Targets are not remembered: return them every bar."""
        ...
