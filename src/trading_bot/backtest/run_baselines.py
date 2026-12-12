"""Run the three baselines on saved SPY daily bars and write reports/baselines.md.

Run: uv run python -m trading_bot.backtest.run_baselines
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from trading_bot.backtest.report import card, render
from trading_bot.backtest.simulator import (
    Costs,
    SimConfig,
    SimResult,
    Simulator,
    to_symbol_bars,
)
from trading_bot.data.bars import load_bars, load_rates
from trading_bot.risk.manager import Limits
from trading_bot.strategy.base import SymbolBars
from trading_bot.strategy.baselines import BuyAndHold, Cash, CoinFlip

ROOT = Path(__file__).resolve().parents[3]


def setup() -> tuple[Costs, Limits, SimConfig, dict[str, Any]]:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    return (Costs.from_config(cfg["simulator"]), Limits.from_config(cfg["risk"]),
            SimConfig.from_config(cfg["simulator"]), cfg)


def with_sensitivity(make: Any, bars: dict[str, SymbolBars], costs: Costs, limits: Limits,
                     sc: SimConfig) -> tuple[SimResult, dict[str, SimResult]]:
    main = Simulator(costs, limits, sc).run(make(), bars)
    sens = {
        "slippage -50%": Simulator(replace(costs, slip_mult=0.5), limits, sc).run(make(), bars),
        "slippage +50%": Simulator(replace(costs, slip_mult=1.5), limits, sc).run(make(), bars),
        "latency x2": Simulator(costs, limits, replace(sc, fill_delay_bars=2 * sc.fill_delay_bars)
                                ).run(make(), bars),
    }
    return main, sens


def main() -> None:
    costs, limits, sc, cfg = setup()
    tick = cfg["simulator"]["tick"]
    bars = {"SPY": to_symbol_bars(load_bars("1Day", "SPY"), "SPY", "1Day")}
    tb = Simulator(costs, limits, sc, cash_rates=load_rates()).run(Cash("SPY"), bars)
    out = ["# Baselines (SPY daily bars, $50 fake account, all risk limits on)\n"]

    def one(make: Any, note: str = "") -> None:
        m, s = with_sensitivity(make, bars, costs, limits, sc)
        out.append(render(card(m, tick, 1, s, tb), note))

    one(lambda: BuyAndHold("SPY"))
    flips = [Simulator(costs, limits, replace(sc, seed=k)).run(CoinFlip("SPY", seed=k), bars).pnl
             for k in range(100)]
    one(lambda: CoinFlip("SPY", seed=0),
        f"Luck check: the same coin flip with 100 different seeds made profits from "
        f"${min(flips):+.2f} to ${max(flips):+.2f} (middle ${float(np.median(flips)):+.2f}).")
    out.append(render(card(tb, tick, 1, None, None),
                      "Never trades, so the trade and edge lines don't apply."))
    text = "\n".join(out)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "baselines.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
