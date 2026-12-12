"""Experiment 3, moving-average cross, day (1-minute) and swing (daily) on SPY, at $50 and
$10,000, next to the baselines. Writes reports/03_ma_cross.md.

Run: uv run python -m trading_bot.backtest.run_ma_cross
"""

from __future__ import annotations

import itertools

from trading_bot.backtest import experiment
from trading_bot.strategy.base import BarStrategy
from trading_bot.strategy.day_swing import Mode
from trading_bot.strategy.ma_cross import MACross

GRID: dict[Mode, list[experiment.Params]] = {
    "day": list(itertools.product((5, 10, 20), (30, 60, 120))),     # minutes
    "swing": list(itertools.product((5, 10, 20), (30, 50, 100))),   # trading days
}


def make(mode: Mode, p: experiment.Params, dollars: float) -> BarStrategy:
    return MACross("SPY", p[0], p[1], dollars, mode)


def label(mode: Mode, p: experiment.Params) -> str:
    return f"3 MA cross {mode} ({p[0]}/{p[1]} {'min' if mode == 'day' else 'days'})"


if __name__ == "__main__":
    experiment.run("Experiment 3: moving-average cross vs baselines (SPY 2016-2026, fake money)",
                   "03_ma_cross.md", make, GRID, label)
