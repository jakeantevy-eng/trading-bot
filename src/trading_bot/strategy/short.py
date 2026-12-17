"""Short (sell-first) versions of the day strategies (stocks only, fake money).

A short bets on a fall: sell shares first, buy them back later. The short version of a
strategy is the same strategy looking at the price upside down (1 / price): a rise becomes a
fall, a high becomes a low, a lower band becomes an upper band. Whatever it would buy on the
upside-down chart, the short version sells short on the real one, and its "sell" is a buy
back. Volume and news are unchanged. Everything is still closed by 3:55 PM.
"""

from __future__ import annotations

from trading_bot.strategy.base import Arr, BarStrategy, History

_SWAP = {"high": "low", "low": "high"}


class Inverted(History):
    """The same History, with every price turned into 1 / price and positions flipped."""

    def __init__(self, inner: History) -> None:
        self._inner = inner

    @property
    def now_ns(self) -> int:  # type: ignore[override]
        return self._inner.now_ns

    @property
    def symbols(self) -> list[str]:
        return self._inner.symbols

    def position(self, symbol: str) -> float:
        return -self._inner.position(symbol)

    def count(self, symbol: str) -> int:
        return self._inner.count(symbol)

    def series(self, symbol: str, field: str = "close", n: int | None = None) -> Arr:
        if field == "volume":
            return self._inner.series(symbol, field, n)
        return 1.0 / self._inner.series(symbol, _SWAP.get(field, field), n)

    def bar(self, symbol: str, i: int, field: str = "close") -> float:
        if field == "volume":
            return self._inner.bar(symbol, i, field)
        return 1.0 / self._inner.bar(symbol, i, _SWAP.get(field, field))

    def end_ns(self, symbol: str, i: int = -1) -> int:
        return self._inner.end_ns(symbol, i)

    def news(self) -> list[tuple[int, tuple[str, ...]]]:
        return self._inner.news()


class Short:
    """Wraps a long-only strategy: it trades the upside-down chart, so its buys become short
    sales and its sells become buy-backs."""

    def __init__(self, inner: BarStrategy) -> None:
        self.inner = inner
        self.name = f"S {inner.name} (short)"
        self.symbols = inner.symbols
        self.uses_news: bool = getattr(inner, "uses_news", False)

    def on_bar(self, h: History) -> dict[str, float]:
        return {s: -v for s, v in self.inner.on_bar(Inverted(h)).items()}
