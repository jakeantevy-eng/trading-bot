"""Data quality report for recorded data. Run: uv run python -m trading_bot.data.quality"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import polars as pl

from trading_bot.data.recorder import dir_size_bytes

ROOT = Path(__file__).resolve().parents[3]
NY = ZoneInfo("America/New_York")


def gaps(recv_ns: list[int], min_gap_s: float) -> list[tuple[int, float]]:
    """(start_ns, seconds) for every silence longer than min_gap_s between sorted timestamps."""
    out = []
    for a, b in zip(recv_ns, recv_ns[1:]):
        s = (b - a) / 1e9
        if s > min_gap_s:
            out.append((a, s))
    return out


def in_stock_hours(ns: int) -> bool:
    t = datetime.fromtimestamp(ns / 1e9, tz=NY)
    mins = t.hour * 60 + t.minute
    return t.weekday() < 5 and 9 * 60 + 30 <= mins < 16 * 60


def load(table: str, data_dir: Path) -> pl.DataFrame:
    files = list((data_dir / table).rglob("*.parquet"))
    if not files:
        return pl.DataFrame()
    return pl.concat([pl.read_parquet(f) for f in files], how="diagonal_relaxed")


def fmt(ns: int) -> str:
    return datetime.fromtimestamp(ns / 1e9, tz=NY).strftime("%a %H:%M:%S NY")


def report(data_dir: Path, logs_dir: Path) -> str:
    lines: list[str] = [f"Data on disk: {dir_size_bytes(data_dir) / 1e9:.3f} GB (cap 20 GB)"]
    for table, gap_s, stock in (("book", 10.0, False), ("trades", 300.0, False),
                                ("quotes", 60.0, True)):
        df = load(table, data_dir)
        if df.is_empty():
            lines.append(f"[{table}] no rows yet")
            continue
        for sym in sorted(df["symbol"].unique().to_list()):
            d = df.filter(pl.col("symbol") == sym).sort("recv_ns")
            ts = d["recv_ns"].to_list()
            is_stock = "/" not in sym
            g = gaps(ts, gap_s)
            if is_stock:  # only care about silence inside 9:30-4:00 New York
                g = [x for x in g if in_stock_hours(x[0])]
            delay = ((d["recv_ns"] - d["exch_ns"]) / 1e6).quantile(0.5)
            line = (f"[{table}] {sym}: {len(d):,} rows, {fmt(ts[0])} -> {fmt(ts[-1])}, "
                    f"gaps>{gap_s:.0f}s: {len(g)}"
                    + (f" (longest {max(s for _, s in g):.0f}s)" if g else "")
                    + f", median feed delay {delay:.0f} ms")
            if table == "book":
                line += f", crossed books: {int(d['crossed'].sum())}"
            lines.append(line)
    events: list[dict[str, Any]] = []
    log = logs_dir / "recorder.jsonl"
    if log.exists():
        events = [json.loads(x) for x in log.read_text().splitlines() if x.strip()]
    disc = [e for e in events if e["kind"] == "disconnected"]
    lat = [e for e in events if e["kind"] == "latency"]
    lines.append(f"Disconnects: {len(disc)}")
    if lat:
        last = lat[-1]
        lines.append(f"Latency to Alpaca ({len(lat)} checks): p50 {last.get('p50_ms')} ms, "
                     f"p95 {last.get('p95_ms')} ms, p99 {last.get('p99_ms')} ms")
    alerts = [e for e in events if e.get("alert")]
    lines.append(f"Alerts: {len(alerts)}")
    for e in alerts[-10:]:
        lines.append(f"  {fmt(e['ts_ns'])} {e['kind']}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(report(ROOT / "data", ROOT / "logs"))
