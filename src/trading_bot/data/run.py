"""Starts the recorder + latency monitor together. Stop with Ctrl+C or `kill <pid in logs/recorder.pid>`."""

from __future__ import annotations

import asyncio
import os
import signal
import sys
import time
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from trading_bot.data.latency import latency_loop
from trading_bot.data.recorder import Handler, Log, ParquetSink, flusher, stream_feed

ROOT = Path(__file__).resolve().parents[3]


async def stop_after(hours: float, stop: asyncio.Event) -> None:
    """Stop at a wall-clock deadline (wall clock, so laptop sleep can't stretch the run)."""
    deadline = time.time() + hours * 3600
    while not stop.is_set():
        if time.time() >= deadline:
            stop.set()
            return
        try:
            await asyncio.wait_for(stop.wait(), timeout=5)
        except TimeoutError:
            pass


async def main(hours: float | None = None) -> None:
    load_dotenv(ROOT / ".env")
    cfg: dict[str, Any] = yaml.safe_load((ROOT / "config.yaml").read_text())
    rc, ac, sy = cfg["recorder"], cfg["alpaca"], cfg["symbols"]
    data_dir, logs_dir = ROOT / rc["data_dir"], ROOT / rc["logs_dir"]
    log = Log(logs_dir, "recorder")
    (logs_dir / "recorder.pid").write_text(str(os.getpid()))

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    handler = Handler(ParquetSink(data_dir), rc["book_levels"])
    crypto, stocks = sy["crypto"], sy["stocks"]
    log.event("start", crypto=crypto, stocks=stocks, hours=hours)
    extra = [stop_after(hours, stop)] if hours else []
    await asyncio.gather(
        *extra,
        stream_feed(
            "crypto",
            ac["crypto_stream"],
            {"trades": crypto, "orderbooks": crypto},
            handler,
            log,
            stop,
        ),
        stream_feed(
            "stocks", ac["stock_stream"], {"trades": stocks, "quotes": stocks}, handler, log, stop
        ),
        flusher(
            handler,
            log,
            data_dir,
            rc["flush_seconds"],
            int(rc["disk_cap_gb"] * 1e9),
            rc["disk_warn_fraction"],
            crypto,
            rc["crypto_silence_alert_seconds"],
            stop,
        ),
        latency_loop(
            ac["trading_url"], cfg["latency"]["every_seconds"], cfg["latency"]["window"], log, stop
        ),
    )
    log.event("stopped")


if __name__ == "__main__":
    # Optional: number of hours to run, e.g. `python -m trading_bot.data.run 24`
    asyncio.run(main(float(sys.argv[1]) if len(sys.argv) > 1 else None))
