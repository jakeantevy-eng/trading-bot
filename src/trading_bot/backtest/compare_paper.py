"""Phase 4 check: one day of live PAPER trades vs what the simulator predicts for the same day.

    uv run python -m trading_bot.backtest.compare_paper 2026-12-14

For every strategy in config.yaml (same settings, same per-strategy limits) the simulator
replays that day twice: on SIP prices (all US exchanges, what the backtests use) and on IEX
prices (the one exchange the live bot sees). Live numbers come from data/paper.sqlite.
Day profit = money in minus money out for the day (every strategy starts and ends flat).
Writes reports/paper_vs_sim_<day>.md.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

import polars as pl

from trading_bot.backtest.run_baselines import ROOT, setup
from trading_bot.backtest.simulator import SimResult, Simulator, regular_session, to_symbol_bars
from trading_bot.data.bars import barset_to_frame, tidy
from trading_bot.risk.manager import Limits
from trading_bot.strategy.base import NY


@dataclass
class Side:
    pnl: float = 0.0
    orders: int = 0
    buys: int = 0
    first_buy: str = ""


def day_ns(day: str) -> tuple[int, int]:
    d = date.fromisoformat(day)
    start = datetime(d.year, d.month, d.day, tzinfo=NY)
    return int(start.timestamp() * 1e9), int((start + timedelta(days=1)).timestamp() * 1e9)


def hhmm(ns: int) -> str:
    return datetime.fromtimestamp(ns / 1e9, tz=NY).strftime("%H:%M")


def from_sim(r: SimResult, day: str) -> Side:
    lo, hi = day_ns(day)
    s = Side()
    for f in r.fills:
        if lo <= f.ns < hi:
            s.pnl += -f.qty * f.price - f.fee
            s.orders += 1
            if f.qty > 0:
                s.buys += 1
                s.first_buy = s.first_buy or hhmm(f.ns)
    return s


def from_ledger(db: Path, day: str) -> dict[str, Side]:
    lo, hi = day_ns(day)
    out: dict[str, Side] = {}
    rows = sqlite3.connect(db).execute(
        "SELECT strategy, ts_ns, side, filled_qty, avg_price FROM orders "
        "WHERE ts_ns >= ? AND ts_ns < ? ORDER BY ts_ns", (lo, hi)).fetchall()
    for label, ts, side, qty, px in rows:
        s = out.setdefault(label, Side())
        s.pnl += -side * (qty or 0.0) * (px or 0.0)
        s.orders += 1
        if side > 0:
            s.buys += 1
            s.first_buy = s.first_buy or hhmm(ts)
    return out


def download(day: str, feed_name: str) -> pl.DataFrame:  # pragma: no cover - network
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    c = StockHistoricalDataClient(os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"])
    d = date.fromisoformat(day)
    req = StockBarsRequest(symbol_or_symbols="SPY", timeframe=TimeFrame.Minute,
                           start=datetime(d.year, d.month, d.day, 9, tzinfo=NY) - timedelta(days=5),
                           # same 5-day warm-up the live bot gets at 9:00 AM
                           end=datetime(d.year, d.month, d.day, 16, 1, tzinfo=NY),
                           feed=DataFeed[feed_name], adjustment=Adjustment.RAW)
    return regular_session(tidy(barset_to_frame(c.get_stock_bars(req), "SPY")))


def compare(day: str, strategy_limits: Limits, start_cash: float) -> str:  # pragma: no cover
    from trading_bot.execution.paper_runner import make_strategy

    costs, _, sc, cfg = setup()
    sc = replace(sc, start_cash=start_cash)
    bars = {feed: {"SPY": to_symbol_bars(download(day, feed), "SPY", "1Min")}
            for feed in ("SIP", "IEX")}
    live = from_ledger(ROOT / "data" / "paper.sqlite", day)
    lines = [f"# Paper vs simulator, {day}", "",
             ("data: day profit in dollars per strategy (fake money). Simulator = each strategy "
              f"alone, per-strategy limits (${strategy_limits.max_position:,.0f} max), "
              "next-minute fills with spread, slippage, fees and 1% random rejects."), "",
             ("| strategy | live $ | sim SIP $ | sim IEX $ | live orders | sim SIP orders "
              "| live 1st buy | sim SIP 1st buy |"), "|---|---|---|---|---|---|---|---|"]
    tot = {"live": 0.0, "SIP": 0.0, "IEX": 0.0}
    for s in cfg["paper"]["strategies"]:
        if s.get("short") or s["kind"] in ("news", "options_orb"):  # not in the simulator yet
            lv = live.get(s["label"], Side())
            lines.append(f"| {s['label']} | {lv.pnl:+.4f} | not simulated yet | | {lv.orders} "
                         "| | | |")
            continue
        sims: dict[str, Side] = {}
        for feed, b in bars.items():
            strat = make_strategy(s, "SPY", strategy_limits.max_position)
            sims[feed] = from_sim(Simulator(costs, strategy_limits, sc).run(strat, b), day)
        lv = live.get(s["label"], Side())
        tot["live"] += lv.pnl
        tot["SIP"] += sims["SIP"].pnl
        tot["IEX"] += sims["IEX"].pnl
        lines.append(f"| {s['label']} | {lv.pnl:+.4f} | {sims['SIP'].pnl:+.4f} | "
                     f"{sims['IEX'].pnl:+.4f} | {lv.orders} | {sims['SIP'].orders} | "
                     f"{lv.first_buy or '-'} | {sims['SIP'].first_buy or '-'} |")
    gap = abs(tot["live"] - tot["SIP"]) / max(abs(tot["SIP"]), 1e-9)
    lines += [(f"| **total** | **{tot['live']:+.4f}** | **{tot['SIP']:+.4f}** | "
               f"**{tot['IEX']:+.4f}** | | | | |"), "",
              (f"Gap live vs simulator (SIP): {gap:.0%} of the simulator's profit "
               "(CLAUDE.md Phase 4: over 30% = stop and diagnose).")]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> None:  # pragma: no cover
    from trading_bot.execution.paper_runner import paper_limits

    _, old, _, cfg = setup()
    day = argv[1]
    if day < "2026-12-15":  # the limits in force that day: each strategy had $50, $20 max
        lim, cash = old, 50.0
    else:
        start = json.loads((ROOT / "data" / "paper_state.json").read_text())["start_equity"]
        lim, _, cash = paper_limits(cfg, start)
    text = compare(day, lim, cash)
    out = ROOT / "reports" / f"paper_vs_sim_{day}.md"
    out.write_text(text)
    print(text)
    print(f"Saved {out}")


if __name__ == "__main__":  # pragma: no cover
    main(sys.argv)
