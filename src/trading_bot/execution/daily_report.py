"""The 4:05 PM daily ranking: every strategy's % gain for the day and for the week so far.

Each day's result per strategy is added to reports/daily/results.csv (data: day, strategy,
balance at the start of the day, profit that day). The table is saved as
reports/daily/<day>.md and printed. The week starts on Monday; the week's % compounds the
days. SPY's own % change for the day (and week) is shown at the top to compare with.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

HEADER = ["day", "strategy", "start_balance", "day_pnl"]


def record_day(path: Path, day: str, rows: list[tuple[str, float, float]]) -> None:
    """Add (or replace) one day's results: rows of (strategy, start balance, profit)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    old = [r for r in read(path) if r["day"] != day]
    with path.open("w", newline="") as f:
        f.write("# data: each day's result per strategy (paper account, fake money)\n")
        w = csv.writer(f)
        w.writerow(HEADER)
        for r in old:
            w.writerow([r[h] for h in HEADER])
        for label, start, pnl in rows:
            w.writerow([day, label, f"{start:.4f}", f"{pnl:.4f}"])


def read(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open() as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def ranking(path: Path, day: str) -> list[tuple[str, float, float, float]]:
    """(strategy, day %, week %, day $) for `day`, best day % first."""
    d = date.fromisoformat(day)
    monday = (d - timedelta(days=d.weekday())).isoformat()
    week: dict[str, float] = {}
    today: dict[str, tuple[float, float]] = {}
    for r in sorted(read(path), key=lambda r: r["day"]):
        if not monday <= r["day"] <= day:
            continue
        start, pnl = float(r["start_balance"]), float(r["day_pnl"])
        pct = pnl / start if start else 0.0
        week[r["strategy"]] = (1 + week.get(r["strategy"], 0.0)) * (1 + pct) - 1
        if r["day"] == day:
            today[r["strategy"]] = (pct, pnl)
    out = [(s, p, week[s], pnl) for s, (p, pnl) in today.items()]
    return sorted(out, key=lambda x: (-x[1], x[0]))


def table(path: Path, day: str, spy_day: float | None, spy_week: float | None) -> str:
    rows = ranking(path, day)
    spy = (f"SPY itself: {spy_day:+.2%} today, {spy_week:+.2%} this week"
           if spy_day is not None and spy_week is not None else "SPY itself: price not available")
    lines = [f"# Daily ranking {day} (data: paper account, fake money)", "", f"**{spy}**", "",
             "| # | Strategy | Today % | Today $ | Week so far % |",
             "|---|---|---|---|---|"]
    for i, (s, p, w, pnl) in enumerate(rows, 1):
        lines.append(f"| {i} | {s} | {p:+.2%} | {pnl:+,.2f} | {w:+.2%} |")
    if not rows:
        lines.append("| | no results recorded for this day | | | |")
    return "\n".join(lines) + "\n"


def save(path: Path, day: str, spy_day: float | None, spy_week: float | None) -> Path:
    out = path.parent / f"{day}.md"
    out.write_text(table(path, day, spy_day, spy_week))
    return out
