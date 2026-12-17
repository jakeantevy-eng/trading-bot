"""Item 29: news follow-through (day trade only, fake money).

When a news story comes out about one of the watched stocks during the day, note its price.
After `wait` minutes, if the price has moved up by at least `move` since the story, buy (the
"follow-through"). Sell if the price falls back to where it was when the story came out,
after `hold` minutes, or at the end of the day. One stock at a time; no new stories after
3:15 PM. The short version (strategy/short.py) does the same for stories followed by a fall.
News comes from Alpaca's free news feed (Benzinga); stories are only used after they appear.
"""

from __future__ import annotations

from trading_bot.strategy.base import History
from trading_bot.strategy.day_swing import FLATTEN_MIN, LAST_ENTRY_MIN, ny_minute

OPEN_MIN = 9 * 60 + 30
LAST_NEWS_MIN = 15 * 60 + 15
MIN_NS = 60_000_000_000


class NewsFollow:
    uses_news = True  # the runner fetches news for its stocks
    def __init__(self, universe: tuple[str, ...], wait: int, move: float, hold: int,
                 dollars: float) -> None:
        if wait < 1 or move <= 0 or hold < 1 or not universe:
            raise ValueError("need wait >= 1, move > 0, hold >= 1 and some stocks to watch")
        self.name = f"29 News follow-through {len(universe)} stocks, {wait} min, {move:.2%}"
        self.symbols = universe
        self.wait, self.move, self.hold, self.dollars = wait, move, hold, dollars
        self.seen_ns = 0
        self.pending: list[tuple[str, int, float]] = []  # (stock, story time, price then)
        self.held: tuple[str, int, float] | None = None  # (stock, entry time, story price)

    def _close(self, h: History, sym: str) -> float | None:
        return h.bar(sym, -1, "close") if h.count(sym) else None

    def on_bar(self, h: History) -> dict[str, float]:
        now, m = h.now_ns, ny_minute(h.now_ns)
        for ts, syms in h.news():
            if ts <= self.seen_ns:
                continue
            self.seen_ns = ts
            if not OPEN_MIN <= ny_minute(ts) < LAST_NEWS_MIN:
                continue
            for s in syms:
                if s in self.symbols and (c := self._close(h, s)) is not None:
                    self.pending.append((s, ts, c))
        if self.held:
            sym, since, ref = self.held
            c = self._close(h, sym)
            if m >= FLATTEN_MIN or c is None or c <= ref or now - since >= self.hold * MIN_NS:
                self.held = None
                return {sym: 0.0}
            return {}
        if m >= LAST_ENTRY_MIN:
            self.pending.clear()
            return {}
        due = [p for p in self.pending if now >= p[1] + self.wait * MIN_NS]
        self.pending = [p for p in self.pending if now < p[1] + self.wait * MIN_NS]
        for sym, _ts, ref in due:
            c = self._close(h, sym)
            if c is not None and c >= ref * (1 + self.move):
                self.held = (sym, now, ref)
                self.pending.clear()
                return {sym: self.dollars}
        return {}
