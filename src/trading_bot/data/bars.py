"""Download past daily and 1-minute bars from Alpaca (read-only, no orders) and the
3-month T-bill rate from FRED, and save them as Parquet.

Run: uv run python -m trading_bot.data.bars
Stocks use the full-market SIP feed, adjusted for splits and dividends (so buy and hold
includes dividends). Crypto uses Alpaca's own crypto exchange.
"""

from __future__ import annotations

import io
import os
import sys
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from trading_bot.data.recorder import safe_symbol

ROOT = Path(__file__).resolve().parents[3]
BARS_DIR = ROOT / "data" / "bars"
RATES_FILE = ROOT / "data" / "rates" / "dtb3.parquet"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTB3"

STOCKS = ["SPY", "QQQ"]
CRYPTO = ["BTC/USD", "ETH/USD"]
STOCK_START = datetime(2016, 1, 1, tzinfo=UTC)
CRYPTO_START = datetime(2021, 1, 1, tzinfo=UTC)
COLUMNS = ["ts", "open", "high", "low", "close", "volume", "trade_count", "vwap"]


def bar_path(timeframe: str, symbol: str, year: int | None = None) -> Path:
    d = BARS_DIR / f"timeframe={timeframe}" / f"symbol={safe_symbol(symbol)}"
    return d / (f"year={year}.parquet" if year is not None else "bars.parquet")


def tidy(raw: pl.DataFrame) -> pl.DataFrame:
    """Alpaca's bar table -> our standard columns, sorted by time, no duplicate bars."""
    df = raw.rename({"timestamp": "ts"}) if "timestamp" in raw.columns else raw
    df = df.with_columns(pl.col("ts").cast(pl.Datetime("us", "UTC")))
    for c in COLUMNS[1:]:
        df = df.with_columns(pl.col(c).cast(pl.Float64))
    return df.select(COLUMNS).unique("ts", keep="last").sort("ts")


def save(df: pl.DataFrame, timeframe: str, symbol: str) -> list[Path]:
    """Daily bars: one file per symbol. 1-minute bars: one file per symbol per year."""
    paths: list[Path] = []
    if timeframe == "1Day":
        groups: list[tuple[int | None, pl.DataFrame]] = [(None, df)]
    else:
        y = df.with_columns(pl.col("ts").dt.year().alias("_y"))
        groups = [(int(k[0]), g.drop("_y")) for k, g in y.group_by("_y")]
    for year, part in groups:
        p = bar_path(timeframe, symbol, year)
        p.parent.mkdir(parents=True, exist_ok=True)
        part.sort("ts").write_parquet(p)
        paths.append(p)
    return paths


def load_bars(timeframe: str, symbol: str) -> pl.DataFrame:
    d = bar_path(timeframe, symbol).parent
    files = sorted(d.glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No {timeframe} bars for {symbol}. Run: python -m trading_bot.data.bars")
    return pl.concat([pl.read_parquet(f) for f in files]).sort("ts")


def parse_fred(csv_text: str) -> pl.DataFrame:
    """FRED CSV -> (date, rate_pct). FRED writes '.' for holidays; those rows are dropped."""
    df = pl.read_csv(io.StringIO(csv_text), infer_schema=False)
    df = df.rename({df.columns[0]: "date", df.columns[1]: "rate_pct"})
    return (
        df.filter(pl.col("rate_pct") != ".")
        .with_columns(pl.col("date").str.to_date(), pl.col("rate_pct").cast(pl.Float64))
        .sort("date")
    )


def barset_to_frame(barset: Any, symbol: str) -> pl.DataFrame:  # pragma: no cover - network
    rows = [{"timestamp": b.timestamp, "open": b.open, "high": b.high, "low": b.low,
             "close": b.close, "volume": b.volume, "trade_count": b.trade_count,
             "vwap": b.vwap} for b in barset.data[symbol]]
    return pl.DataFrame(rows)


def load_rates() -> pl.DataFrame:
    return pl.read_parquet(RATES_FILE)


def download_all() -> None:  # pragma: no cover - network
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.historical import CryptoHistoricalDataClient, StockHistoricalDataClient
    from alpaca.data.requests import CryptoBarsRequest, StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    sc = StockHistoricalDataClient(os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"])
    cc = CryptoHistoricalDataClient()
    end = datetime.now(UTC) - timedelta(minutes=20)  # free SIP data must be 15+ min old
    for tf_name, tf in (("1Day", TimeFrame.Day), ("1Min", TimeFrame.Minute)):
        for sym in STOCKS:
            req = StockBarsRequest(symbol_or_symbols=sym, timeframe=tf, start=STOCK_START,
                                   end=end, feed=DataFeed.SIP, adjustment=Adjustment.ALL)
            df = tidy(barset_to_frame(sc.get_stock_bars(req), sym))
            save(df, tf_name, sym)
            print(f"{tf_name} {sym}: {len(df):,} bars {df['ts'][0]} -> {df['ts'][-1]}", flush=True)
        for sym in CRYPTO:
            creq = CryptoBarsRequest(symbol_or_symbols=sym, timeframe=tf, start=CRYPTO_START, end=end)
            df = tidy(barset_to_frame(cc.get_crypto_bars(creq), sym))
            save(df, tf_name, sym)
            print(f"{tf_name} {sym}: {len(df):,} bars {df['ts'][0]} -> {df['ts'][-1]}", flush=True)
    with urllib.request.urlopen(FRED_URL, timeout=60) as r:
        rates = parse_fred(r.read().decode())
    RATES_FILE.parent.mkdir(parents=True, exist_ok=True)
    rates.write_parquet(RATES_FILE)
    print(f"T-bill rates: {len(rates):,} days {rates['date'][0]} -> {rates['date'][-1]}")


if __name__ == "__main__":  # pragma: no cover
    download_all()
    sys.exit(0)
