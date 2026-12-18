"""HQ scoreboard and the Steady desk portfolio: % for each desk vs SPY over the same dates.

    uv run python -m trading_bot.company.scoreboard      # prints the scoreboard + portfolio

Swift desk = the paper bot (all strategies together, from reports/daily/results.csv).
Steady desk = Jake's long-term holdings in company/private/holdings.csv (never uploaded).
Prices: read-only Alpaca market data (IEX feed). Pure maths is separate and tested.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from trading_bot.company.roles import PRIVATE, ROOT
from trading_bot.execution.daily_report import read as read_results
from trading_bot.strategy.base import NY

HOLDINGS = PRIVATE / "holdings.csv"
RESULTS = ROOT / "reports" / "daily" / "results.csv"


@dataclass
class Holding:
    symbol: str
    shares: float
    cost: float          # per share
    bought: str          # YYYY-MM-DD
    sample: bool = False


def read_holdings(path: Path = HOLDINGS) -> list[Holding]:
    """Rows of holdings.csv. Lines starting with # are notes; a row whose note says SAMPLE is
    the example row (shown as a sample, never counted)."""
    if not path.exists():
        return []
    rows = [ln for ln in path.read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    out = []
    for r in csv.DictReader(rows):
        try:
            out.append(Holding(r["symbol"].strip().upper(), float(r["shares"]),
                               float(r["cost_per_share"]), r["date_bought"].strip(),
                               "SAMPLE" in (r.get("note") or "").upper()))
        except (KeyError, ValueError, AttributeError):
            continue
    return out


def swift_daily(results: list[dict[str, str]]) -> dict[str, float]:
    """The bot's % for each day: all strategies' profit / all their pretend balances."""
    pnl: dict[str, float] = {}
    bal: dict[str, float] = {}
    for r in results:
        pnl[r["day"]] = pnl.get(r["day"], 0.0) + float(r["day_pnl"])
        bal[r["day"]] = bal.get(r["day"], 0.0) + float(r["start_balance"])
    return {d: pnl[d] / bal[d] for d in sorted(pnl) if bal[d]}


def compound(daily: dict[str, float], days: list[str]) -> list[float]:
    """Running total % on each of `days` (a day with no entry counts as 0%)."""
    out, v = [], 1.0
    for d in days:
        v *= 1 + daily.get(d, 0.0)
        out.append(v - 1)
    return out


def from_closes(closes: dict[str, float], days: list[str]) -> list[float | None]:
    """% vs the last close before the first day."""
    before = [d for d in sorted(closes) if d < days[0]] if days else []
    if not before:
        return [None] * len(days)
    base = closes[before[-1]]
    last = base
    out: list[float | None] = []
    for d in days:
        last = closes.get(d, last)
        out.append(last / base - 1)
    return out


def steady_daily(holdings: list[Holding], closes: dict[str, dict[str, float]],
                 days: list[str]) -> dict[str, float]:
    """The portfolio's % for each day, counting only what was held at the previous close (so
    buying more doesn't count as a gain)."""
    out: dict[str, float] = {}
    for d in days:
        then = now = 0.0
        for h in holdings:
            c = closes.get(h.symbol, {})
            prev = [x for x in c if x < d]
            if h.bought >= d or d not in c or not prev:
                continue
            p0 = c[max(prev)]
            if h.bought > max(prev):   # bought after that close: start from its cost
                p0 = h.cost
            then += h.shares * p0
            now += h.shares * c[d]
        out[d] = now / then - 1 if then else 0.0
    return out


@dataclass
class Board:
    label: str                       # "Year to date" or "Since start (Dec 14)"
    days: list[str]
    swift: list[float]
    steady: list[float] | None       # None = no holdings yet
    spy: list[float | None]


def board(results: list[dict[str, str]], holdings: list[Holding],
          closes: dict[str, dict[str, float]], today: date) -> Board:
    """Pure: everything comes in as data."""
    jan1 = date(today.year, 1, 1).isoformat()
    sw = {d: v for d, v in swift_daily(results).items() if d >= jan1}
    spy = closes.get("SPY", {})
    first = min(sw) if sw else today.isoformat()
    label = "Year to date" if first <= jan1 else (
        f"Since start ({date.fromisoformat(first):%b %-d})")
    days = sorted({d for d in spy if first <= d <= today.isoformat()} | set(sw))
    real = [h for h in holdings if not h.sample]
    steady = compound(steady_daily(real, closes, days), days) if real else None
    return Board(label, days, compound(sw, days), steady, from_closes(spy, days))


@dataclass
class Position:
    symbol: str
    shares: float
    cost: float
    price: float | None
    value: float | None
    gain: float | None              # % since bought
    spy_gain: float | None          # SPY % over the same dates
    sample: bool


def positions(holdings: list[Holding], closes: dict[str, dict[str, float]]) -> list[Position]:
    out = []
    spy = closes.get("SPY", {})
    for h in holdings:
        c = closes.get(h.symbol, {})
        price = c[max(c)] if c else None
        gain = price / h.cost - 1 if price and h.cost else None
        before = [d for d in spy if d <= h.bought]
        spy_gain = spy[max(spy)] / spy[max(before)] - 1 if spy and before else None
        out.append(Position(h.symbol, h.shares, h.cost, price,
                            price * h.shares if price else None, gain, spy_gain, h.sample))
    return out


def portfolio_vs_spy(pos: list[Position]) -> tuple[float, float, float | None, float | None]:
    """(cost, value now, % gain, SPY % had the same money gone into SPY on the same dates)."""
    real = [p for p in pos if not p.sample and p.value is not None]
    cost = sum(p.shares * p.cost for p in real)
    value = sum(p.value or 0.0 for p in real)
    spy_value = sum(p.shares * p.cost * (1 + p.spy_gain) for p in real if p.spy_gain is not None)
    spy_cost = sum(p.shares * p.cost for p in real if p.spy_gain is not None)
    return (cost, value, value / cost - 1 if cost else None,
            spy_value / spy_cost - 1 if spy_cost else None)


def daily_closes(symbols: list[str], start: date) -> dict[str, dict[str, float]]:
    """Daily closing prices from read-only market data (IEX feed). Keys stay in .env."""
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from dotenv import dotenv_values

    env = dotenv_values(ROOT / ".env")
    dc = StockHistoricalDataClient(env.get("ALPACA_API_KEY"), env.get("ALPACA_SECRET_KEY"))
    bars: Any = dc.get_stock_bars(StockBarsRequest(
        symbol_or_symbols=sorted(set(symbols)), timeframe=TimeFrame.Day, feed=DataFeed.IEX,
        start=datetime(start.year, start.month, start.day, tzinfo=NY) - timedelta(days=10)))
    return {s: {b.timestamp.astimezone(NY).date().isoformat(): float(b.close) for b in bs}
            for s, bs in bars.data.items()}


def load(today: date | None = None, results_path: Path = RESULTS,
         holdings_path: Path = HOLDINGS) -> tuple[Board, list[Position], str]:
    """Everything the HQ tab and the commands need. Returns (board, positions, problem)."""
    today = today or datetime.now(NY).date()
    results = read_results(results_path)
    holdings = read_holdings(holdings_path)
    first = min([date.fromisoformat(r["day"]) for r in results] + [date(today.year, 1, 1)]
                + [date.fromisoformat(h.bought) for h in holdings])
    problem = ""
    try:
        closes = daily_closes(["SPY", *[h.symbol for h in holdings]], first)
    except Exception as e:  # noqa: BLE001 - show the scoreboard without prices
        closes, problem = {}, f"prices not available ({type(e).__name__})"
    return board(results, holdings, closes, today), positions(holdings, closes), problem


def main() -> int:
    b, pos, problem = load()
    f = lambda x: "–" if x is None else f"{x:+.2%}"
    print(f"Scoreboard ({b.label}, {b.days[0] if b.days else '?'} to "
          f"{b.days[-1] if b.days else '?'}):")
    print(f"  Swift desk {f(b.swift[-1] if b.swift else None)} | Steady desk "
          f"{'no holdings yet' if b.steady is None else f(b.steady[-1])} | SPY "
          f"{f(b.spy[-1] if b.spy else None)}")
    if problem:
        print("  " + problem)
    cost, value, gain, spy = portfolio_vs_spy(pos)
    print(f"Portfolio: cost ${cost:,.2f}, now ${value:,.2f}, {f(gain)} vs SPY {f(spy)} "
          "(same money, same dates)")
    for p in pos:
        print(f"  {p.symbol}{' (SAMPLE row, not counted)' if p.sample else ''}: {p.shares:g} "
              f"shares, cost ${p.cost:,.2f}, now {'–' if p.price is None else f'${p.price:,.2f}'}"
              f", {f(p.gain)} vs SPY {f(p.spy_gain)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
