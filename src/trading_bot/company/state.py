"""Facts for Quinn's "State of trading" note: real numbers only, from the bot's own files.

    uv run python -m trading_bot.company.state     # prints the facts as JSON
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from trading_bot.company.roles import ROOT
from trading_bot.company.scoreboard import swift_daily
from trading_bot.execution.daily_report import read as read_results
from trading_bot.strategy.base import NY

RESULTS = ROOT / "reports" / "daily" / "results.csv"
ACCOUNT = 100_000.0   # the paper account the bot trades (all strategies share it)
LEDGER = ROOT / "data" / "paper.sqlite"


def exposure(fills: list[tuple[int, str, str, int, float, float]]) -> dict[str, tuple[float, float]]:
    """Per day: (time-weighted average $ held, peak $ held) during 9:30-4:00, from the fills.
    fills = (ts_ns, strategy, symbol, side, qty, price), oldest first."""
    by_day: dict[str, list[tuple[int, str, str, int, float, float]]] = defaultdict(list)
    for f in fills:
        by_day[datetime.fromtimestamp(f[0] / 1e9, NY).date().isoformat()].append(f)
    out = {}
    for day, fs in by_day.items():
        d = datetime.fromisoformat(day).replace(tzinfo=NY)
        t0, t1 = d.replace(hour=9, minute=30).timestamp(), d.replace(hour=16).timestamp()
        pos: dict[tuple[str, str], float] = defaultdict(float)
        px: dict[str, float] = {}
        area, peak, last_t, gross = 0.0, 0.0, t0, 0.0
        for ts, strat, sym, side, qty, price in fs:
            t = min(max(ts / 1e9, t0), t1)
            area += gross * (t - last_t)
            last_t = t
            pos[(strat, sym)] += side * qty
            px[sym] = price
            gross = sum(abs(q) * px[s] for (_, s), q in pos.items())
            peak = max(peak, gross)
        area += gross * (t1 - last_t)
        out[day] = (area / (t1 - t0), peak)
    return out


def facts(spy_closes: dict[str, float] | None = None, path: Path = RESULTS,
          ledger: Path = LEDGER) -> dict[str, Any]:
    rows = read_results(path)
    days = sorted({r["day"] for r in rows})
    daily = swift_daily(rows)
    total_usd = sum(float(r["day_pnl"]) for r in rows)
    per: dict[str, float] = defaultdict(float)
    for r in rows:
        per[r["strategy"]] += float(r["day_pnl"])
    fills: list[tuple[int, str, str, int, float, float]] = []
    if ledger.exists():
        db = sqlite3.connect(f"file:{ledger}?mode=ro", uri=True)
        try:
            fills = [(int(t), s, sym, int(sd), float(q), float(p)) for t, s, sym, sd, q, p in
                     db.execute("SELECT ts_ns, strategy, symbol, side, filled_qty, avg_price FROM "
                                "orders WHERE filled_qty > 0 ORDER BY ts_ns")]
        finally:
            db.close()
    orders = defaultdict(int)
    for f in fills:
        orders[f[1]] += 1
    exp = exposure(fills)
    balance = {d: sum(float(r["start_balance"]) for r in rows if r["day"] == d) for d in days}
    used = [exp[d][0] / balance[d] for d in days if d in exp and balance[d]]
    spy = None
    if spy_closes and days:
        before = [d for d in sorted(spy_closes) if d < days[0]]
        if before and days[-1] in spy_closes:
            spy = spy_closes[days[-1]] / spy_closes[before[-1]] - 1
    total_pct = total_usd / ACCOUNT          # vs the whole $100k account (honest, simple)
    avg_daily = (1 + total_pct) ** (1 / len(days)) - 1 if days else 0.0
    return {
        "first_day": days[0] if days else None, "last_day": days[-1] if days else None,
        "trading_days": len(days), "total_usd": round(total_usd, 2),
        "total_pct": total_pct, "account": ACCOUNT, "avg_day_usd": round(total_usd / len(days), 2) if days else 0,
        "avg_day_pct": avg_daily, "spy_same_days_pct": spy,
        "if_it_held_one_year_pct": (1 + avg_daily) ** 252 - 1,
        "avg_share_of_money_in_trades": sum(used) / len(used) if used else 0.0,
        "peak_dollars_in_trades": round(max((e[1] for e in exp.values()), default=0.0), 2),
        "balance_note": "Mon Dec 14 used the old $50-per-strategy limits; from Tue each "
                        "strategy had about $8,300 of the $100k.",
        "by_strategy": sorted(({"strategy": s, "usd": round(v, 2), "filled_orders": orders[s]}
                               for s, v in per.items()), key=lambda x: -x["usd"]),
        "total_filled_orders": len(fills),
        "daily": [{"day": d, "pct": daily.get(d, 0.0), "usd": round(sum(
            float(r["day_pnl"]) for r in rows if r["day"] == d), 2)} for d in days],
    }


def main() -> int:
    from trading_bot.dashboard.data import spy_daily_closes
    try:
        closes = spy_daily_closes()
    except Exception:  # noqa: BLE001
        closes = {}
    print(json.dumps(facts(closes), indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
