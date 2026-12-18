"""Mia's niche screen: US-listed small and mid caps the big funds overlook.

    uv run python -m trading_bot.company.screen            # screen + save to research/pipeline/
    uv run python -m trading_bot.company.screen --prices   # (Mac only) refresh the price snapshot

Data (free, legitimate, cited): SEC EDGAR (exchange list, shares outstanding, revenue, net income,
operating cash flow, industry code) and prices/volume from the read-only market-data snapshot the
Mac publishes to the private research repo (research/data/prices.json). No trading keys are ever
needed on GitHub. Analyst counts aren't in any free data set: they are marked unknown, and the
pitch checks the company's own investor-relations "analyst coverage" page (cited) instead.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from trading_bot.company.roles import ROOT

RESEARCH = ROOT / "research"
PRICES = RESEARCH / "data" / "prices.json"
CACHE = ROOT / "data" / "sec_cache" / "frames"
MANDATE = ROOT / "company" / "fund" / "mandate.yaml"
SEC = "https://data.sec.gov/api/xbrl/frames/{tax}/{tag}/{unit}/{period}.json"
REVENUE_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]
_last = 0.0


def user_agent() -> str:
    ua = os.environ.get("SEC_USER_AGENT", "")
    env = ROOT / ".env"
    if not ua and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("SEC_USER_AGENT="):
                ua = line.split("=", 1)[1].strip().strip("\"'")
    if not ua:
        raise SystemExit("SEC_USER_AGENT is missing (the SEC needs a name and email).")
    return ua


def sec_json(url: str, name: str, max_age_s: float = 86400) -> Any:
    """Polite, cached SEC download (at most ~9 requests a second)."""
    global _last
    path = CACHE / name
    if path.exists() and time.time() - path.stat().st_mtime < max_age_s:
        return json.loads(path.read_text())
    wait = 0.11 - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": user_agent()})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
    _last = time.time()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return json.loads(body)


def frame(tax: str, tag: str, unit: str, period: str) -> dict[int, float]:
    try:
        d = sec_json(SEC.format(tax=tax, tag=tag, unit=unit, period=period),
                     f"{tag}_{period}.json")
    except OSError:
        return {}
    return {int(x["cik"]): float(x["val"]) for x in d.get("data", [])}


def rules() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(MANDATE.read_text())["niche"]
    return data


@dataclass
class Row:
    ticker: str
    name: str
    exchange: str
    cik: int
    market_cap: float | None
    price: float | None
    adv_usd: float | None          # average daily dollar volume, 20 days
    revenue: float | None
    revenue_prev: float | None
    growth: float | None
    net_income: float | None
    cfo: float | None
    cap_class: str
    analysts: str
    result: str                    # kept | cut
    why: str


def screen(today: date | None = None, prices: dict[str, Any] | None = None) -> list[Row]:
    today = today or date.today()
    r = rules()
    ex = sec_json("https://www.sec.gov/files/company_tickers_exchange.json", "exchange.json",
                  7 * 86400)
    year = today.year - 1                     # last full year of 10-K numbers
    rev = {}
    rev_prev = {}
    for tag in REVENUE_TAGS:
        for k, v in frame("us-gaap", tag, "USD", f"CY{year}").items():
            rev[k] = max(rev.get(k, 0.0), v)
        for k, v in frame("us-gaap", tag, "USD", f"CY{year - 1}").items():
            rev_prev[k] = max(rev_prev.get(k, 0.0), v)
    ni = frame("us-gaap", "NetIncomeLoss", "USD", f"CY{year}")
    cfo = frame("us-gaap", "NetCashProvidedByUsedInOperatingActivities", "USD", f"CY{year}")
    shares: dict[int, float] = {}
    for q in (f"CY{today.year}Q{n}I" for n in (3, 2, 1)):     # newest cover-page counts
        for k, v in frame("dei", "EntityCommonStockSharesOutstanding", "shares", q).items():
            shares.setdefault(k, v)
    prices = prices if prices is not None else load_prices()
    out: list[Row] = []
    seen: set[int] = set()
    for cik, name, ticker, exch in ex["data"]:
        if not ticker or cik in seen or "-" in ticker or "." in ticker:
            continue                          # one share class per company; no units/warrants
        seen.add(cik)
        p = prices.get(ticker, {})
        price, adv = p.get("price"), p.get("adv_usd")
        sh = shares.get(cik)
        mcap = price * sh if price and sh else None
        rv, rp = rev.get(cik), rev_prev.get(cik)
        g = rv / rp - 1 if rv and rp else None
        why: list[str] = []
        if exch in (None, "OTC"):
            why.append("not on a major exchange (OTC or unknown)")
        if mcap is None:
            why.append("no market cap (no price or share count)")
        elif mcap < r["min_market_cap"]:
            why.append(f"too small (${mcap / 1e6:,.0f}M)")
        elif mcap > r["max_market_cap"]:
            why.append(f"too big (${mcap / 1e9:,.1f}B): already owned through SPY")
        if price is not None and price <= r["min_price"]:
            why.append(f"price ${price:.2f} is $5 or under")
        if adv is not None and adv < r["min_adv_usd"]:
            why.append(f"trades only ${adv / 1e6:,.1f}M a day")
        if not rv or rv < r["min_revenue"]:
            why.append("no real revenue (pre-revenue, SPAC or shell)")
        cls = "" if mcap is None else ("small" if mcap < r["small_cap_below"] else "mid")
        kept = not why
        note = []
        if kept and ni.get(cik, 0.0) < 0:
            note.append("loses money: the pitch must show the path to positive cash flow")
        if kept and cfo.get(cik) is not None and cfo[cik] < 0:
            note.append("operating cash flow is negative")
        out.append(Row(ticker, name, exch or "", cik, mcap, price, adv, rv, rp, g, ni.get(cik),
                       cfo.get(cik), cls, "unknown (check the company's IR coverage page)",
                       "kept" if kept else "cut", "; ".join(why or note or ["passes every rule"])))
    return out


def shortlist(rows: list[Row], n: int = 12) -> list[Row]:
    """The best-looking kept names: growing, cash-generating, smaller first."""
    kept = [r for r in rows if r.result == "kept"]

    def score(r: Row) -> float:
        """Steady growers that already make cash. A jump over +80% in a year is usually a
        one-off (a deal, a merger, a reporting change), so it gets no growth credit."""
        g = r.growth or 0.0
        g_pts = min(g, 0.5) if 0.05 <= g <= 0.8 else 0.0
        cfo_m = (r.cfo or 0) / r.revenue if r.revenue else 0.0
        profitable = 0.15 if (r.net_income or 0) > 0 else -0.2
        return g_pts * 2 + max(min(cfo_m, 0.35), -0.35) + profitable \
            - (r.market_cap or 0) / 4e10
    return sorted(kept, key=score, reverse=True)[:n]


def load_prices() -> dict[str, Any]:
    if not PRICES.exists():
        return {}
    data: dict[str, Any] = json.loads(PRICES.read_text()).get("prices", {})
    return data


def snapshot_prices(tickers: list[str]) -> dict[str, Any]:
    """(Mac only, read-only market data) last close and 20-day average dollar volume."""
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    from dotenv import dotenv_values

    env = dotenv_values(ROOT / ".env")
    dc = StockHistoricalDataClient(env.get("ALPACA_API_KEY"), env.get("ALPACA_SECRET_KEY"))
    out: dict[str, Any] = {}
    start = datetime.now() - timedelta(days=40)
    for k in range(0, len(tickers), 200):
        batch = tickers[k:k + 200]
        try:
            bars: Any = dc.get_stock_bars(StockBarsRequest(
                symbol_or_symbols=batch, timeframe=TimeFrame.Day, feed=DataFeed.IEX, start=start))
        except Exception:  # noqa: BLE001, S112 - skip a bad batch, keep going
            continue
        for s, bs in bars.data.items():
            if not bs:
                continue
            last = bs[-20:]
            # IEX is a slice of all trading: scale its volume up to the whole market (IEX is
            # roughly 2-3% of US volume); marked as an estimate in the source line.
            adv = sum(b.close * b.volume for b in last) / len(last) / r_iex_share()
            out[s] = {"price": float(bs[-1].close), "adv_usd": float(adv),
                      "day": bs[-1].timestamp.date().isoformat()}
    PRICES.parent.mkdir(parents=True, exist_ok=True)
    PRICES.write_text(json.dumps({
        "_": "data: last close and estimated 20-day average dollar volume (IEX volume scaled "
             "to the whole market), from read-only market data on Jake's Mac. No keys here.",
        "as_of": datetime.now().isoformat(timespec="minutes"), "prices": out}, indent=0))
    return out


def r_iex_share() -> float:
    return float(rules().get("iex_share_of_volume", 0.025))


def save(rows: list[Row], week: str) -> Path:
    d = RESEARCH / "pipeline" / week
    d.mkdir(parents=True, exist_ok=True)
    with (d / "screen.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticker", "name", "exchange", "market_cap", "price", "adv_usd", "revenue",
                    "growth", "net_income", "cfo", "cap_class", "analysts", "result", "why"])
        for r in sorted(rows, key=lambda r: (r.result != "kept", r.ticker)):
            w.writerow([r.ticker, r.name, r.exchange, r.market_cap, r.price, r.adv_usd,
                        r.revenue, r.growth, r.net_income, r.cfo, r.cap_class, r.analysts,
                        r.result, r.why])
    kept = [r for r in rows if r.result == "kept"]
    (d / "screen.json").write_text(json.dumps({
        "week": week, "rules": rules(), "universe": len(rows), "kept": len(kept),
        "shortlist": [asdict(r) for r in shortlist(rows)],
        "sources": ["SEC EDGAR company_tickers_exchange.json",
                    ("SEC EDGAR XBRL frames: revenue, net income, operating cash flow (CY"
                    f"{date.today().year - 1}), shares outstanding (cover pages)"),
                    "research/data/prices.json: last close + est. 20-day $ volume"]},
        indent=1, default=str))
    return d


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prices", action="store_true", help="refresh the price snapshot (Mac)")
    ap.add_argument("--week", default=date.today().strftime("%G-W%V"))
    a = ap.parse_args()
    if a.prices:
        ex = sec_json("https://www.sec.gov/files/company_tickers_exchange.json", "exchange.json",
                      7 * 86400)
        tick = sorted({t for _, _, t, e in ex["data"] if t and e not in (None, "OTC")
                       and "-" not in t and "." not in t})
        print(f"{len(snapshot_prices(tick))} prices saved")
        return 0
    rows = screen()
    d = save(rows, a.week)
    kept = [r for r in rows if r.result == "kept"]
    print(f"{len(rows)} screened, {len(kept)} kept -> {d.relative_to(ROOT)}")
    for r in shortlist(rows):
        print(f"  {r.ticker:6} {r.name[:34]:34} ${(r.market_cap or 0) / 1e9:5.2f}B "
              f"growth {(r.growth or 0):+.0%} {r.why}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
