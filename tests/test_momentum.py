from datetime import UTC, datetime, timedelta

import polars as pl
import pytest
from test_ma_cross import minute_bars
from test_simulator import daily, sim

from trading_bot.backtest.simulator import to_symbol_bars
from trading_bot.strategy.day_swing import ny_minute
from trading_bot.strategy.momentum import Momentum


def test_buys_on_strong_rise_and_sells_when_it_turns_down() -> None:
    prices = [100.0] * 5 + [101, 102, 103, 104, 103, 102, 101, 100, 100, 100]
    r = sim().run(Momentum("SPY", 3, 0.01, 20.0, "swing"), {"SPY": daily("SPY", prices)})
    buys = [f for f in r.fills if f.qty > 0]
    sells = [f for f in r.fills if f.qty < 0]
    assert buys and sells
    assert sells[0].ref_price < 104  # got out after the turn, before the final close-out


def test_small_rise_below_threshold_does_nothing() -> None:
    prices = [100.0 + 0.01 * i for i in range(30)]
    r = sim().run(Momentum("SPY", 5, 0.01, 20.0, "swing"), {"SPY": daily("SPY", prices)})
    assert r.fills == []


def test_swing_sells_after_10_days_and_waits_for_signal_to_reset() -> None:
    prices = [100.0 * 1.01**i for i in range(40)]  # rises every day: signal always on
    s = Momentum("SPY", 3, 0.005, 20.0, "swing")
    r = sim().run(s, {"SPY": daily("SPY", prices)})
    first_sell = next(f for f in r.fills if f.qty < 0)
    first_buy = r.fills[0]
    assert (first_sell.ns - first_buy.ns) / 86400e9 <= 11
    later_buys = [f for f in r.fills if f.qty > 0 and f.ns > first_sell.ns]
    assert later_buys == []  # signal never switched off, so no re-entry


def test_day_version_never_holds_overnight() -> None:
    start = datetime(2024, 1, 2, 14, 30, tzinfo=UTC)
    up = [100.0] * 10 + [100.0 + 0.1 * i for i in range(380)]
    df = pl.concat([minute_bars(up, start), minute_bars(up, start + timedelta(days=1))])
    r = sim().run(Momentum("SPY", 5, 0.001, 20.0, "day"),
                  {"SPY": to_symbol_bars(df, "SPY", "1Min")})
    pos = 0.0
    for f in r.fills:
        if pos > 0 and ny_minute(f.ns) < 9 * 60 + 35:
            pytest.fail("still holding at the next morning's open")
        pos += f.qty
    assert any(f.qty < 0 and 15 * 60 + 50 <= ny_minute(f.ns) < 15 * 60 + 55 for f in r.fills)


def test_bad_settings_refused() -> None:
    with pytest.raises(ValueError):
        Momentum("SPY", 0, 0.01, 20.0, "day")
