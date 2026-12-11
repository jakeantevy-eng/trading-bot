"""Measures round-trip time to Alpaca's paper trading server every 60s; logs p50/p95/p99."""

from __future__ import annotations

import asyncio
import os
import time
import urllib.request
from collections import deque

import numpy as np

from trading_bot.data.recorder import Log


def percentiles(samples_ms: list[float]) -> dict[str, float]:
    if not samples_ms:
        return {}
    arr = np.asarray(samples_ms)
    return {
        "p50_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "p99_ms": round(float(np.percentile(arr, 99)), 2),
    }


def measure_once(base_url: str, timeout_s: float = 10.0) -> float:
    """One read-only request (the market clock). Returns milliseconds."""
    req = urllib.request.Request(
        f"{base_url}/v2/clock",
        headers={
            "APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
            "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"],
        },
    )
    start = time.perf_counter_ns()
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        resp.read()
    return (time.perf_counter_ns() - start) / 1e6


async def latency_loop(
    base_url: str, every_s: float, window: int, log: Log, stop: asyncio.Event
) -> None:
    samples: deque[float] = deque(maxlen=window)
    while not stop.is_set():
        try:
            ms = await asyncio.to_thread(measure_once, base_url)
            samples.append(ms)
            log.event("latency", rtt_ms=round(ms, 2), n=len(samples), **percentiles(list(samples)))
        except Exception as exc:  # noqa: BLE001
            log.alert("latency_check_failed", error=repr(exc))
        try:
            await asyncio.wait_for(stop.wait(), timeout=every_s)
        except TimeoutError:
            pass
