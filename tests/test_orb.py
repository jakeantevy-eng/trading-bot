from datetime import UTC, datetime, timedelta

import polars as pl
import pytest
from test_simulator import sim

from trading_bot.backtest.simulator import to_symbol_bars
from trading_bot.strategy.day_swing import ny_minute
from trading_bot.strategy.orb import OpeningRangeBreakout

OPEN = datetime(2024, 1, 2, 14, 30, tzinfo=UTC)  # 9:30 AM New York


def day_bars(closes: list[float], start: datetime = OPEN, highs: list[float] | None = None,
             lows: list[float] | None = None) -> pl.DataFrame:
    n = len(closes)
    return pl.DataFrame({
        "ts": [start + timedelta(minutes=i) for i in range(n)], "open": closes,
        "high": highs or closes, "low": lows or closes, "close": closes, "volume": [1e9] * n,
    })


def run(df: pl.DataFrame, minutes: int = 5, stop: str = "low") -> list[tuple[int, float]]:
    r = sim().run(OpeningRangeBreakout("SPY", minutes, stop, 20.0),  # type: ignore[arg-type]
                  {"SPY": to_symbol_bars(df, "SPY", "1Min")})
    return [(ny_minute(f.ns), f.qty) for f in r.fills]


def test_buys_breakout_above_opening_range_once() -> None:
    # 5-minute range 100-101, then breaks out to 102 and stays up all day
    closes = [100.0, 101.0, 100.5, 100.0, 100.5] + [102.0] * 385
    fills = run(day_bars(closes))
    buys = [m for m, q in fills if q > 0]
    assert buys and buys[0] >= 9 * 60 + 36  # only after the range is finished
    assert all(m < 15 * 60 + 45 for m in buys)
    sells = [m for m, q in fills if q < 0]
    assert sells and 15 * 60 + 50 <= sells[-1] < 15 * 60 + 55  # flat before 3:55


def test_no_trade_inside_range() -> None:
    closes = [100.0, 101.0, 100.5, 100.0, 100.5] + [100.7] * 385
    assert run(day_bars(closes)) == []


def test_stop_below_range_low_sells_and_no_second_trade() -> None:
    closes = ([100.0, 101.0, 100.5, 100.0, 100.5] + [102.0] * 5 + [99.0] * 5
              + [103.0] * 375)
    fills = run(day_bars(closes))
    buys = [m for m, q in fills if q > 0]
    sells = [m for m, q in fills if q < 0]
    assert sells and sells[0] < 10 * 60  # stopped out in the morning
    assert all(b < sells[0] for b in buys)  # never bought again that day


def test_range_resets_each_day() -> None:
    day1 = day_bars([100.0] * 5 + [100.0] * 385)
    day2 = day_bars([90.0, 91.0, 90.0, 90.0, 90.0] + [92.0] * 385, OPEN + timedelta(days=1))
    fills = run(pl.concat([day1, day2]))
    assert any(q > 0 for _, q in fills)  # day 2 breaks its own range (91), not day 1's


def test_bad_settings_refused() -> None:
    with pytest.raises(ValueError):
        OpeningRangeBreakout("SPY", 0, "low", 20.0)
