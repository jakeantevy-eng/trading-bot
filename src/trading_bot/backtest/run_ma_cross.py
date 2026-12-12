"""Experiment 3, moving-average cross, day (1-minute bars) and swing (daily bars) versions,
on SPY, at $50 and $10,000, next to the baselines. Writes reports/03_ma_cross.md.

Run: uv run python -m trading_bot.backtest.run_ma_cross

Settings are picked using ONLY the first 70% of the years (train); the last 30% (test) is
never looked at when choosing, so it shows how the choice does on unseen data.
"""

from __future__ import annotations

import itertools
from functools import partial
from typing import Literal

from trading_bot.backtest.report import Card, card, render, table
from trading_bot.backtest.run_baselines import (
    BALANCES,
    ROOT,
    Row,
    baselines,
    for_balance,
    setup,
    with_sensitivity,
)
from trading_bot.backtest.simulator import SimResult, Simulator, regular_session, to_symbol_bars
from trading_bot.data.bars import load_bars
from trading_bot.strategy.base import SymbolBars
from trading_bot.strategy.ma_cross import MACross

GRID = {
    "day": list(itertools.product((5, 10, 20), (30, 60, 120))),     # minutes
    "swing": list(itertools.product((5, 10, 20), (30, 50, 100))),   # trading days
}


def main() -> None:
    costs, base_limits, base_sc, cfg = setup()
    tick = cfg["simulator"]["tick"]
    daily = {"SPY": to_symbol_bars(load_bars("1Day", "SPY"), "SPY", "1Day")}
    minute = {"SPY": to_symbol_bars(regular_session(load_bars("1Min", "SPY")), "SPY", "1Min")}
    data: dict[str, dict[str, SymbolBars]] = {"day": minute, "swing": daily}
    rows: list[Row] = []
    cards: list[str] = []
    for bal in BALANCES:
        brows, _, tb = baselines(bal, costs, base_limits, base_sc, tick, daily)
        rows += brows
        lim, sc = for_balance(base_limits, base_sc, bal)
        mode: Literal["day", "swing"]
        for mode in ("day", "swing"):
            bars = data[mode]
            tried: list[tuple[float, int, int, SimResult]] = []
            for fast, slow in GRID[mode]:
                r = Simulator(costs, lim, sc).run(
                    MACross("SPY", fast, slow, lim.max_position, mode), bars)
                tried.append((card(r, tick).train.sharpe, fast, slow, r))
                print(f"  ${bal:,.0f} {mode} {fast}/{slow}: train Sharpe {tried[-1][0]:.2f}",
                      flush=True)
            best = max(tried, key=lambda t: t[0])
            _, fast, slow, _ = best
            make = partial(MACross, "SPY", fast, slow, lim.max_position, mode)
            m, sens = with_sensitivity(make, bars, costs, lim, sc)
            label = f"3 MA cross {mode} ({fast}/{slow} {'min' if mode == 'day' else 'days'})"
            m.name = f"{label} — ${bal:,.0f}"
            c: Card = card(m, tick, len(GRID[mode]), sens, tb)
            rows.append((label, bal, c))
            grid = ", ".join(f"{f}/{s}: {sh:.2f}" for sh, f, s, _ in tried)
            cards.append(render(c, f"Train Sharpe of all {len(tried)} settings tried: {grid}. "
                                   f"Picked the best on train only."))
    text = ("# Experiment 3: moving-average cross vs baselines (SPY 2016-2026, fake money)\n\n"
            + table(rows) + "\n" + "\n".join(cards))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "03_ma_cross.md").write_text(text)
    print(table(rows))


if __name__ == "__main__":
    main()
