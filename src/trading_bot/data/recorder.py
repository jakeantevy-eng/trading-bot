"""Records live Alpaca market data (fake-money account keys, read-only data) to Parquet.

Crypto (BTC/USD, ETH/USD): trades + top-20 order book after every book change.
Stocks (SPY, QQQ, free IEX feed): trades + best bid/ask quotes.
Every row gets time.time_ns() at the moment it was received.
Run: uv run python -m trading_bot.data.run
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import polars as pl
import websockets

from trading_bot.data.book import OrderBook, parse_ts_ns

Row = dict[str, Any]


# ---------- logging + alerts ----------


class Log:
    """JSON-lines log, plus logs/alerts.log for anything a human must look at."""

    def __init__(self, logs_dir: Path, name: str) -> None:
        logs_dir.mkdir(parents=True, exist_ok=True)
        self.path = logs_dir / f"{name}.jsonl"
        self.alerts = logs_dir / "alerts.log"

    def event(self, kind: str, **fields: Any) -> None:
        rec = {"ts_ns": time.time_ns(), "kind": kind, **fields}
        with self.path.open("a") as f:
            f.write(json.dumps(rec) + "\n")

    def alert(self, kind: str, **fields: Any) -> None:
        self.event(kind, alert=True, **fields)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        with self.alerts.open("a") as f:
            f.write(f"{stamp} ALERT {kind} {json.dumps(fields)}\n")


# ---------- disk cap ----------


def dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def disk_status(used_bytes: int, cap_bytes: int, warn_fraction: float) -> str:
    """'ok', 'warn' (at or over warn_fraction of the cap) or 'full' (at or over the cap)."""
    if used_bytes >= cap_bytes:
        return "full"
    if used_bytes >= warn_fraction * cap_bytes:
        return "warn"
    return "ok"


# ---------- Parquet writer ----------


def safe_symbol(symbol: str) -> str:
    return symbol.replace("/", "-")


def utc_date(ns: int) -> str:
    return datetime.fromtimestamp(ns / 1e9, tz=timezone.utc).strftime("%Y-%m-%d")


@dataclass
class ParquetSink:
    """Buffers rows and writes data/<table>/symbol=<S>/date=<YYYY-MM-DD>/part-<ns>.parquet."""

    root: Path
    buffers: dict[tuple[str, str, str], list[Row]] = field(
        default_factory=lambda: defaultdict(list)
    )

    def add(self, table: str, row: Row) -> None:
        key = (table, safe_symbol(str(row["symbol"])), utc_date(int(row["recv_ns"])))
        self.buffers[key].append(row)

    def pending(self) -> int:
        return sum(len(v) for v in self.buffers.values())

    def flush(self) -> int:
        written = 0
        for (table, sym, date), rows in list(self.buffers.items()):
            if not rows:
                continue
            folder = self.root / table / f"symbol={sym}" / f"date={date}"
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / f".part-{time.time_ns()}.tmp"
            pl.DataFrame(rows).write_parquet(tmp, compression="zstd")
            tmp.rename(folder / tmp.name.replace(".tmp", ".parquet").lstrip("."))
            written += len(rows)
        self.buffers.clear()
        return written


# ---------- turning messages into rows ----------


@dataclass
class Handler:
    sink: ParquetSink
    levels: int
    books: dict[str, OrderBook] = field(default_factory=dict)
    last_msg_ns: dict[str, int] = field(default_factory=dict)
    crossed_count: int = 0

    def handle(self, msg: dict[str, Any], recv_ns: int) -> None:
        kind = msg.get("T")
        sym = msg.get("S")
        if sym is None or kind not in ("t", "q", "o"):
            return
        self.last_msg_ns[sym] = recv_ns
        exch_ns = parse_ts_ns(msg["t"])
        if kind == "t":
            self.sink.add(
                "trades",
                {
                    "recv_ns": recv_ns,
                    "exch_ns": exch_ns,
                    "symbol": sym,
                    "price": float(msg["p"]),
                    "size": float(msg["s"]),
                    "trade_id": int(msg.get("i", 0)),
                    "taker_side": str(msg.get("tks", "")),
                },
            )
        elif kind == "q":
            self.sink.add(
                "quotes",
                {
                    "recv_ns": recv_ns,
                    "exch_ns": exch_ns,
                    "symbol": sym,
                    "bid_px": float(msg["bp"]),
                    "bid_sz": float(msg["bs"]),
                    "ask_px": float(msg["ap"]),
                    "ask_sz": float(msg["as"]),
                },
            )
        else:
            book = self.books.setdefault(sym, OrderBook())
            book.apply(msg)
            if not book.ready:
                return  # never record a book we only partly know
            crossed = book.crossed()
            self.crossed_count += int(crossed)
            bp, bs, ap, as_ = book.top(self.levels)
            self.sink.add(
                "book",
                {
                    "recv_ns": recv_ns,
                    "exch_ns": exch_ns,
                    "symbol": sym,
                    "is_snapshot": bool(msg.get("r", False)),
                    "crossed": crossed,
                    "bid_px": bp,
                    "bid_sz": bs,
                    "ask_px": ap,
                    "ask_sz": as_,
                },
            )


# ---------- the live connection ----------


async def stream_feed(
    name: str,
    url: str,
    subscribe: dict[str, list[str]],
    handler: Handler,
    log: Log,
    stop: asyncio.Event,
) -> None:
    """Connect, log in, subscribe, record. Reconnects forever (waits 1s, 2s, 4s ... max 30s)."""
    key, secret = os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"]
    backoff = 1.0
    while not stop.is_set():
        try:
            async with websockets.connect(url, max_size=2**24, ping_interval=20) as ws:
                await ws.recv()  # "connected"
                await ws.send(json.dumps({"action": "auth", "key": key, "secret": secret}))
                auth = json.loads(await ws.recv())
                if not any(m.get("msg") == "authenticated" for m in auth):
                    log.alert("auth_failed", feed=name, reply=auth)
                    raise ConnectionError(f"auth failed: {auth}")
                await ws.send(json.dumps({"action": "subscribe", **subscribe}))
                # A fresh connection means fresh full books arrive; drop old ones.
                for sym in subscribe.get("orderbooks", []):
                    handler.books.pop(sym, None)
                log.event("connected", feed=name)
                backoff = 1.0
                while not stop.is_set():
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    except TimeoutError:
                        continue
                    recv_ns = time.time_ns()
                    for msg in json.loads(raw):
                        if msg.get("T") == "error":
                            log.alert("feed_error", feed=name, msg=msg)
                        elif msg.get("T") == "subscription":
                            log.event("subscribed", feed=name, msg=msg)
                        else:
                            handler.handle(msg, recv_ns)
        except Exception as exc:  # noqa: BLE001 - any failure means reconnect
            if stop.is_set():
                break
            log.alert("disconnected", feed=name, error=repr(exc), retry_in_s=backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)


async def flusher(
    handler: Handler,
    log: Log,
    data_dir: Path,
    every_s: float,
    cap_bytes: int,
    warn_fraction: float,
    crypto_symbols: list[str],
    silence_s: float,
    stop: asyncio.Event,
) -> None:
    """Every few seconds: write to disk, check disk cap, check crypto hasn't gone quiet."""
    warned = False
    silent: set[str] = set()
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=every_s)
        except TimeoutError:
            pass
        n = handler.sink.flush()
        used = dir_size_bytes(data_dir)
        status = disk_status(used, cap_bytes, warn_fraction)
        log.event("flush", rows=n, disk_gb=round(used / 1e9, 3), crossed=handler.crossed_count)
        if status == "warn" and not warned:
            log.alert("disk_80_percent", disk_gb=round(used / 1e9, 2))
            warned = True
        if status == "full":
            log.alert("disk_full_stopping", disk_gb=round(used / 1e9, 2))
            stop.set()
        now = time.time_ns()
        for sym in crypto_symbols:
            last = handler.last_msg_ns.get(sym)
            quiet = last is None or (now - last) / 1e9 > silence_s
            if quiet and sym not in silent and last is not None:
                log.alert("crypto_silent", symbol=sym, seconds=round((now - last) / 1e9))
                silent.add(sym)
            elif not quiet:
                silent.discard(sym)
