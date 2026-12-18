"""Quinn, quant trader: the daily ranking of every strategy by % gain, vs SPY, with trade counts.

    uv run python -m trading_bot.company.quinn            # today (New York time)
    uv run python -m trading_bot.company.quinn 2026-12-18

Reads the bot's saved results (reports/daily/results.csv) and order ledger (data/paper.sqlite);
SPY's move comes from read-only market data. Writes company/reports/swift/<day>-quinn.md + .csv.
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
from datetime import datetime
from pathlib import Path

from trading_bot.company.roles import ROOT, product_path
from trading_bot.company.rosa import ny_day_bounds
from trading_bot.execution.daily_report import ranking
from trading_bot.strategy.base import NY

RESULTS = ROOT / "reports" / "daily" / "results.csv"


def trade_counts(day: str, path: Path = ROOT / "data" / "paper.sqlite") -> dict[str, int]:
    """Filled orders per strategy on that day."""
    if not path.exists():
        return {}
    a, b = ny_day_bounds(day)
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = db.execute("SELECT strategy, COUNT(*) FROM orders WHERE filled_qty > 0 AND "
                          "ts_ns >= ? AND ts_ns < ? GROUP BY strategy",
                          (int(a.timestamp() * 1e9), int(b.timestamp() * 1e9))).fetchall()
    finally:
        db.close()
    return {s: int(n) for s, n in rows}


def build(day: str, rows: list[tuple[str, float, float, float]], trades: dict[str, int],
          spy_day: float | None, spy_week: float | None) -> tuple[str, list[list[str]]]:
    """(markdown, csv rows). Pure."""
    table = [["rank", "strategy", "day_pct", "day_usd", "week_pct", "trades", "beat_spy_today"]]
    if not rows:
        return ((f"No results were saved for {day} (no trading, or the bot hasn't finished).\n\n"
                f"# Daily ranking {day}\n"), table)
    best, worst = rows[0], rows[-1]
    beat = sum(p > spy_day for _, p, _, _ in rows) if spy_day is not None else None
    spy_txt = f"SPY {spy_day:+.2%}" if spy_day is not None else "SPY not available"
    first = (f"On {day}, the best of {len(rows)} strategies was {best[0]} at {best[1]:+.2%} "
             f"and the worst was {worst[0]} at {worst[1]:+.2%} ({spy_txt}"
             + (f"; {beat} beat SPY)." if beat is not None else ")."))
    lines = [first, "", f"# Daily ranking {day} (paper account, fake money)", "",
             f"**SPY itself:** {spy_day:+.2%} today" + (f", {spy_week:+.2%} this week"
                                                         if spy_week is not None else "")
             if spy_day is not None else "**SPY itself:** price not available", "",
             "| # | Strategy | Today % | Today $ | Week so far % | Trades | Beat SPY? |",
             "|---|---|---|---|---|---|---|"]
    for i, (s, p, w, usd) in enumerate(rows, 1):
        n = trades.get(s, 0)
        b = "" if spy_day is None else ("yes" if p > spy_day else "no")
        lines.append(f"| {i} | {s} | {p:+.2%} | {usd:+,.2f} | {w:+.2%} | {n} | {b} |")
        table.append([str(i), s, f"{p:.6f}", f"{usd:.2f}", f"{w:.6f}", str(n), b])
    lines += ["", ("% = the day's profit divided by the strategy's pretend balance (its slice). "
              "Trades = filled orders. One day is far too few to judge any strategy.")]
    return "\n".join(lines) + "\n", table


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("day", nargs="?", default=datetime.now(NY).date().isoformat(),
                    help="YYYY-MM-DD (default: today, New York time)")
    day = ap.parse_args().day
    from trading_bot.dashboard.data import spy_daily_closes, spy_moves
    try:
        spy_day, spy_week = spy_moves(spy_daily_closes(), day)
    except Exception as e:  # noqa: BLE001 - the table still works without SPY
        print(f"(SPY price not available: {type(e).__name__})")
        spy_day = spy_week = None
    md, table = build(day, ranking(RESULTS, day), trade_counts(day), spy_day, spy_week)
    out = product_path("quinn", day)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md)
    with out.with_suffix(".csv").open("w", newline="") as f:
        f.write("# data: daily strategy ranking (paper account, fake money)\n")
        csv.writer(f).writerows(table)
    print(md)
    print(f"(saved: {out.relative_to(ROOT)} and .csv)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
