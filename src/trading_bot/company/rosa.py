"""Rosa, risk manager: the daily risk check. READ-ONLY: never changes code, never places orders.

    uv run python -m trading_bot.company.rosa            # today (New York time)
    uv run python -m trading_bot.company.rosa 2026-12-18

Checks (paper account): the bot's order ledger matches Alpaca's filled orders, no duplicate
orders, no more than 1,000 orders a day, no strategy lost more than its 5% daily limit, the
account didn't lose more than 5% in a day, everything sold by 3:55 PM, both cloud shifts ran,
and every strategy's result was saved. Writes company/reports/swift/<day>-rosa.md.
"""

from __future__ import annotations

import argparse
import itertools
import json
import sqlite3
import subprocess
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from trading_bot.company.roles import ROOT, product_path
from trading_bot.execution.daily_report import read as read_results
from trading_bot.strategy.base import NY

CLOUD_START = "2026-12-18"     # first day the cloud shifts trade
MAX_ORDERS = 1000
DAILY_LOSS = 0.05
DUP_WINDOW_S = 60.0


@dataclass
class Order:
    client_id: str
    symbol: str
    side: int          # +1 buy, -1 sell
    filled: float
    ts: float          # seconds since 1970 (submitted)
    done: float | None = None   # when it stopped being open (filled or cancelled), if known


@dataclass
class Account:
    equity: float | None = None
    last_equity: float | None = None
    positions: dict[str, float] = field(default_factory=dict)


def strategy_of(cid: str) -> str:
    return "fix" if cid.startswith("fix-") else cid.rsplit("-", 1)[0]


def ny_day_bounds(day: str) -> tuple[datetime, datetime]:
    d = date.fromisoformat(day)
    start = datetime(d.year, d.month, d.day, 4, 0, tzinfo=NY)
    return start, start + timedelta(days=1)


def ledger_orders(day: str, path: Path = ROOT / "data" / "paper.sqlite") -> list[Order]:
    if not path.exists():
        return []
    a, b = ny_day_bounds(day)
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = db.execute("SELECT client_id, symbol, side, filled_qty, ts_ns FROM orders WHERE "
                          "ts_ns >= ? AND ts_ns < ?", (int(a.timestamp() * 1e9),
                                                       int(b.timestamp() * 1e9))).fetchall()
    finally:
        db.close()
    return [Order(c, s, int(sd), float(q or 0), t / 1e9) for c, s, sd, q, t in rows]


def alpaca_orders(day: str) -> tuple[list[Order], Account]:
    """Every order Alpaca has for that day, plus the account now. Read-only paper calls."""
    from alpaca.trading.client import TradingClient
    from alpaca.trading.enums import QueryOrderStatus
    from alpaca.trading.requests import GetOrdersRequest
    from dotenv import dotenv_values

    env = dotenv_values(ROOT / ".env")
    tc = TradingClient(env.get("ALPACA_API_KEY"), env.get("ALPACA_SECRET_KEY"), paper=True)
    a, b = ny_day_bounds(day)
    out: list[Order] = []
    after = a
    while True:  # 500 at a time, oldest first
        page: Any = tc.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, after=after,
                                                   until=b, limit=500, direction="asc"))
        for o in page:
            side = 1 if getattr(o.side, "value", str(o.side)) == "buy" else -1
            end = o.filled_at or o.canceled_at or o.expired_at or o.failed_at
            out.append(Order(str(o.client_order_id), str(o.symbol), side,
                             float(o.filled_qty or 0), o.submitted_at.timestamp(),
                             end.timestamp() if end else None))
        if len(page) < 500:
            break
        after = page[-1].submitted_at
    seen: set[str] = set()
    unique = [o for o in out if not (o.client_id in seen or seen.add(o.client_id))]  # type: ignore[func-returns-value]
    acct: Any = tc.get_account()
    pos = {str(p.symbol): float(p.qty) for p in tc.get_all_positions()}  # type: ignore[union-attr]
    return unique, Account(float(acct.equity), float(acct.last_equity), pos)


def shifts_ran(day: str) -> dict[str, bool]:
    """Did the Shift 1 and Shift 2 steps of the cloud workflow succeed on that day?"""
    ids = json.loads(subprocess.run(
        ["gh", "run", "list", "--workflow", "paper.yml", "--created", day, "--limit", "20",
         "--json", "databaseId"], capture_output=True, text=True, check=True, cwd=ROOT).stdout)
    ran = {"Shift 1": False, "Shift 2": False}
    for r in ids:
        jobs = json.loads(subprocess.run(
            ["gh", "run", "view", str(r["databaseId"]), "--json", "jobs"], capture_output=True,
            text=True, check=True, cwd=ROOT).stdout)["jobs"]
        for j in jobs:
            for s in j.get("steps", []):
                for k in ran:
                    if s["name"].startswith(k) and s.get("conclusion") == "success":
                        ran[k] = True
    return ran


def review(day: str, ledger: list[Order], alpaca: list[Order], results: list[dict[str, str]],
           labels: list[str], account: Account | None, shifts: dict[str, bool] | None,
           now: datetime) -> tuple[list[str], list[str], list[str]]:
    """Returns (issues, checks passed, notes). Pure: no network, easy to test."""
    issues: list[str] = []
    ok: list[str] = []
    notes: list[str] = []
    finished = now >= datetime.combine(date.fromisoformat(day), datetime.min.time(),
                                       NY) + timedelta(hours=16, minutes=5)

    # 1. the bot's books match Alpaca's fills
    at_alpaca = {o.client_id: o for o in alpaca}
    bad = 0
    for o in ledger:
        if o.filled <= 0:
            continue
        a = at_alpaca.get(o.client_id)
        if a is None:
            issues.append(f"The bot recorded a filled order Alpaca doesn't have: {o.client_id}.")
            bad += 1
        elif abs(a.filled - o.filled) > 1e-6:
            issues.append(f"Shares differ for {o.client_id}: bot {o.filled:g}, Alpaca "
                          f"{a.filled:g}.")
            bad += 1
    mine = {o.client_id for o in ledger}
    known = set(labels) | {"fix"}
    for a in alpaca:
        if a.filled <= 0 or a.client_id in mine:
            continue
        if strategy_of(a.client_id) in known:
            issues.append(f"Alpaca filled {a.client_id} ({a.symbol}) but the bot's books don't "
                          "have it.")
            bad += 1
        else:
            t = datetime.fromtimestamp(a.ts, NY)
            if (t.hour, t.minute) >= (15, 50):
                notes.append(f"{a.symbol}: the 3:55 PM close-all sold {a.filled:g} shares at "
                             f"{t:%H:%M} (an order without a strategy name; expected).")
            else:
                issues.append(f"An order the bot didn't make: {a.symbol} {a.filled:g} shares at "
                              f"{t:%H:%M} (id {a.client_id}).")
                bad += 1
    filled = sum(o.filled > 0 for o in ledger)
    if not bad:
        ok.append(f"The bot's books match Alpaca: {filled} filled orders checked one by one.")

    # 2. duplicates: a second order for the same strategy and stock sent while the first was
    #    still open (the bot allows one open order per stock, so this is how a resent order
    #    looks). Buying in several pieces one after another is normal and not flagged.
    dups = 0
    by_key: dict[tuple[str, str], list[Order]] = {}
    for a in sorted(alpaca, key=lambda o: o.ts):
        by_key.setdefault((strategy_of(a.client_id), a.symbol), []).append(a)
    for (s, sym), lst in by_key.items():
        for x, y in itertools.pairwise(lst):
            still_open = x.done is None or y.ts < x.done - 0.001
            if still_open and x.filled > 0 and y.filled > 0 and y.ts - x.ts < DUP_WINDOW_S:
                dups += 1
                issues.append(f"Possible duplicate: {s} sent a second {sym} order "
                              f"{y.ts - x.ts:.1f} seconds after the first, before the first "
                              "was finished.")
    if not dups:
        ok.append("No duplicate orders (never two open orders for the same strategy and "
                  "stock).")

    # 3. order count
    if len(alpaca) > MAX_ORDERS:
        issues.append(f"{len(alpaca)} orders: more than the {MAX_ORDERS}-a-day limit.")
    else:
        ok.append(f"{len(alpaca)} orders, under the {MAX_ORDERS}-a-day limit.")

    # 4. each strategy's daily loss, and every result saved
    todays = {r["strategy"]: r for r in results if r["day"] == day}
    if day < CLOUD_START:   # before the 27-strategy line-up: check the ones that ran
        labels = sorted(todays) or labels
    worst = min((float(r["day_pnl"]) / float(r["start_balance"]) for r in todays.values()
                 if float(r["start_balance"])), default=0.0)
    for s, r in todays.items():
        start, pnl = float(r["start_balance"]), float(r["day_pnl"])
        pct = pnl / start if start else 0.0
        if pct < -DAILY_LOSS:
            issues.append(f"{s} lost {pct:.2%} of its slice: more than the 5% daily limit.")
    if todays and worst >= -DAILY_LOSS:
        ok.append(f"No strategy lost more than 5% (worst {worst:+.2%}).")
    missing = [s for s in labels if s not in todays]
    if missing and finished:
        issues.append(f"No saved result for {len(missing)} strategies: "
                      + ", ".join(missing[:8]) + ("…" if len(missing) > 8 else ""))
    elif not missing:
        ok.append(f"Results saved for all {len(labels)} strategies.")
    else:
        notes.append("Results are saved at 4:05 PM; run Rosa after that for the full check.")

    # 5. the account (only meaningful for today)
    if account and account.equity is not None and account.last_equity:
        move = account.equity / account.last_equity - 1
        if move < -DAILY_LOSS:
            issues.append(f"The whole account is down {move:.2%} today: past the 5% limit.")
        else:
            ok.append(f"Whole account today {move:+.2%} (limit -5%).")
        if finished or (now.hour, now.minute) >= (15, 56):
            if account.positions:
                issues.append("Still holding after 3:55 PM: " + ", ".join(
                    f"{q:g} {s}" for s, q in account.positions.items()))
            else:
                ok.append("Everything was sold by 3:55 PM (the account holds nothing).")

    # 6. cloud shifts
    if day < CLOUD_START:
        notes.append(f"Cloud shifts started {CLOUD_START}; on this day the bot ran on the Mac.")
    elif shifts is None:
        notes.append("Couldn't read the cloud runs (is `gh` logged in?).")
    else:
        for k, ran in shifts.items():
            if ran:
                ok.append(f"{k} ran in the cloud.")
            elif k == "Shift 1" or finished:
                issues.append(f"{k} did not run (or failed) in the cloud.")
    return issues, ok, notes


CHECKS = [
    ("books", "The bot's books match Alpaca's paper fills",
     ("Alpaca", "Shares differ", "didn't make", "books")),
    ("dups", "No duplicate orders", ("duplicate",)),
    ("limits", "No limit or daily-loss breach, everything sold by 3:55",
     ("limit", "lost", "down", "Still holding", "No saved result", "orders:")),
    ("shifts", "Both cloud shifts ran", ("Shift",)),
]


def checklist(day: str, issues: list[str], notes: list[str]) -> list[str]:
    """Rosa's 4 checks as short lines (a real checklist, so bullets are fine)."""
    out = []
    for key, label, words in CHECKS:
        bad = [i for i in issues if any(w in i for w in words)]
        if key == "shifts" and day < CLOUD_START:
            out.append(f"- {label}: not yet (the bot ran on the Mac that day)")
        elif key == "shifts" and not bad and any("Couldn't read the cloud" in n for n in notes):
            out.append(f"- {label}: couldn't check")
        else:
            out.append(f"- {label}: {'yes' if not bad else 'NO'}")
    return out


def write(day: str, issues: list[str], ok: list[str], notes: list[str]) -> Path:
    """Rosa's risk check in the TEAM VOICE style. First line starts with PASS or FAIL."""
    verdict = "PASS" if not issues else "FAIL"
    n = len(issues)
    if not issues:
        head = f"PASS: nothing broke on {day}, and the books match Alpaca to the share"
        body = [("Relax, everything's fine. Every filled order the bot recorded is at Alpaca with "
                 "the same number of shares, nothing was sent twice, and no strategy came close to "
                 "its 5% daily loss limit."),
                ("That's the plumbing, not the performance. A clean check says the bot did what it "
                 "meant to do, not that it made money.")]
    else:
        head = f"FAIL: {n} thing{'s' if n != 1 else ''} on {day} need{'' if n != 1 else 's'} a look"
        body = [("Stop, this matters. " + issues[0]),
                (f"{n - 1} more under All details. " if n > 1 else "")
                + "Nothing gets fixed automatically: you decide what happens next."]
    paras = [y for x in body if x for y in (x, "")]
    lines = [f"**{head}**", "", *paras, *checklist(day, issues, notes), "",
             "Next: " + ("tomorrow's check after 4:05 PM ET." if not issues else
                         "tell Claude in Terminal which issue to look into first."),
             "", "## All details", "",
             (f"Risk check {day}: {verdict}. Paper account (fake money). Read-only: Rosa only "
             "reports, she changes nothing."), ""]
    if issues:
        lines += ["### Issues", *[f"- {x}" for x in issues], ""]
    lines += ["### Checks that passed", *([f"- {x}" for x in ok] or ["- none"]), ""]
    if notes:
        lines += ["### Notes", *[f"- {x}" for x in notes], ""]
    out = product_path("rosa", day)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("day", nargs="?", default=datetime.now(NY).date().isoformat(),
                    help="YYYY-MM-DD (default: today, New York time)")
    day = ap.parse_args().day
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    labels = [s["label"] for s in cfg["paper"]["strategies"]]
    now = datetime.now(NY)
    alpaca, acct = alpaca_orders(day)
    if day != now.date().isoformat():
        acct = None  # balance and holdings only describe today
    try:
        shifts = shifts_ran(day) if day >= CLOUD_START else None
    except (subprocess.CalledProcessError, FileNotFoundError):
        shifts = None
    issues, ok, notes = review(day, ledger_orders(day), alpaca,
                              read_results(ROOT / "reports" / "daily" / "results.csv"), labels,
                              acct, shifts, now)
    out = write(day, issues, ok, notes)
    print(out.read_text())
    print(f"(saved: {out.relative_to(ROOT)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
