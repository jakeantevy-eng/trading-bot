import numpy as np
import pytest
from test_simulator import Script, daily, sim

from trading_bot.backtest.report import (
    card,
    deflated_sharpe,
    max_drawdown,
    render,
    round_trips,
    sharpe,
)
from trading_bot.backtest.simulator import Fill


def test_round_trip_gross_and_costs() -> None:
    fills = [
        Fill(1, "SPY", 0.1, 100.0, 100.1, 0.0),
        Fill(2, "SPY", 0.1, 110.0, 110.1, 0.0),
        Fill(3, "SPY", -0.2, 120.0, 119.9, 0.01),
    ]
    [t] = round_trips(fills)
    assert t.gross == pytest.approx(0.2 * 120 - 0.1 * 100 - 0.1 * 110)
    assert t.cost == pytest.approx(0.01 + 0.01 + 0.02 + 0.01)
    assert t.peak_qty == pytest.approx(0.2)


def test_open_position_is_not_a_finished_trade() -> None:
    assert round_trips([Fill(1, "SPY", 0.1, 100.0, 100.0, 0.0)]) == []


def test_drawdown_and_sharpe() -> None:
    dd, frac = max_drawdown(np.array([50.0, 60.0, 45.0, 70.0]))
    assert dd == 15.0 and frac == pytest.approx(0.25)
    assert sharpe(np.array([0.01, 0.01]), 252) == 0.0  # no variation
    assert sharpe(np.array([0.01, -0.01, 0.01, -0.01]), 252) == pytest.approx(0.0)


def test_deflated_sharpe_falls_as_more_settings_are_tried() -> None:
    rng = np.random.default_rng(0)
    rets = rng.normal(0.0005, 0.01, 1000)
    one, many = deflated_sharpe(rets, 1), deflated_sharpe(rets, 1000)
    assert 0 < many < one < 1


def test_card_end_to_end_on_rising_prices() -> None:
    bars = {"SPY": daily("SPY", list(np.linspace(100, 150, 60)))}
    main = sim().run(Script({1: {"SPY": 10.0}}), bars)
    tb = sim().run(Script({}), bars)
    c = card(main, tick=0.01, sens={"slippage +50%": main, "latency x2": main}, tbill=tb)
    assert c.full.pnl == pytest.approx(main.pnl)
    assert c.trades == 1 and c.win_rate == 1.0 and c.edge_ok and c.sens_ok
    assert c.train.end < c.test.start
    text = render(c)
    assert "Edge test" in text and "PASS" in text and "beats it" in text
