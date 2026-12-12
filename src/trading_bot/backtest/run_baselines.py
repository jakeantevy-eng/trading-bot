"""Run the baselines on saved SPY daily bars at a $50 and a $10,000 pretend balance and
write reports/baselines.md.

Run: uv run python -m trading_bot.backtest.run_baselines
Dollar risk limits grow with the balance (x200 at $10,000); percentages stay the same.
Buy and hold SPY is the benchmark: 100% in SPY, no risk limits.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from trading_bot.backtest.report import Card, card, render, table
from trading_bot.backtest.simulator import (
    Costs,
    SimConfig,
    SimResult,
    Simulator,
    to_symbol_bars,
)
from trading_bot.data.bars import load_bars, load_rates
from trading_bot.risk.manager import Limits
from trading_bot.strategy.base import BarStrategy, SymbolBars
from trading_bot.strategy.baselines import BuyAndHold, Cash, CoinFlip

ROOT = Path(__file__).resolve().parents[3]
BALANCES = (50.0, 10_000.0)
BASE_BALANCE = 50.0  # the risk limits in config.yaml are sized for $50
Row = tuple[str, float, Card]


def setup() -> tuple[Costs, Limits, SimConfig, dict[str, Any]]:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    return (Costs.from_config(cfg["simulator"]), Limits.from_config(cfg["risk"]),
            SimConfig.from_config(cfg["simulator"]), cfg)


def for_balance(limits: Limits, sc: SimConfig, bal: float) -> tuple[Limits, SimConfig]:
    return limits.scaled(bal / BASE_BALANCE), replace(sc, start_cash=bal)


def with_sensitivity(make: Callable[[], BarStrategy], bars: dict[str, SymbolBars],
                     costs: Costs, limits: Limits, sc: SimConfig
                     ) -> tuple[SimResult, dict[str, SimResult]]:
    main = Simulator(costs, limits, sc).run(make(), bars)
    sens = {
        "slippage -50%": Simulator(replace(costs, slip_mult=0.5), limits, sc).run(make(), bars),
        "slippage +50%": Simulator(replace(costs, slip_mult=1.5), limits, sc).run(make(), bars),
        "latency x2": Simulator(costs, limits, replace(sc, fill_delay_bars=2 * sc.fill_delay_bars)
                                ).run(make(), bars),
    }
    return main, sens


def baselines(bal: float, costs: Costs, base_limits: Limits, base_sc: SimConfig, tick: float,
              bars: dict[str, SymbolBars]) -> tuple[list[Row], list[str], SimResult]:
    lim, sc = for_balance(base_limits, base_sc, bal)
    tb = Simulator(costs, lim, sc, cash_rates=load_rates()).run(Cash("SPY"), bars)
    rows: list[Row] = []
    cards: list[str] = []

    def one(label: str, make: Callable[[], BarStrategy], limits: Limits, note: str = "") -> None:
        m, s = with_sensitivity(make, bars, costs, limits, sc)
        m.name = f"{label} — ${bal:,.0f}"
        c = card(m, tick, 1, s, tb)
        rows.append((label, bal, c))
        cards.append(render(c, note))

    one("1 Buy and hold SPY (benchmark: 100% in, no limits)",
        partial(BuyAndHold, "SPY", bal), lim.benchmark())
    size = lim.max_position
    flips = [Simulator(costs, lim, replace(sc, seed=k)).run(CoinFlip("SPY", size, k), bars).pnl
             for k in range(100)]
    one("2 Coin flip SPY (seed 0)", partial(CoinFlip, "SPY", size, 0), lim,
        f"Luck check: the same coin flip with 100 different seeds made "
        f"${min(flips):+,.2f} to ${max(flips):+,.2f} (middle ${float(np.median(flips)):+,.2f}).")
    tb.name = f"B Cash in T-bills — ${bal:,.0f}"
    c = card(tb, tick, 1, None, None)
    rows.append(("B Cash in T-bills", bal, c))
    cards.append(render(c, "Never trades. Its Sharpe is meaningless: cash never goes down."))
    return rows, cards, tb


def main() -> None:
    costs, base_limits, base_sc, cfg = setup()
    tick = cfg["simulator"]["tick"]
    bars = {"SPY": to_symbol_bars(load_bars("1Day", "SPY"), "SPY", "1Day")}
    rows: list[Row] = []
    cards: list[str] = []
    for bal in BALANCES:
        r, c, _ = baselines(bal, costs, base_limits, base_sc, tick, bars)
        rows += r
        cards += c
    text = ("# Baselines: SPY daily bars 2016-2026, fake money, risk limits scaled to balance\n\n"
            + table(rows) + "\n" + "\n".join(cards))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "baselines.md").write_text(text)
    print(table(rows))


if __name__ == "__main__":
    main()
