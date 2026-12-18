"""The fund: mandate checks, the paper model portfolio, the decisions log, and portfolio vs SPY.

Records, not trades: nothing here can place an order. The model portfolio and decisions live in
the PRIVATE research repo (research/fund/), never in the public bot repo. Prices are read-only,
dividend-adjusted daily closes (so SPY is compared on a total-return basis).
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from trading_bot.company.roles import ROOT

MANDATE = ROOT / "company" / "fund" / "mandate.yaml"
RESEARCH = ROOT / "research"
FUND = RESEARCH / "fund"
PORTFOLIO = FUND / "portfolio.csv"
DECISIONS = FUND / "decisions.csv"
SECTORS = FUND / "sectors.json"
P_HEAD = ["ticker", "shares", "cost", "date", "note"]
D_HEAD = ["date", "ticker", "action", "reason", "size_pct", "effective", "analyst"]
ACTIONS = ("add", "confirm", "trim", "remove", "watch", "pass", "change")


def mandate(path: Path = MANDATE) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text())
    return data


# ---------------------------------------------------------------- portfolio file
@dataclass
class Lot:
    ticker: str
    shares: float
    cost: float          # per share; CASH: 1.0
    date: str
    note: str = ""


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    lines = [x for x in path.read_text().splitlines() if x and not x.startswith("#")]
    return list(csv.DictReader(lines))


def read_portfolio(path: Path | None = None) -> list[Lot]:
    path = path or PORTFOLIO
    return [Lot(r["ticker"].upper(), float(r["shares"]), float(r["cost"]), r["date"],
                r.get("note") or "") for r in _rows(path)]


def write_portfolio(lots: list[Lot], path: Path | None = None) -> None:
    path = path or PORTFOLIO
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    buf.write("# data: the paper model portfolio (records, not trades). Edited only through "
              "Jake's decisions in the app.\n")
    w = csv.writer(buf)
    w.writerow(P_HEAD)
    for x in lots:
        w.writerow([x.ticker, f"{x.shares:.6f}", f"{x.cost:.4f}", x.date, x.note])
    path.write_text(buf.getvalue())


def start_portfolio(spy_price: float, day: str, value: float = 100_000.0,
                    path: Path | None = None) -> list[Lot]:
    """$100,000, 100% in SPY, at that day's price. Only if no portfolio exists yet."""
    path = path or PORTFOLIO
    if path.exists():
        return read_portfolio(path)
    lots = [Lot("SPY", value / spy_price, spy_price, day, "start: 100% SPY core")]
    write_portfolio(lots, path)
    return lots


def holdings(lots: list[Lot]) -> dict[str, float]:
    out: dict[str, float] = {}
    for x in lots:
        out[x.ticker] = out.get(x.ticker, 0.0) + x.shares
    return {k: v for k, v in out.items() if abs(v) > 1e-9}


def weights(lots: list[Lot], prices: dict[str, float]) -> dict[str, float]:
    vals = {t: q * (1.0 if t == "CASH" else prices.get(t, 0.0)) for t, q in holdings(lots).items()}
    total = sum(vals.values())
    return {t: v / total for t, v in vals.items()} if total else {}


def value(lots: list[Lot], prices: dict[str, float]) -> float:
    return sum(q * (1.0 if t == "CASH" else prices.get(t, 0.0))
               for t, q in holdings(lots).items())


# ---------------------------------------------------------------- decisions log
def log_decision(day: str, ticker: str, action: str, reason: str, size_pct: float | None = None,
                 effective: str = "", analyst: str = "", path: Path | None = None
                 ) -> dict[str, str]:
    path = path or DECISIONS
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {ACTIONS}")
    reason = " ".join(reason.split())[:200]
    if not reason:
        raise ValueError("a one-line reason is required")
    row = {"date": day, "ticker": ticker.upper(), "action": action, "reason": reason,
           "size_pct": "" if size_pct is None else f"{size_pct:.4f}", "effective": effective,
           "analyst": analyst}
    new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="") as f:
        if new:
            f.write("# data: every portfolio decision Jake made (records, not trades)\n")
        w = csv.DictWriter(f, fieldnames=D_HEAD)
        if new:
            w.writeheader()
        w.writerow(row)
    return row


def decisions(path: Path | None = None) -> list[dict[str, str]]:
    path = path or DECISIONS
    return _rows(path)


def next_weekday(d: date) -> date:
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def apply_add(lots: list[Lot], ticker: str, weight: float, price: float, spy_price: float,
              memo_date: str, today: date) -> tuple[list[Lot], str]:
    """Add a stock at `weight` of the portfolio, paid for out of the SPY core. Cooling-off: it
    goes in on the next weekday after the memo date (and never the same day)."""
    m = mandate()
    eff = max(next_weekday(date.fromisoformat(memo_date)), today)
    if eff.isoformat() == memo_date:
        eff = next_weekday(eff)
    total = value(lots, {**{x.ticker: 0.0 for x in lots}, ticker: price, "SPY": spy_price})
    dollars = weight * total
    spy_have = holdings(lots).get("SPY", 0.0) * spy_price
    if spy_have - dollars < m["core_min"] * total - 1e-6:
        raise ValueError("that would take the SPY core below its minimum")
    out = lots + [Lot("SPY", -dollars / spy_price, spy_price, eff.isoformat(),
                      f"pays for {ticker}"),
                  Lot(ticker, dollars / price, price, eff.isoformat(), "added by Jake")]
    return out, eff.isoformat()


# ---------------------------------------------------------------- pending adds (Confirm)
def pending_file() -> Path:
    return FUND / "pending.json"


def read_pending() -> list[dict[str, Any]]:
    f = pending_file()
    data: list[dict[str, Any]] = json.loads(f.read_text()) if f.exists() else []
    return data


def add_pending(ticker: str, size_pct: float, day: str, effective: str, price: float,
                pid: str) -> None:
    """Jake chose Add: wait for the cooling-off day; nothing goes in until he confirms."""
    rows = [p for p in read_pending() if p["ticker"] != ticker.upper()]
    rows.append({"ticker": ticker.upper(), "size_pct": size_pct, "date": day,
                 "effective": effective, "pitch_price": price, "pitch": pid})
    pending_file().parent.mkdir(parents=True, exist_ok=True)
    pending_file().write_text(json.dumps(rows, indent=1))


def confirm(ticker: str, today: date, prices: dict[str, float]) -> dict[str, Any]:
    """Jake pressed Confirm after the cooling-off day: record it in the paper portfolio at
    today's price, paid for out of the SPY core. Records only; nothing trades."""
    rows = read_pending()
    p = next((x for x in rows if x["ticker"] == ticker.upper()), None)
    if p is None:
        raise ValueError(f"{ticker} isn't waiting for a confirm")
    if today.isoformat() < p["effective"]:
        raise ValueError(f"the cooling-off day isn't over: {p['effective']}")
    if not prices.get(p["ticker"]) or not prices.get("SPY"):
        raise ValueError("no price yet; try again after the market opens")
    lots = read_portfolio()
    lots, _ = apply_add(lots, p["ticker"], p["size_pct"], prices[p["ticker"]], prices["SPY"],
                        p["date"], today)
    write_portfolio(lots)
    log_decision(today.isoformat(), p["ticker"], "confirm",
                 f"Confirmed after the cooling-off day at {p['size_pct']:.1%}", p["size_pct"],
                 today.isoformat())
    pending_file().write_text(json.dumps([x for x in rows if x is not p], indent=1))
    return {"ok": True, "text": f"{p['ticker']} is now {p['size_pct']:.1%} of the paper "
                                "portfolio, paid for from the SPY core."}


# ---------------------------------------------------------------- mandate check
@dataclass
class Check:
    rule: str
    ok: bool
    detail: str


def check(lots: list[Lot], prices: dict[str, float], sectors: dict[str, str],
          memos: set[str] | None = None, limits: dict[str, Any] | None = None) -> list[Check]:
    m = limits or mandate()
    w = weights(lots, prices)
    core = m["core"]
    stocks = {t: x for t, x in w.items() if t not in (core, "CASH")}
    out = [Check("Core", w.get(core, 0.0) >= m["core_min"] - 1e-9,
                 f"{core} is {w.get(core, 0.0):.1%} (at least {m['core_min']:.0%})")]
    big = {t: x for t, x in stocks.items() if x > cap_for(t, m, sectors) + 1e-9}
    out.append(Check("Stock size", not big,
                     "every stock within its cap" if not big else
                     ", ".join(f"{t} {x:.1%}" for t, x in big.items()) + " over the cap"))
    by_sector: dict[str, float] = {}
    for t, x in stocks.items():
        s = sectors.get(t, "Unknown")
        by_sector[s] = by_sector.get(s, 0.0) + x
    worst = max(by_sector.items(), key=lambda kv: kv[1], default=("none", 0.0))
    out.append(Check("Sector", worst[1] <= m["max_sector"] + 1e-9,
                     f"largest picked sector: {worst[0]} {worst[1]:.1%} (max {m['max_sector']:.0%})"))
    cash = w.get("CASH", 0.0)
    out.append(Check("Cash", m["cash"]["min"] - 1e-9 <= cash <= m["cash"]["max"] + 1e-9,
                     f"cash {cash:.1%} (0 to {m['cash']['max']:.0%})"))
    neg = [t for t, q in holdings(lots).items() if q < -1e-9]
    opts = [t for t in holdings(lots) if len(t) > 10 and any(c.isdigit() for c in t)]
    out.append(Check("No leverage, options or shorting", not neg and not opts and cash >= -1e-9,
                     "none" if not neg and not opts else ", ".join(neg + opts)))
    if "smid_total" in m:
        smid = sum(x for t, x in stocks.items() if sectors.get(t + ":cap") in ("small", "mid"))
        out.append(Check("Small and mid caps", smid <= m["smid_total"] + 1e-9,
                         f"{smid:.1%} of the portfolio (max {m['smid_total']:.0%})"))
    if memos is not None:
        missing = [t for t in stocks if t not in memos]
        out.append(Check("Model and memo", not missing,
                         "every stock has both" if not missing else "missing: " + ", ".join(missing)))
    return out


def cap_for(ticker: str, m: dict[str, Any], sectors: dict[str, str]) -> float:
    """Size cap for one stock: small caps 3%, mid caps 5% (niche rules), others max_stock."""
    size = sectors.get(ticker + ":cap", "")
    if size == "small" and "max_small" in m:
        return float(m["max_small"])
    if size == "mid" and "max_mid" in m:
        return float(m["max_mid"])
    return float(m["max_stock"])


# ---------------------------------------------------------------- vs SPY over time
def series(lots: list[Lot], closes: dict[str, dict[str, float]], start: str
           ) -> tuple[list[str], list[float], list[float]]:
    """(days, portfolio value, SPY total-return value of the same start money)."""
    spy = closes.get("SPY", {})
    days = sorted(d for d in spy if d >= start)
    if not days:
        return [], [], []
    base_day = max([d for d in spy if d < start] or [days[0]])   # the close it was bought at
    start_val = mandate()["start_value"]
    port, bench = [], []
    for d in days:
        held: dict[str, float] = {}
        for x in lots:
            if x.date <= d:
                held[x.ticker] = held.get(x.ticker, 0.0) + x.shares
        v = 0.0
        for t, q in held.items():
            if t == "CASH":
                v += q
                continue
            c = closes.get(t, {})
            px = [c[k] for k in sorted(c) if k <= d]
            v += q * (px[-1] if px else 0.0)
        port.append(v)
        bench.append(start_val * spy[d] / spy[base_day])
    return days, port, bench


def daily_closes_adjusted(symbols: list[str], start: date) -> dict[str, dict[str, float]]:
    """Dividend-adjusted daily closes (total return), read-only market data."""
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from dotenv import dotenv_values

    from trading_bot.strategy.base import NY
    env = dotenv_values(ROOT / ".env")
    dc = StockHistoricalDataClient(env.get("ALPACA_API_KEY"), env.get("ALPACA_SECRET_KEY"))
    bars: Any = dc.get_stock_bars(StockBarsRequest(
        symbol_or_symbols=sorted(set(symbols)), timeframe=TimeFrame.Day, feed=DataFeed.IEX,
        adjustment=Adjustment.ALL,
        start=datetime(start.year, start.month, start.day, tzinfo=NY) - timedelta(days=10)))
    return {s: {b.timestamp.astimezone(NY).date().isoformat(): float(b.close) for b in bs}
            for s, bs in bars.data.items()}


# ---------------------------------------------------------------- sectors (SEC SIC codes)
SIC_SECTORS = [  # (first, last, sector) by SEC Standard Industrial Classification code
    (100, 999, "Materials"), (1000, 1499, "Materials"), (1300, 1399, "Energy"),
    (1500, 1799, "Industrials"), (2000, 2199, "Consumer Staples"), (2200, 2399, "Consumer Disc."),
    (2400, 2799, "Materials"), (2800, 2829, "Materials"), (2830, 2836, "Health Care"),
    (2840, 2899, "Consumer Staples"), (2900, 2999, "Energy"), (3000, 3499, "Materials"),
    (3500, 3569, "Industrials"), (3570, 3579, "Information Tech."), (3580, 3659, "Industrials"),
    (3660, 3679, "Information Tech."), (3680, 3799, "Industrials"), (3800, 3849, "Industrials"),
    (3841, 3851, "Health Care"), (3852, 3999, "Industrials"), (4000, 4799, "Industrials"),
    (4800, 4899, "Communication"), (4900, 4999, "Utilities"), (5000, 5199, "Industrials"),
    (5200, 5999, "Consumer Disc."), (6000, 6499, "Financials"), (6500, 6799, "Real Estate"),
    (7000, 7369, "Consumer Disc."), (7370, 7379, "Information Tech."), (7380, 7999, "Industrials"),
    (8000, 8099, "Health Care"), (8100, 8999, "Industrials"),
]


def sector_from_sic(sic: int) -> str:
    hit = "Unknown"
    for a, b, s in SIC_SECTORS:   # later, narrower ranges win
        if a <= sic <= b:
            hit = s
    return hit


def sector_of(ticker: str) -> str:
    """Sector from the SEC's company record (cached in research/fund/sectors.json)."""
    cache = json.loads(SECTORS.read_text()) if SECTORS.exists() else {}
    if ticker in cache:
        return str(cache[ticker])
    if ticker in ("SPY", "CASH"):
        return "Index" if ticker == "SPY" else "Cash"
    import importlib.util
    spec = importlib.util.spec_from_file_location("bm", ROOT / "research_desk" / "build_model.py")
    assert spec and spec.loader
    bm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bm)
    cik, _ = bm.cik_for(ticker)
    req = urllib.request.Request(f"https://data.sec.gov/submissions/CIK{cik:010d}.json",
                                 headers={"User-Agent": bm.user_agent()})
    with urllib.request.urlopen(req, timeout=30) as r:
        sub = json.loads(r.read())
    sec = sector_from_sic(int(sub.get("sic") or 0))
    cache[ticker] = sec
    SECTORS.parent.mkdir(parents=True, exist_ok=True)
    SECTORS.write_text(json.dumps(cache, indent=1))
    return sec


# ---------------------------------------------------------------- status (CLI for the team)
def status(today: date | None = None) -> dict[str, Any]:
    """Everything about the model portfolio, as plain data (read-only)."""
    from trading_bot.strategy.base import NY
    today = today or datetime.now(NY).date()
    lots = read_portfolio()
    m = mandate()
    tickers = sorted(set(holdings(lots)) - {"CASH"} | {"SPY"})
    closes = daily_closes_adjusted(tickers, date.fromisoformat(m["start_date"]) - timedelta(days=5))
    prices = {t: c[max(c)] for t, c in closes.items() if c}
    sectors = {t: sector_of(t) for t in tickers}
    memos = {p.stem.split("-", 3)[-1].upper() for p in (RESEARCH / "pitches").glob("*.json")}
    days, port, bench = series(lots, closes, m["start_date"])
    v = value(lots, prices)
    return {
        "as_of": max(closes.get("SPY", {"": 0})), "value": v, "start_value": m["start_value"],
        "return_pct": v / m["start_value"] - 1,
        "spy_pct": bench[-1] / m["start_value"] - 1 if bench else 0.0,
        "vs_spy_usd": v - (bench[-1] if bench else m["start_value"]),
        "weights": weights(lots, prices), "sectors": sectors,
        "checks": [c.__dict__ for c in check(lots, prices, sectors, memos)],
        "holdings": len(set(holdings(lots)) - {"SPY", "CASH"}),
        "decisions": decisions()[-10:], "series": {"days": days, "portfolio": port,
                                                     "spy": bench},
    }


def main() -> int:
    print(json.dumps(status(), indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
