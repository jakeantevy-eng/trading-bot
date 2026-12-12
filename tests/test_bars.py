from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest

from trading_bot.data import bars


def raw(ts: list[datetime]) -> pl.DataFrame:
    n = len(ts)
    return pl.DataFrame({
        "symbol": ["SPY"] * n, "timestamp": ts, "open": [1.0] * n, "high": [2.0] * n,
        "low": [0.5] * n, "close": [1.5] * n, "volume": [10] * n, "trade_count": [3] * n,
        "vwap": [1.2] * n,
    })


def test_tidy_sorts_dedupes_and_keeps_standard_columns() -> None:
    a, b = datetime(2024, 1, 2, tzinfo=UTC), datetime(2024, 1, 3, tzinfo=UTC)
    df = bars.tidy(raw([b, a, b]))
    assert df.columns == bars.COLUMNS
    assert df["ts"].to_list() == [a, b]


def test_minute_bars_split_by_year_and_load_back(tmp_path: Path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bars, "BARS_DIR", tmp_path)
    ts = [datetime(2023, 12, 31, 23, 59, tzinfo=UTC), datetime(2024, 1, 1, 0, 0, tzinfo=UTC)]
    paths = bars.save(bars.tidy(raw(ts)), "1Min", "BTC/USD")
    assert sorted(p.name for p in paths) == ["year=2023.parquet", "year=2024.parquet"]
    back = bars.load_bars("1Min", "BTC/USD")
    assert back["ts"].to_list() == ts


def test_missing_bars_give_a_clear_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bars, "BARS_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="Run: python -m trading_bot.data.bars"):
        bars.load_bars("1Day", "SPY")


def test_fred_holiday_dots_are_dropped() -> None:
    df = bars.parse_fred("observation_date,DTB3\n2024-01-01,.\n2024-01-02,5.25\n")
    assert df.height == 1 and df["rate_pct"][0] == 5.25
