"""Runs one experiment the standard way, next to the baselines (fake money):
- day trades on SPY 1-minute bars (9:30-4 only; swing versions on daily bars are kept
  for the LATER list but not run now);
- at $50 and $10,000;
- every setting in the grid is tried, the best is picked on the first 70% of the years
  (train) only, and the last 30% (test) shows how that pick does on unseen data;
- the pick gets the full report card, with the number of settings tried.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Any

from trading_bot.backtest.report import card, render, table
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
from trading_bot.strategy.base import BarStrategy, SymbolBars
from trading_bot.strategy.day_swing import Mode

Params = tuple[Any, ...]
# make(mode, params, dollars) -> strategy
Maker = Callable[[Mode, Params, float], BarStrategy]


def run(title: str, out_name: str, make: Maker, grid: Mapping[Mode, Sequence[Params]],
        label: Callable[[Mode, Params], str]) -> str:
    costs, base_limits, base_sc, cfg = setup()
    tick = cfg["simulator"]["tick"]
    daily = {"SPY": to_symbol_bars(load_bars("1Day", "SPY"), "SPY", "1Day")}
    minute = {"SPY": to_symbol_bars(regular_session(load_bars("1Min", "SPY")), "SPY", "1Min")}
    data: dict[Mode, dict[str, SymbolBars]] = {"day": minute, "swing": daily}
    rows: list[Row] = []
    cards: list[str] = []
    for bal in BALANCES:
        brows, _, tb = baselines(bal, costs, base_limits, base_sc, tick, daily)
        rows += brows
        lim, sc = for_balance(base_limits, base_sc, bal)
        for mode in grid:
            bars = data[mode]
            tried: list[tuple[float, Params]] = []
            for p in grid[mode]:
                r: SimResult = Simulator(costs, lim, sc).run(make(mode, p, lim.max_position), bars)
                tried.append((card(r, tick).train.sharpe, p))
                print(f"  ${bal:,.0f} {label(mode, p)}: train Sharpe {tried[-1][0]:.2f}",
                      flush=True)
            _, best = max(tried, key=lambda t: t[0])
            m, sens = with_sensitivity(partial(make, mode, best, lim.max_position), bars,
                                       costs, lim, sc)
            name = label(mode, best)
            m.name = f"{name} — ${bal:,.0f}"
            c = card(m, tick, len(grid[mode]), sens, tb)
            rows.append((name, bal, c))
            all_ = ", ".join(f"{label(mode, p)}: {sh:.2f}" for sh, p in tried)
            cards.append(render(c, f"Train Sharpe of all {len(tried)} settings tried: {all_}. "
                                   "Picked the best on train only."))
    text = f"# {title}\n\n" + table(rows) + "\n" + "\n".join(cards)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / out_name).write_text(text)
    print(table(rows))
    return text
