"""The team (5 roles + the HQ memo), where their products are saved, and what is due today.

Products: company/reports/<desk>/<YYYY-MM-DD>-<role>[-<extra>].<md|csv|xlsx>, first line of a
.md file = a one-sentence summary. Pure file reading, no network.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
COMPANY = ROOT / "company"
REPORTS = COMPANY / "reports"
PRIVATE = COMPANY / "private"
DESKS = {"hq": "HQ", "swift": "Swift desk", "steady": "Steady desk"}


@dataclass(frozen=True)
class Role:
    key: str        # the slash command, without "/"
    name: str
    title: str
    desk: str       # hq | swift | steady
    makes: str      # the final product, in plain words
    often: str      # how often, in plain words


ROLES = [
    Role("quinn", "Quinn", "Quant trader", "swift",
         "Daily ranking of all strategies by % gain, vs SPY, with trade counts",
         "Every trading day after 4:05 PM New York time"),
    Role("rosa", "Rosa", "Risk manager", "swift",
         "Daily risk check: PASS or FAIL with a list of issues (read-only)",
         "Every trading day after 4:05 PM New York time"),
    Role("theo", "Theo", "Tester", "swift",
         "Weekly test report: which strategies still make money after costs on past data",
         "Weekly, Saturday (needs Part D first)"),
    Role("ava", "Ava", "Research analyst and teacher", "steady",
         "Excel model (3 statements + DCF) plus a one-page plain-English explanation",
         "When you ask, about once a week"),
    Role("mia", "Mia", "Scout and portfolio keeper", "steady",
         "Study list of 5 companies, plus your long-term portfolio vs SPY",
         "Monthly, first weekend of the month"),
    Role("hq-memo", "HQ memo", "Chief of staff", "hq",
         "One-page weekly memo: scoreboard, what went well, what broke, one thing to learn",
         "Weekly, Friday after 4:05 PM New York time"),
]
BY_KEY = {r.key: r for r in ROLES}
_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})-(.+)\.(md|csv|xlsx)$")


@dataclass(frozen=True)
class Product:
    path: Path
    desk: str
    role: str
    day: str
    summary: str


def product_path(role: str, day: str, extra: str = "", ext: str = "md") -> Path:
    r = BY_KEY[role]
    tail = f"-{extra}" if extra else ""
    return REPORTS / r.desk / f"{day}-{role}{tail}.{ext}"


def _role_of(rest: str) -> str | None:
    for key in sorted(BY_KEY, key=len, reverse=True):   # "hq-memo" before shorter names
        if rest == key or rest.startswith(key + "-"):
            return key
    return None


def products(reports: Path = REPORTS) -> list[Product]:
    """Every product file, newest first."""
    out = []
    for p in reports.glob("*/*"):
        m = _NAME.match(p.name)
        role = _role_of(m.group(2)) if m else None
        if not m or role is None or p.parent.name not in DESKS:
            continue
        summary = ""
        if p.suffix == ".md":
            first = p.read_text(errors="replace").split("\n", 1)[0]
            summary = first.lstrip("# ").strip().strip("*").strip()
        out.append(Product(p, p.parent.name, role, m.group(1), summary))
    return sorted(out, key=lambda x: (x.day, x.path.stat().st_mtime), reverse=True)


def newest(role: str, items: list[Product], ext: str = ".md") -> Product | None:
    return next((p for p in items if p.role == role and p.path.suffix == ext), None)


def due_today(role: str, today: date) -> bool:
    wd = today.weekday()   # Monday 0 ... Sunday 6 (market holidays are not skipped)
    if role in ("quinn", "rosa"):
        return wd < 5
    if role == "hq-memo":
        return wd == 4
    if role == "theo":
        return wd == 5
    if role == "mia":   # the first Saturday of the month and the Sunday after it
        return (wd == 5 and today.day <= 7) or (wd == 6 and 2 <= today.day <= 8)
    return False         # ava: only when Jake asks


def todo(now: datetime, items: list[Product]) -> list[tuple[Role, bool, str]]:
    """(role, made today?, when) for every product due today."""
    day = now.date().isoformat()
    out = []
    for r in ROLES:
        if not due_today(r.key, now.date()):
            continue
        made = any(p.role == r.key and p.day == day for p in items)
        after_close = r.key in ("quinn", "rosa", "hq-memo")
        early = after_close and (now.hour, now.minute) < (16, 5)
        when = "after 4:05 PM" if early else "now"
        out.append((r, made, when))
    return out
