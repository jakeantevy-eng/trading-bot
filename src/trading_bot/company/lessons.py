"""Lesson of the day: one short plain-English idea a day from the 8-week learning path, with a
real example from Jake's research models (research_desk/models/<TICKER>_facts.json).
No questions, just an explanation. Progress is saved in company/private/learning.json.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from trading_bot.company.roles import PRIVATE, ROOT

LEARNING = PRIVATE / "learning.json"
MODELS = ROOT / "research_desk" / "models"

WEEKS = [
    "Week 1: the income statement",
    "Week 2: margins",
    "Week 3: the balance sheet",
    "Week 4: the cash flow statement",
    "Week 5: how the three statements connect",
    "Week 6: DCF, a dollar later is worth less",
    "Week 7: DCF, the terminal value",
    "Week 8: DCF as a range of what you'd have to believe",
]


def money(m: float) -> str:
    """$ millions in words: 331839 -> '$331.8 billion'."""
    a = abs(m)
    s = f"${a / 1000:,.1f} billion" if a >= 1000 else f"${a:,.0f} million"
    return ("minus " if m < 0 else "") + s


Facts = dict[str, Any]


@dataclass(frozen=True)
class Lesson:
    id: str
    week: int          # 1-8
    title: str
    text: Callable[[Facts], str]


def _c(f: Facts, k: str) -> str:
    return f"({f['ticker']} model, {f['cells'][k]})"


LESSONS = [
    Lesson("is-1", 1, "Revenue is the top line", lambda f: (
        f"Revenue is everything customers paid in a year. {f['name']} took in "
        f"{money(f['rev'])} in {f['year']} {_c(f, 'rev')}. Every other line on the income "
        "statement is taken away from this number.")),
    Lesson("is-2", 1, "From revenue to net income", lambda f: (
        f"Read the income statement top to bottom: revenue, minus costs, minus tax. Of "
        f"{f['name']}'s {money(f['rev'])}, {money(f['ni'])} was left as net income "
        f"{_c(f, 'ni')}: about {f['ni'] / f['rev'] * 100:.0f} cents of every dollar.")),
    Lesson("m-1", 2, "Gross margin", lambda f: (
        f"Gross margin = (revenue - direct costs) / revenue. {f['name']}'s went from "
        f"{f['gm_first']:.1%} in {f['first_year']} to {f['gm']:.1%} in {f['year']} "
        f"{_c(f, 'gm')}. A change of a point or two on sales this big is billions of dollars.")),
    Lesson("m-2", 2, "Operating margin vs net margin", lambda f: (
        f"Operating margin counts only the business itself: {f['om']:.1%} for {f['name']} "
        f"{_c(f, 'om')}. Net margin ({f['nm']:.1%}, {f['cells']['nm']}) also includes interest, "
        "investment gains and tax, which can jump around for one-time reasons.")),
    Lesson("bs-1", 3, "Assets = liabilities + equity", lambda f: (
        f"Everything a company owns was paid for by borrowing or by owners. {f['name']} owns "
        f"{money(f['assets'])} {_c(f, 'assets')}, owes {money(f['liab'])} "
        f"({f['cells']['liab']}), and the rest, {money(f['equity'])}, belongs to owners. The "
        f"check row ({f['cells']['bs_check']}) shows 0 because the two sides always match.")),
    Lesson("bs-2", 3, "Net cash: the cushion", lambda f: (
        f"Net cash = cash and investments minus all debt. For {f['name']} it is "
        f"{money(f['net_cash'])} (Ratios tab, Net cash row). Positive means it could pay off "
        "every loan today and still have money left.")),
    Lesson("cf-1", 4, "Profit is not cash", lambda f: (
        f"Net income includes things that use no cash, like depreciation and stock paid to "
        f"staff. {f['name']} earned {money(f['ni'])} but its business brought in "
        f"{money(f['cfo'])} of real cash {_c(f, 'cfo')}. Comparing the two is a quick health "
        "check.")),
    Lesson("cf-2", 4, "Capex and free cash flow", lambda f: (
        f"Capex is money spent on buildings and equipment: {money(-f['capex'])} for "
        f"{f['name']} in {f['year']} ({f['cells']['capex']}), vs {money(-f['capex_first'])} in "
        f"{f['first_year']}. Cash from operations minus capex is free cash flow: "
        f"{money(f['fcf'])} {_c(f, 'fcf')}.")),
    Lesson("link-1", 5, "Net income starts the cash flow statement", lambda f: (
        f"The first line of the Cash Flow tab ({f['cells']['cf_ni']}) is green: it is pulled "
        f"straight from net income on the Income Statement ({f['cells']['ni']}). That is how the "
        "statements connect: profit flows in, then the cash flow statement adjusts it to real "
        "cash.")),
    Lesson("link-2", 5, "Where the free cash went", lambda f: (
        f"Free cash can go back to owners. In {f['year']} {f['name']} spent "
        f"{money(-f['buyback'])} buying back its own shares ({f['cells']['buyback']}) and paid "
        f"{money(-f['div'])} in dividends, out of {money(f['fcf'])} of free cash flow.")),
    Lesson("dcf-1", 6, "A dollar later is worth less", lambda f: (
        "If you demand 9% a year, $100 a year from now is worth 100 / 1.09 = $91.74 today, and "
        "$100 in five years is worth only $65. The DCF tab's 'Discount factor' row does exactly "
        f"this to each year of {f['name']}'s forecast cash.")),
    Lesson("dcf-2", 6, "The five-year forecast", lambda f: (
        f"The DCF starts from {f['name']}'s free cash flow, {money(f['fcf'])} "
        f"{_c(f, 'fcf')}, and grows it 5% a year for five years. That 5% is a guess in a yellow "
        f"cell ({f['cells']['dcf_inputs']}), not a fact: change it and every number below "
        "moves.")),
    Lesson("tv-1", 7, "Most of the value is far away", lambda f: (
        f"After year 5 the model assumes cash grows slowly forever (the terminal value). For "
        f"{f['name']}, {f['dcf_tv_share']:.0%} of the value comes from that part "
        f"{_c(f, 'dcf_tv')}. So most of a DCF rests on guesses about years 6 to forever.")),
    Lesson("tv-2", 7, "Terminal growth must stay small", lambda f: (
        "The 'forever' formula divides by (discount rate - terminal growth). With 9% and 3%, "
        "that is 6%. If growth got close to the rate, the value would shoot toward infinity, "
        "which is why terminal growth is kept near long-run economy growth, about 2-3%.")),
    Lesson("rng-1", 8, "A DCF is a range, not a price", lambda f: (
        f"{f['name']}'s sensitivity table ({f['cells']['dcf_grid']}) runs from "
        f"${f['dcf_min']:,.0f} to ${f['dcf_max']:,.0f} per share, just from changing growth "
        "and the discount rate a little. The single number in B26 is one box in that range.")),
    Lesson("rng-2", 8, "What would you have to believe?", lambda f: (
        f"Revenue grew {f['rev'] / f['rev_prev'] - 1:.1%} in {f['year']} for {f['name']}. "
        "Find the boxes in the DCF table closest to today's share price, and read their growth "
        "and discount rate: that is what the price assumes. The useful question is whether "
        "that sounds believable.")),
]
BY_ID = {x.id: x for x in LESSONS}


def load_state(path: Path = LEARNING) -> dict[str, Any]:
    if path.exists():
        try:
            data: dict[str, Any] = json.loads(path.read_text())
            return data
        except json.JSONDecodeError:
            pass
    return {"_": "state: Jake's learning progress (private, stays on this Mac)", "seen": {},
            "weeks_done": [], "today": {}}


def save_state(state: dict[str, Any], path: Path = LEARNING) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1))


def load_facts(models: Path = MODELS) -> list[Facts]:
    out = []
    for p in sorted(models.glob("*_facts.json")):
        try:
            out.append(json.loads(p.read_text()))
        except json.JSONDecodeError:
            continue
    return out


def pick(day: str, state: dict[str, Any], facts: list[Facts]) -> tuple[Lesson, Facts | None,
                                                                         dict[str, Any]]:
    """Today's lesson (the same all day), the model it uses, and the updated progress."""
    today = state.get("today") or {}
    seen: dict[str, str] = dict(state.get("seen", {}))
    if today.get("day") == day and today.get("lesson") in BY_ID:
        lesson = BY_ID[today["lesson"]]
    else:
        unseen = [x for x in LESSONS if x.id not in seen]
        lesson = unseen[0] if unseen else min(LESSONS, key=lambda x: seen.get(x.id, ""))
    seen[lesson.id] = day
    n = LESSONS.index(lesson)
    example = facts[n % len(facts)] if facts else None
    new = {**state, "seen": seen, "today": {"day": day, "lesson": lesson.id}}
    return lesson, example, new


def render(lesson: Lesson, example: Facts | None) -> str:
    if example is None:
        return ("Build a model first (ask /ava for a company) and the daily lesson will use its "
                "real numbers.")
    return lesson.text(example)
