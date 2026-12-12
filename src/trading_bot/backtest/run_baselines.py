"""Run the baselines on saved SPY daily bars at a $50 and a $10,000 pretend balance and
write reports/baselines.md.

Run: uv run python -m trading_bot.backtest.run_baselines
Dollar risk limits grow with the balance (x200 at $10,000); percentages stay the same.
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


def setup() -> tuple[Costs, Limits, SimConfig, dict[str, Any]]:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    return (Costs.from_config(cfg["simulator"]), Limits.from_config(cfg["risk"]),
            SimConfig.from_config(cfg["simulator"]), cfg)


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


def main() -> None:
    costs, base_limits, base_sc, cfg = setup()
    tick = cfg["simulator"]["tick"]
    bars = {"SPY": to_symbol_bars(load_bars("1Day", "SPY"), "SPY", "1Day")}
    rows: list[tuple[str, float, Card]] = []
    cards: list[str] = []
    for bal in BALANCES:
        lim = base_limits.scaled(bal / BASE_BALANCE)
        sc = replace(base_sc, start_cash=bal)
        size = lim.max_position
        tb = Simulator(costs, lim, sc, cash_rates=load_rates()).run(Cash("SPY"), bars)

        def one(label: str, make: Callable[[], BarStrategy], limits: Limits, note: str = "",
                lim: Limits = lim, sc: SimConfig = sc, tb: SimResult = tb) -> None:
            m, s = with_sensitivity(make, bars, costs, limits, sc)
            m.name = f"{label} — ${sc.start_cash:,.0f}"
            c = card(m, tick, 1, s, tb)
            rows.append((label, sc.start_cash, c))
            cards.append(render(c, note))

        one("1 Buy and hold SPY (benchmark, no loss limits)",
            partial(BuyAndHold, "SPY", size), lim.without_loss_limits())
        one("1 Buy and hold SPY (with limits)", partial(BuyAndHold, "SPY", size), lim)
        flips = [Simulator(costs, lim, replace(sc, seed=k)).run(CoinFlip("SPY", size, k), bars).pnl
                 for k in range(100)]
        one("2 Coin flip SPY (seed 0)", partial(CoinFlip, "SPY", size, 0), lim,
            f"Luck check: the same coin flip with 100 different seeds made "
            f"${min(flips):+,.2f} to ${max(flips):+,.2f} (middle ${float(np.median(flips)):+,.2f}).")
        tb.name = f"B Cash in T-bills — ${bal:,.0f}"
        c = card(tb, tick, 1, None, None)
        rows.append(("B Cash in T-bills", bal, c))
        cards.append(render(c, "Never trades. Its Sharpe is meaningless: cash never goes down."))
    text = ("# Baselines: SPY daily bars 2016-2026, fake money, risk limits scaled to balance\n\n"
            + table(rows) + "\n" + "\n".join(cards))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "baselines.md").write_text(text)
    print(table(rows))


if __name__ == "__main__":
    main()
