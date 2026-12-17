"""Data for the Mac dashboard (read-only; paper account, fake money).

- The bot's saved results come from the public GitHub repo (the cloud saves them there after
  each shift): reports/daily/results.csv, data/paper_state.json, data/paper.sqlite, config.yaml.
- Live numbers come from the Alpaca PAPER account, read-only, with the keys in the local .env.
  The keys are only handed to Alpaca's own client: never shown, logged or saved.
Pure helpers (round trips, stats, plain-English rules) have no network calls and are tested.
"""

from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from trading_bot.execution.broker import multiplier
from trading_bot.strategy.base import NY

ROOT = Path(__file__).resolve().parents[3]
REPO = "jakeantevy-eng/trading-bot"
RAW = f"https://raw.githubusercontent.com/{REPO}/main/"
CACHE = ROOT / "data" / "dashboard_cache"
FILES = ("reports/daily/results.csv", "data/paper_state.json", "data/paper.sqlite",
         "config.yaml")


# ---------------------------------------------------------------- repo files
def pull_repo(timeout: float = 15.0) -> tuple[str, list[str]]:
    """Download the bot's latest saved files from GitHub into the cache.
    Returns (when, problems). On a network problem the last copy is kept."""
    CACHE.mkdir(parents=True, exist_ok=True)
    problems = []
    for f in FILES:
        try:
            with urllib.request.urlopen(RAW + f, timeout=timeout) as r:  # noqa: S310 - fixed https URL
                data = r.read()
            (CACHE / Path(f).name).write_bytes(data)
        except Exception as e:  # noqa: BLE001 - keep the last copy
            problems.append(f"{f}: {e}")
    return datetime.now(NY).strftime("%H:%M:%S"), problems


def cached(name: str) -> Path:
    """The cached copy, or the local project file if nothing was downloaded yet."""
    c = CACHE / name
    if c.exists():
        return c
    local = {"results.csv": ROOT / "reports/daily/results.csv",
             "paper_state.json": ROOT / "data/paper_state.json",
             "paper.sqlite": ROOT / "data/paper.sqlite", "config.yaml": ROOT / "config.yaml"}
    return local[name]


def load_results() -> list[dict[str, str]]:
    p = cached("results.csv")
    if not p.exists():
        return []
    text = "".join(line for line in p.read_text().splitlines(True) if not line.startswith("#"))
    return list(csv.DictReader(io.StringIO(text)))


def load_state() -> dict[str, Any]:
    p = cached("paper_state.json")
    return json.loads(p.read_text()) if p.exists() else {}


def load_config() -> dict[str, Any]:
    return dict(yaml.safe_load(cached("config.yaml").read_text()))


@dataclass
class Fill:
    ts_ns: int
    strategy: str
    symbol: str
    side: int  # +1 buy, -1 sell
    qty: float
    price: float  # per share (options: per share of the contract)


def ledger_fills(path: Path | None = None) -> list[Fill]:
    p = path or cached("paper.sqlite")
    if not p.exists():
        return []
    db = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        rows = db.execute("SELECT ts_ns, strategy, symbol, side, filled_qty, avg_price FROM orders "
                          "WHERE filled_qty > 0 ORDER BY ts_ns").fetchall()
    finally:
        db.close()
    return [Fill(int(t), s, sym, int(sd), float(q), float(px)) for t, s, sym, sd, q, px in rows]


# ---------------------------------------------------------------- live Alpaca (read-only)
@dataclass
class Live:
    equity: float = float("nan")
    last_equity: float = float("nan")  # yesterday's closing balance
    positions: dict[str, tuple[float, float]] = field(default_factory=dict)  # sym: (qty, price)
    fills: list[Fill] = field(default_factory=list)  # today's filled orders
    spy_now: float = float("nan")
    spy_prev: float = float("nan")
    spy_bars: list[tuple[datetime, float]] = field(default_factory=list)
    problem: str = ""


def strategy_of(client_id: str) -> str:
    """Our order ids are '<strategy>-<time>' (and 'fix-<time>-<stock>' for repairs)."""
    return "fix" if client_id.startswith("fix-") else client_id.rsplit("-", 1)[0]


def fetch_live() -> Live:
    """Balance, positions, today's orders and SPY, from the PAPER account. Read-only."""
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest, StockSnapshotRequest
    from alpaca.data.timeframe import TimeFrame
    from alpaca.trading.client import TradingClient
    from alpaca.trading.enums import QueryOrderStatus
    from alpaca.trading.requests import GetOrdersRequest
    from dotenv import dotenv_values

    out = Live()
    try:
        env = dotenv_values(ROOT / ".env")
        key = env.get("ALPACA_API_KEY") or os.environ.get("ALPACA_API_KEY", "")
        sec = env.get("ALPACA_SECRET_KEY") or os.environ.get("ALPACA_SECRET_KEY", "")
        tc = TradingClient(key, sec, paper=True)  # paper only: there is no live switch here
        dc = StockHistoricalDataClient(key, sec)
        a: Any = tc.get_account()
        out.equity, out.last_equity = float(a.equity), float(a.last_equity)
        for p in tc.get_all_positions():
            pp: Any = p
            out.positions[pp.symbol] = (float(pp.qty), float(pp.current_price or 0))
        start = datetime.now(NY).replace(hour=4, minute=0, second=0, microsecond=0)
        orders: Any = tc.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, after=start,
                                                     limit=500))
        for o in orders:
            q = float(o.filled_qty or 0)
            if q <= 0:
                continue
            side = 1 if getattr(o.side, "value", str(o.side)) == "buy" else -1
            ts = o.filled_at or o.submitted_at
            out.fills.append(Fill(int(ts.timestamp() * 1e9), strategy_of(str(o.client_order_id)),
                                  str(o.symbol), side, q, float(o.filled_avg_price or 0)))
        out.fills.sort(key=lambda f: f.ts_ns)
        snap: Any = dc.get_stock_snapshot(StockSnapshotRequest(symbol_or_symbols="SPY",
                                                               feed=DataFeed.IEX))["SPY"]
        out.spy_now = float(snap.latest_trade.price)
        out.spy_prev = float(snap.previous_daily_bar.close)
        bars: Any = dc.get_stock_bars(StockBarsRequest(
            symbol_or_symbols="SPY", timeframe=TimeFrame.Minute, feed=DataFeed.IEX,
            start=start.replace(hour=9, minute=30)))
        out.spy_bars = [(b.timestamp.astimezone(NY), float(b.close))
                        for b in bars.data.get("SPY", [])]
    except Exception as e:  # noqa: BLE001 - show the problem, never the keys
        out.problem = type(e).__name__ + ": " + str(e).replace(os.environ.get(
            "ALPACA_SECRET_KEY", "\0"), "***")[:200]
    return out


# ---------------------------------------------------------------- pure calculations
@dataclass
class Trip:
    strategy: str
    symbol: str
    opened_ns: int
    closed_ns: int | None
    side: str  # "long" or "short"
    pnl: float


def round_trips(fills: list[Fill], marks: dict[str, float] | None = None) -> list[Trip]:
    """Group fills into trades: a trade opens when a strategy's holding of a stock leaves zero
    and closes when it returns to zero. A trade still open is valued at `marks` (if given)."""
    marks = marks or {}
    pos: dict[tuple[str, str], float] = {}
    cash: dict[tuple[str, str], float] = {}
    opened: dict[tuple[str, str], tuple[int, str]] = {}
    out: list[Trip] = []
    for f in fills:
        k = (f.strategy, f.symbol)
        before = pos.get(k, 0.0)
        if abs(before) < 1e-9:
            opened[k] = (f.ts_ns, "long" if f.side > 0 else "short")
            cash[k] = 0.0
        pos[k] = before + f.side * f.qty
        cash[k] = cash.get(k, 0.0) - f.side * f.qty * f.price * multiplier(f.symbol)
        if abs(pos[k]) < 1e-6:
            out.append(Trip(f.strategy, f.symbol, opened[k][0], f.ts_ns, opened[k][1], cash[k]))
            pos[k] = 0.0
    for k, q in pos.items():
        if abs(q) >= 1e-6:
            m = marks.get(k[1])
            pnl = cash[k] + q * m * multiplier(k[1]) if m is not None else float("nan")
            out.append(Trip(k[0], k[1], opened[k][0], None, opened[k][1], pnl))
    return out


def holdings(fills: list[Fill]) -> dict[str, dict[str, float]]:
    """{strategy: {stock: shares}} from today's fills (+ owned, - sold short)."""
    out: dict[str, dict[str, float]] = {}
    for f in fills:
        d = out.setdefault(f.strategy, {})
        d[f.symbol] = d.get(f.symbol, 0.0) + f.side * f.qty
    kept = {s: {k: v for k, v in d.items() if abs(v) > 1e-6} for s, d in out.items()}
    return {s: d for s, d in kept.items() if d}


def today_pnl(fills: list[Fill], marks: dict[str, float]) -> dict[str, float]:
    """Profit today per strategy: money in/out from its fills plus what it still holds."""
    pnl: dict[str, float] = {}
    for f in fills:
        pnl[f.strategy] = pnl.get(f.strategy, 0.0) - f.side * f.qty * f.price * multiplier(f.symbol)
    for s, held in holdings(fills).items():
        for sym, q in held.items():
            pnl[s] += q * marks.get(sym, float("nan")) * multiplier(sym)
    return pnl


def week_pct(results: list[dict[str, str]], strategy: str, day: str, today: float | None) -> float:
    """This week's % (Monday to `day`), compounding the saved days and today's live %."""
    d = date.fromisoformat(day)
    monday = (d - timedelta(days=d.weekday())).isoformat()
    g = 1.0
    for r in results:
        if r["strategy"] == strategy and monday <= r["day"] < day:
            start = float(r["start_balance"])
            g *= 1 + (float(r["day_pnl"]) / start if start else 0.0)
    saved_today = [r for r in results if r["strategy"] == strategy and r["day"] == day]
    if today is not None:
        g *= 1 + today
    elif saved_today:
        r = saved_today[0]
        g *= 1 + float(r["day_pnl"]) / float(r["start_balance"])
    return g - 1


def slices(state: dict[str, Any], cfg: dict[str, Any]) -> dict[str, float]:
    """Each strategy's pretend balance at the start of today."""
    labels = [s["label"] for s in cfg["paper"]["strategies"]]
    each = state.get("start_equity", 100_000.0) / max(1, len(labels))
    books = state.get("books", {})
    return {lb: each + books.get(lb, {}).get("closed_pnl", 0.0) for lb in labels}


RULES = {
    "coin_flip": "Every {every} minutes it flips a pretend coin: heads it {buys}, tails it gets out. "
                 "It has no idea about the market on purpose: it shows what pure luck looks like.",
    "ma_cross": "It compares the average SPY price of the last {fast} minutes with the last {slow} "
                "minutes. When the short average crosses {above} the long one, it {buys}; when it "
                "crosses back, it gets out.",
    "momentum": "If SPY has moved {up} more than {threshold_pct} over the last {lookback} "
                "minutes, it {buys} (betting the move continues). It gets out when that move "
                "turns around.",
    "orb": "It watches SPY's highest and lowest price in the first {minutes} minutes after 9:30. "
           "If SPY then breaks {above} that range, it {buys} (once a day). It gets out if the price "
           "falls back to the middle of the range.",
    "channel": "If SPY closes {above} the {extreme} of the last {n} minutes, it {buys}. It gets "
               "out when SPY closes {below} the {other} of the last {exit_n} minutes.",
    "rsi": "RSI is a 0-100 score of how much of the last {period} minutes' movement was {up}. "
           "When it drops below {low}, SPY has {fallen} a lot, so it {buys} betting on a bounce; "
           "it gets out when the score is back above {exit_at}.",
    "vwap": "VWAP is today's average SPY price, weighted by how much traded. After the first "
            "{wait} minutes, when SPY crosses {above} it, it {buys}; when SPY crosses back, it "
            "gets out.",
    "bollinger": "It draws bands {k} 'standard deviations' around SPY's {n}-minute average. When "
                 "SPY closes {below} the {lower} band (unusually {low_word}), it {buys} betting it "
                 "snaps back; it gets out when SPY is back at the average.",
    "gap": "It compares today's 9:30 opening price with yesterday's close. {gap_rule} At most one "
           "trade a day.",
    "volume_spike": "When one minute trades more than {mult}x the usual volume of the last {n} "
                    "minutes and SPY moved {up} in it, it {buys}. It gets out after {hold} minutes "
                    "or if the move reverses.",
    "ml": "A simple prediction model, retrained each morning on past days only, guesses whether "
          "SPY will be {higher} in {horizon} minutes. If it's more than {enter_pct} sure, it "
          "{buys}; below {exit_pct}, it gets out.",
    "news": "It watches news about 20 big companies. When a story comes out and the stock keeps "
            "moving {up} at least {move_pct} over the next {wait} minutes, it {buys} that stock. "
            "It gets out if the price goes back to where it was at the story, or after {hold} "
            "minutes.",
    "options_orb": "It watches SPY's range in the first {minutes} minutes. If SPY breaks above, "
                   "it buys call options that expire today (they gain if SPY rises); if SPY breaks "
                   "below, it buys put options (they gain if SPY falls). It spends at most 5% of "
                   "its slice a day, which is the most it can lose.",
}
END = (" Everything is closed by 3:55 PM: no trade is ever held overnight. Paper account, fake "
       "money.")


def plain_rules(s: dict[str, Any]) -> str:
    """The strategy's rules in plain English, from its config.yaml line."""
    short = bool(s.get("short"))
    w = {"buys": "sells SPY short (betting it falls)" if short else "buys SPY",
         "above": "below" if short else "above", "below": "above" if short else "below",
         "up": "down" if short else "up", "fallen": "risen" if short else "fallen",
         "higher": "lower" if short else "higher", "lower": "upper" if short else "lower",
         "low_word": "high" if short else "low", "extreme": "lowest low" if short else "highest high",
         "other": "highest high" if short else "lowest low"}
    if s["kind"] == "news":
        w["buys"] = "sells that stock short" if short else "buys"
    p = {**s, **w}
    if "threshold" in s:
        p["threshold_pct"] = f"{s['threshold']:.2%}"
    if "move" in s:
        p["move_pct"] = f"{s['move']:.1%}"
    if "enter_p" in s:
        p["enter_pct"], p["exit_pct"] = f"{s['enter_p']:.0%}", f"{s['exit_p']:.0%}"
    if s["kind"] == "gap":
        g = f"{s['min_gap']:.1%}"
        if s["mode"] == "follow":
            p["gap_rule"] = (f"If SPY opens at least {g} {'lower' if short else 'higher'}, it "
                             f"{w['buys']} right away, betting the move continues.")
        else:
            p["gap_rule"] = (f"If SPY opens at least {g} {'higher' if short else 'lower'}, it "
                             f"{w['buys']}, betting the gap closes back to yesterday's price.")
    text = RULES[s["kind"]].format(**p)
    if short:
        text = "Short version (sells first, buys back later): " + text
    return text + END


def ask_claude(label: str, rules: str, today: float | None, week: float, win: str, trades: int,
               status: str) -> str:
    """A ready-made question to paste into Claude Code (no paid AI API)."""
    t = "no trades yet today" if today is None else f"{today:+.2%} today"
    return (f"I'm looking at my paper-trading strategy `{label}` in ~/Documents/trading-bot. "
            f"Its rules: {rules} Right now: {t}, {week:+.2%} this week, win rate {win} over "
            f"{trades} trades, status: {status}. Please read its code and "
            "reports/daily/results.csv, explain in plain words why it is doing this, and suggest "
            "ONE small change I could test in the simulator first. Fake money only, same-day "
            "trades only, and don't change any risk limits.")


def spy_daily_closes(days: int = 30) -> dict[str, float]:
    """SPY's closing price per day (read-only market data), for the ranking tab."""
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from dotenv import dotenv_values

    env = dotenv_values(ROOT / ".env")
    dc = StockHistoricalDataClient(env.get("ALPACA_API_KEY"), env.get("ALPACA_SECRET_KEY"))
    bars: Any = dc.get_stock_bars(StockBarsRequest(
        symbol_or_symbols="SPY", timeframe=TimeFrame.Day, feed=DataFeed.IEX,
        start=datetime.now(NY) - timedelta(days=days)))
    return {b.timestamp.astimezone(NY).date().isoformat(): float(b.close)
            for b in bars.data.get("SPY", [])}


def spy_moves(closes: dict[str, float], day: str) -> tuple[float | None, float | None]:
    """SPY % on `day` and for its week so far (vs the last close before Monday)."""
    days = sorted(closes)
    if day not in closes or days.index(day) == 0:
        return None, None
    i = days.index(day)
    d = date.fromisoformat(day)
    monday = (d - timedelta(days=d.weekday())).isoformat()
    before = [x for x in days if x < monday]
    return (closes[day] / closes[days[i - 1]] - 1,
            closes[day] / closes[before[-1]] - 1 if before else None)
