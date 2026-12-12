"""Experiment 5, opening-range breakout, day trade on SPY 1-minute bars, at $50 and
$10,000, next to the baselines. Writes reports/05_orb.md.

Run: uv run python -m trading_bot.backtest.run_orb
"""

from __future__ import annotations

import itertools

from trading_bot.backtest import experiment
from trading_bot.strategy.base import BarStrategy
from trading_bot.strategy.day_swing import Mode
from trading_bot.strategy.orb import OpeningRangeBreakout

GRID: dict[Mode, list[experiment.Params]] = {
    # (opening-range minutes, stop)
    "day": list(itertools.product((5, 15, 30), ("low", "mid"))),
}


def make(mode: Mode, p: experiment.Params, dollars: float) -> BarStrategy:
    return OpeningRangeBreakout("SPY", p[0], p[1], dollars)


def label(mode: Mode, p: experiment.Params) -> str:
    return f"5 ORB day ({p[0]} min range, stop at range {p[1]})"


if __name__ == "__main__":
    experiment.run("Experiment 5: opening-range breakout vs baselines (SPY 2016-2026, fake money)",
                   "05_orb.md", make, GRID, label)
