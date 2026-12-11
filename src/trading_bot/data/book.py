"""Order book kept in memory from Alpaca crypto snapshot + update messages. Pure, no I/O."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def parse_ts_ns(ts: str) -> int:
    """Turn Alpaca's RFC3339 time (up to 9 decimal places, ending in Z) into nanoseconds."""
    ts = ts.rstrip("Z")
    if "." in ts:
        base, frac = ts.split(".", 1)
    else:
        base, frac = ts, ""
    frac = (frac + "000000000")[:9]
    dt = datetime.strptime(base, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    return int(dt.timestamp()) * 1_000_000_000 + int(frac)


@dataclass
class OrderBook:
    bids: dict[float, float] = field(default_factory=dict)
    asks: dict[float, float] = field(default_factory=dict)
    ready: bool = False  # True once a full snapshot has arrived

    def apply(self, msg: dict[str, Any]) -> None:
        """Apply one 'o' message. r=True means full snapshot (replace everything)."""
        if msg.get("r"):
            self.bids.clear()
            self.asks.clear()
            self.ready = True
        for side, levels in ((self.bids, msg.get("b", [])), (self.asks, msg.get("a", []))):
            for lvl in levels:
                px, sz = float(lvl["p"]), float(lvl["s"])
                if sz == 0:
                    side.pop(px, None)
                else:
                    side[px] = sz

    def top(self, n: int) -> tuple[list[float], list[float], list[float], list[float]]:
        b = sorted(self.bids.items(), key=lambda kv: -kv[0])[:n]
        a = sorted(self.asks.items(), key=lambda kv: kv[0])[:n]
        return [p for p, _ in b], [s for _, s in b], [p for p, _ in a], [s for _, s in a]

    def crossed(self) -> bool:
        """Best bid at or above best ask means the book is broken (missed an update)."""
        return bool(self.bids and self.asks and max(self.bids) >= min(self.asks))
