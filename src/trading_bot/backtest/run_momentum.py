"""Experiment 4, momentum, day (1-minute) and swing (daily) on SPY, at $50 and $10,000,
next to the baselines. Writes reports/04_momentum.md.

Run: uv run python -m trading_bot.backtest.run_momentum
"""

from __future__ import annotations

import itertools

from trading_bot.backtest import experiment
from trading_bot.strategy.base import BarStrategy
from trading_bot.strategy.day_swing import Mode
from trading_bot.strategy.momentum import Momentum

GRID: dict[Mode, list[experiment.Params]] = {
    # (lookback, rise needed to buy)
    "day": list(itertools.product((15, 30, 60), (0.001, 0.0025, 0.005))),    # minutes
    "swing": list(itertools.product((5, 10, 20), (0.01, 0.02, 0.04))),       # trading days
}


def make(mode: Mode, p: experiment.Params, dollars: float) -> BarStrategy:
    return Momentum("SPY", p[0], p[1], dollars, mode)


def label(mode: Mode, p: experiment.Params) -> str:
    unit = "min" if mode == "day" else "days"
    return f"4 Momentum {mode} ({p[0]} {unit}, rise > {p[1]:.2%})"


if __name__ == "__main__":
    experiment.run("Experiment 4: momentum vs baselines (SPY 2016-2026, fake money)",
                   "04_momentum.md", make, GRID, label)
