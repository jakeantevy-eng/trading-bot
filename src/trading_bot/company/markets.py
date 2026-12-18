"""Facts for Quinn's weekly market rundown (read-only market data, real numbers only).

    uv run python -m trading_bot.company.markets        # prints the week's moves as JSON
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from trading_bot.company import fund

WATCH = {"SPY": "S&P 500", "QQQ": "Nasdaq 100", "IWM": "small caps (Russell 2000)",
         "DIA": "Dow 30", "XLK": "tech", "XLF": "financials", "XLV": "health care",
         "XLE": "energy", "XLI": "industrials", "XLY": "consumer discretionary",
         "XLP": "consumer staples", "XLU": "utilities", "XLB": "materials",
         "XLRE": "real estate", "XLC": "communication", "TLT": "long Treasury bonds",
         "GLD": "gold"}


def week_moves(closes: dict[str, dict[str, float]], today: date) -> dict[str, dict[str, object]]:
    """% move over the last 5 trading days and since Jan 1 (dividend-adjusted)."""
    out = {}
    for s, name in WATCH.items():
        c = closes.get(s, {})
        days = sorted(d for d in c if d <= today.isoformat())
        if len(days) < 6:
            continue
        ytd_base = [d for d in days if d < f"{today.year}-01-01"]
        out[s] = {"what": name, "last_close_day": days[-1], "week_pct": c[days[-1]] / c[days[-6]] - 1,
                  "ytd_pct": (c[days[-1]] / c[ytd_base[-1]] - 1) if ytd_base else None}
    return out


def main() -> int:
    now = datetime.now()
    today = now.date()
    if now.weekday() < 5 and now.hour < 16:   # today's bar isn't finished: stop at yesterday
        today = today - timedelta(days=1)
    closes = fund.daily_closes_adjusted(list(WATCH), date(today.year - 1, 12, 15))
    print(json.dumps({"as_of": today.isoformat(), "moves": week_moves(closes, today),
                      "source": "Alpaca market data (IEX feed), dividend-adjusted daily closes"},
                     indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


