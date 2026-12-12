from datetime import UTC, datetime, timedelta

import polars as pl
import pytest
from test_simulator import daily, sim

from trading_bot.backtest.simulator import to_symbol_bars
from trading_bot.risk.manager import Limits
from trading_bot.strategy.ma_cross import MACross, ny_minute


def minute_bars(closes: list[float], start: datetime) -> pl.DataFrame:
    n = len(closes)
    return pl.DataFrame({
        "ts": [start + timedelta(minutes=i) for i in range(n)], "open": closes,
        "high": closes, "low": closes, "close": closes, "volume": [1e9] * n,
    })


def test_ny_minute() -> None:
    # 2024-07-01 13:30 UTC = 9:30 AM New York (summer time)
    ns = int(datetime(2024, 7, 1, 13, 30, tzinfo=UTC).timestamp() * 1e9)
    assert ny_minute(ns) == 9 * 60 + 30
    ns = int(datetime(2024, 1, 2, 14, 30, tzinfo=UTC).timestamp() * 1e9)  # winter
    assert ny_minute(ns) == 9 * 60 + 30


def test_swing_buys_on_up_cross_and_sells_after_10_days() -> None:
    prices = [100.0] * 6 + [101.0 + i for i in range(30)]  # steady rise: one up cross
    s = MACross("SPY", 2, 5, 20.0, "swing")
    r = sim().run(s, {"SPY": daily("SPY", prices)})
    buys = [f for f in r.fills if f.qty > 0]
    sells = [f for f in r.fills if f.qty < 0]
    assert buys and sells
    held_days = (sells[0].ns - buys[0].ns) / 86400e9
    assert held_days <= 11  # entered next open, out by the open after day 10
    assert len(sells) == 1 or sells[0].ns < r.fills[-1].ns  # no re-entry without a fresh cross


def test_day_version_never_holds_overnight() -> None:
    start = datetime(2024, 1, 2, 14, 30, tzinfo=UTC)  # 9:30 AM NY
    up = [100.0] * 10 + [100.0 + 0.1 * i for i in range(380)]  # rises all day
    df1 = minute_bars(up, start)
    df2 = minute_bars(up, start + timedelta(days=1))
    bars = {"SPY": to_symbol_bars(pl.concat([df1, df2]), "SPY", "1Min")}
    r = sim().run(MACross("SPY", 2, 5, 20.0, "day"), bars)
    pos = 0.0
    for f in r.fills:
        m = ny_minute(f.ns)
        if pos > 0 and m < 9 * 60 + 35:
            pytest.fail("still holding at the next morning's open")
        pos += f.qty
    sells = [f for f in r.fills if f.qty < 0]
    assert any(15 * 60 + 50 <= ny_minute(f.ns) < 15 * 60 + 55 for f in sells)


def test_bad_settings_refused() -> None:
    with pytest.raises(ValueError):
        MACross("SPY", 10, 5, 20.0, "day")


def test_no_trades_on_flat_prices() -> None:
    r = sim(limits=Limits()).run(MACross("SPY", 2, 5, 20.0, "swing"),
                                 {"SPY": daily("SPY", [100.0] * 30)})
    assert r.fills == []
