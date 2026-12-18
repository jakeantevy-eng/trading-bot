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


def _pct(x: float) -> str:
    return f"{x:+.2%}"


def headline(day: str, rows: list[tuple[str, float, float, float]], spy_day: float | None) -> str:
    best, worst = rows[0], rows[-1]
    beat = sum(p > spy_day for _, p, _, _ in rows) if spy_day is not None else None
    if spy_day is not None and beat == 0:
        return (f"SPY's {_pct(spy_day)} day left all {len(rows)} strategies behind; "
                f"{best[0]} came closest at {_pct(best[1])}")
    if worst[1] < 0:
        return (f"{best[0]} led the pack at {_pct(best[1])} while {worst[0]} took the "
                f"worst hit at {_pct(worst[1])}")
    return f"{best[0]} topped {len(rows)} strategies at {_pct(best[1])} and nobody lost money"


def build(day: str, rows: list[tuple[str, float, float, float]], trades: dict[str, int],
          spy_day: float | None, spy_week: float | None) -> tuple[str, list[list[str]]]:
    """(markdown, csv rows), in the TEAM VOICE style. Pure."""
    table = [["rank", "strategy", "day_pct", "day_usd", "week_pct", "trades", "beat_spy_today"]]
    if not rows:
        return ((f"**No results were saved for {day} yet**\n\nEither the market was closed or the "
                "bot hasn't finished its day. The ranking appears after 4:05 PM ET.\n\n"
                "Next: check back after the close.\n"), table)
    for i, (s, pc, w, usd) in enumerate(rows, 1):
        b = "" if spy_day is None else ("yes" if pc > spy_day else "no")
        table.append([str(i), s, f"{pc:.6f}", f"{usd:.2f}", f"{w:.6f}", str(trades.get(s, 0)), b])
    best, worst = rows[0], rows[-1]
    total_usd = sum(r[3] for r in rows)
    n_trades = sum(trades.get(r[0], 0) for r in rows)
    idle = sum(trades.get(r[0], 0) == 0 for r in rows)
    beat = sum(pc > spy_day for _, pc, _, _ in rows) if spy_day is not None else None
    spy_txt = (f"SPY did {_pct(spy_day)} on the day" + (f" and {_pct(spy_week)} for the week"
               if spy_week is not None else "")) if spy_day is not None else "SPY's move isn't available"
    p1 = (f"{best[0]} finished first at {_pct(best[1])} ({best[3]:+,.2f} dollars) and {worst[0]} "
          f"finished last at {_pct(worst[1])}. {spy_txt}"
          + (f", and {beat} of {len(rows)} strategies beat it." if beat is not None else "."))
    p2 = (f"All together the bot made {total_usd:+,.2f} dollars from {n_trades} filled orders. "
          + (f"{idle} strategies never traded and sat in cash, which can't keep up on a big up day. "
             if idle else "")
          + "One day is noise, so don't read much into any single name yet.")
    pick = rows[:3] + rows[-2:] if len(rows) > 5 else rows
    small = ["| # | Strategy | Today | Trades |", "|---|---|---|---|"] + [
        f"| {rows.index(r) + 1} | {r[0]} | {_pct(r[1])} | {trades.get(r[0], 0)} |" for r in pick]
    full = ["| # | Strategy | Today % | Today $ | Week so far % | Trades | Beat SPY? |",
            "|---|---|---|---|---|---|---|"] + [
        f"| {t[0]} | {t[1]} | {float(t[2]):+.2%} | {float(t[3]):+,.2f} | {float(t[4]):+.2%} | "
        f"{t[5]} | {t[6]} |" for t in table[1:]]
    md = "\n".join([f"**{headline(day, rows, spy_day)}**", "", p1, "", p2, "", *small, "",
                    ("Next: tomorrow's ranking after 4:05 PM ET. Theo's tests on years of data will "
                    "say far more than any single day."), "", "## All details", "",
                    (f"Daily ranking {day}, paper account (fake money). % = the day's profit divided "
                    "by the strategy's pretend balance."), "", *full]) + "\n"
    return md, table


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
