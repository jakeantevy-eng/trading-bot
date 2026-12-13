"""Day strategies 2 (coin flip day), 6, 7, 8, 9, 16, 20, 23: each buys on its signal, never
buys after 3:45 PM and is flat before 3:55 PM; quiet prices give no trade."""

import math
from datetime import timedelta

import numpy as np
import polars as pl
from test_orb import OPEN, day_bars
from test_simulator import sim

from trading_bot.backtest.simulator import to_symbol_bars
from trading_bot.strategy.base import BarStrategy
from trading_bot.strategy.baselines import CoinFlipDay
from trading_bot.strategy.bollinger import Bollinger
from trading_bot.strategy.channel import ChannelBreakout
from trading_bot.strategy.day_swing import ny_minute
from trading_bot.strategy.gap import Gap
from trading_bot.strategy.ml import MLPredict, features
from trading_bot.strategy.rsi import RSI, rsi
from trading_bot.strategy.volume_spike import VolumeSpike
from trading_bot.strategy.vwap import VWAP


def fills(s: BarStrategy, df: pl.DataFrame) -> list[tuple[int, float]]:
    r = sim().run(s, {"SPY": to_symbol_bars(df, "SPY", "1Min")})  # type: ignore[arg-type]
    return [(ny_minute(f.ns), f.qty) for f in r.fills]


def day_rules(f: list[tuple[int, float]]) -> None:
    assert any(q > 0 for _, q in f), "expected at least one buy"
    assert all(m < 15 * 60 + 46 for m, q in f if q > 0)  # no buys from 3:45 (fill 1 bar later)
    assert sum(q for _, q in f) < 1e-9  # everything sold
    assert all(m < 15 * 60 + 55 for m, _ in f)  # flat before 3:55


FLAT = [100.0] * 390


def test_channel_breakout() -> None:
    day_rules(fills(ChannelBreakout("SPY", 30, 15, 20.0), day_bars([100.0] * 60 + [101.0] * 330)))
    assert fills(ChannelBreakout("SPY", 30, 15, 20.0), day_bars(FLAT)) == []


def test_rsi_buys_after_drop_sells_on_recovery() -> None:
    assert rsi(np.array([1.0, 2, 3])) == 100 and rsi(np.array([3.0, 2, 1])) == 0
    closes = [100.0] * 30 + [100 - 0.1 * i for i in range(20)] + [99.0 + 0.1 * i for i in range(20)]
    closes += [101.0] * (390 - len(closes))
    f = fills(RSI("SPY", 14, 30, 50, 20.0), day_bars(closes))
    day_rules(f)
    sells = [m for m, q in f if q < 0]
    assert f[0][0] < 10 * 60 + 30 and sells[0] < 11 * 60  # bought in the drop, sold on the rise
    assert fills(RSI("SPY", 14, 30, 50, 20.0), day_bars(FLAT)) == []


def test_bollinger_buys_below_band() -> None:
    closes = [100 + 0.01 * (i % 2) for i in range(60)] + [99.0] + [100.0] * 329
    day_rules(fills(Bollinger("SPY", 20, 2.0, 20.0), day_bars(closes)))
    assert fills(Bollinger("SPY", 20, 2.0, 20.0), day_bars(FLAT)) == []


def test_vwap_cross_up() -> None:
    closes = [100.0] * 20 + [99.0] * 40 + [101.0] * 330
    f = fills(VWAP("SPY", 15, 20.0), day_bars(closes, highs=closes, lows=closes))
    day_rules(f)
    assert f[0][0] >= 9 * 60 + 90  # the cross up at 10:30, not before
    assert fills(VWAP("SPY", 15, 20.0), day_bars(FLAT)) == []


def two_days(open2: float, rest2: float) -> pl.DataFrame:
    d1 = day_bars(FLAT)
    c2 = [open2] + [rest2] * 389
    return pl.concat([d1, day_bars(c2, OPEN + timedelta(days=1))])


def test_gap_follow_and_fade() -> None:
    day_rules(fills(Gap("SPY", "follow", 0.003, 20.0), two_days(101.0, 102.0)))  # gap up 1%
    assert fills(Gap("SPY", "follow", 0.003, 20.0), two_days(99.0, 98.0)) == []  # gap down
    f = fills(Gap("SPY", "fade", 0.003, 20.0), two_days(99.0, 99.2))  # gap down 1%, no fill
    day_rules(f)
    assert fills(Gap("SPY", "fade", 0.003, 20.0), two_days(100.1, 100.1)) == []  # too small


def test_volume_spike_buys_and_sells_after_hold() -> None:
    closes = [100.0] * 60 + [100.5] + [100.6] * 329
    opens = [100.0] * 60 + [100.0] + [100.6] * 329
    vols = [1e5] * 60 + [1e6] + [1e5] * 329
    df = day_bars(closes).with_columns(pl.Series("open", opens), pl.Series("volume", vols))
    f = fills(VolumeSpike("SPY", 30, 5, 15, 20.0), df)
    day_rules(f)
    sells = [m for m, q in f if q < 0]
    assert sells[0] <= 9 * 60 + 30 + 61 + 15 + 2  # sold after the 15-minute hold
    assert fills(VolumeSpike("SPY", 30, 5, 15, 20.0), day_bars(FLAT)) == []


def test_coin_flip_day_is_repeatable_and_flat() -> None:
    df = day_bars([100 + math.sin(i / 10) for i in range(390)])
    a = fills(CoinFlipDay("SPY", 30, 20.0, seed=1), df)
    assert a == fills(CoinFlipDay("SPY", 30, 20.0, seed=1), df)
    day_rules(a)


def test_ml_features_use_only_the_past() -> None:
    c = np.arange(100.0, 140.0)
    v = np.ones(40)
    x = features(c, v)
    assert x.shape == (10, 5)
    assert x[0, 0] == c[30] / c[29] - 1  # 1-minute move ending AT the bar, not after it
    x2 = features(np.r_[c, 999.0], np.r_[v, 1.0])
    assert np.allclose(x2[:10], x)  # a later bar never changes earlier rows


def test_ml_learns_a_pattern_only_from_earlier_days() -> None:
    # days where the price always keeps rising: the model learns "up next" and buys on day 4
    days = [day_bars([100 + 0.01 * i for i in range(390)], OPEN + timedelta(days=d))
            for d in range(4)]
    s = MLPredict("SPY", 15, 0.55, 0.5, 20.0, min_train=300)
    day_rules(fills(s, pl.concat(days)))
    first_day = fills(MLPredict("SPY", 15, 0.55, 0.5, 20.0, min_train=300), days[0])
    assert first_day == []  # nothing to learn from yet: no trade on the first day
