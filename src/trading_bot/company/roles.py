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
DESKS = {"hq": "Fund", "swift": "Bot lab", "steady": "Research"}


@dataclass(frozen=True)
class Role:
    key: str        # the slash command, without "/"
    name: str
    title: str
    desk: str       # hq (the fund) | swift (Bot lab) | steady (Research)
    makes: str      # the final product, in plain words
    often: str      # how often, in plain words


ROLES = [
    Role("ava", "Ava", "Head of Research", "steady",
         "Owns every pitch and the analyst view; quarterly review of each holding",
         "Pitches about once a week; reviews quarterly"),
    Role("mia", "Mia", "Research Associate", "steady",
         "Ideas, SEC data, the first Excel model + Comps, pitches on smaller companies",
         "Research week, Monday to Friday"),
    Role("rosa", "Rosa", "Portfolio Risk Analyst", "hq",
         "Size proposals before every decision; the weekly risk check",
         "Weekly, Sunday"),
    Role("quinn", "Quinn", "Markets & Performance Analyst", "hq",
         "Weekly market rundown; portfolio vs SPY with what helped and hurt",
         "Weekly, Sunday 6 PM ET"),
    Role("theo", "Theo", "Quant (Bot lab)", "swift",
         "A short Bot lab note; tests on years of past data (needs Part D)",
         "Monthly, first weekend"),
    Role("hq-memo", "HQ", "Monthly letter", "hq",
         "The monthly letter: how we did vs SPY, what we bought and why, what's next",
         "Monthly, first weekend"),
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


def first_weekend(d: date) -> bool:
    """The first Saturday of the month and the Sunday after it."""
    return (d.weekday() == 5 and d.day <= 7) or (d.weekday() == 6 and 2 <= d.day <= 8)


def due_today(role: str, today: date) -> bool:
    wd = today.weekday()   # Monday 0 ... Sunday 6
    if role in ("quinn", "rosa"):
        return wd == 6
    if role in ("hq-memo", "theo"):
        return first_weekend(today)
    return False         # ava and mia: the research week and on request


def todo(now: datetime, items: list[Product]) -> list[tuple[Role, bool, str]]:
    """(role, made today?, when) for every product due today."""
    day = now.date().isoformat()
    out = []
    for r in ROLES:
        if not due_today(r.key, now.date()):
            continue
        made = any(p.role == r.key and p.day == day for p in items)
        early = r.key == "quinn" and now.hour < 18
        when = "after 6 PM" if early else "today"
        out.append((r, made, when))
    return out
