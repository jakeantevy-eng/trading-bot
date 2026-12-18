"""The team's scheduled posts (run by launchd; also safe to run by hand any time).

Weekdays 4:20 PM ET: Quinn's ranking -> Trading team, Rosa's risk check -> Risk team.
Fridays 4:30 PM: the HQ weekly memo -> HQ. Saturdays: Theo -> Testing team; the first Saturday
of the month: Mia -> Portfolio & learning. Each also gets a one-line summary in the HQ group and
a Mac notification. Anything already posted today is skipped, so a late run (the Mac was asleep)
just catches up.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from trading_bot.app import chat
from trading_bot.company import roles as R
from trading_bot.strategy.base import NY

STATE = R.PRIVATE / "daily_posts.json"
PY = sys.executable
GROUP_OF = {"quinn": "g-markets", "rosa": "g-portfolio", "theo": "g-botlab", "hq-memo": "g-hq"}


def due(now: datetime) -> list[tuple[str, str]]:
    """(role, day) tasks that should exist by now (today, or yesterday if it was missed).
    FUND PIVOT rhythm: Sunday 6 PM Quinn's rundown and Rosa's weekly risk check; first weekend
    of the month: HQ's monthly letter and Theo's Bot lab note. (The old daily trading posts
    are off.)"""
    out = []
    for back in (1, 0):
        d = now.date() - timedelta(days=back)
        late = back == 1 or (now.hour, now.minute) >= (18, 0)
        if d.weekday() == 6 and late:
            out += [("quinn", d.isoformat()), ("rosa", d.isoformat())]
        if R.first_weekend(d) and d.weekday() == 5 and (back == 1 or now.hour >= 9):
            out += [("hq-memo", d.isoformat()), ("theo", d.isoformat())]
    return out


def load_state() -> dict[str, str]:
    data: dict[str, str] = json.loads(STATE.read_text()) if STATE.exists() else {}
    return data


def notify(title: str, text: str) -> None:
    script = f"display notification {json.dumps(text)} with title {json.dumps(title)}"
    subprocess.run(["/usr/bin/osascript", "-e", script], check=False, timeout=10)


def _first_line(p: Path) -> str:
    return p.read_text(errors="replace").split("\n", 1)[0].lstrip("# ").strip()


def run_tool(role: str, day: str) -> tuple[str, list[str]]:
    """Quinn and Rosa: their own read-only report tools (no Claude needed)."""
    mod = {"quinn": "trading_bot.company.quinn", "rosa": "trading_bot.company.rosa"}[role]
    subprocess.run([PY, "-m", mod, day], cwd=R.ROOT, check=True, capture_output=True,
                   timeout=600)
    md = R.product_path(role, day)
    files = [str(md.relative_to(R.ROOT))]
    if md.with_suffix(".csv").exists():
        files.append(str(md.with_suffix(".csv").relative_to(R.ROOT)))
    return _first_line(md), files


def run_claude_product(role: str, day: str) -> tuple[str, list[str]]:
    """The memo, Theo's test report and Mia's study list are written by the role (Claude)."""
    path = R.product_path(role, day)
    rel_path = path.relative_to(R.ROOT)
    ask = {"quinn": f"It's Sunday {day}: write your weekly market rundown (300 words max, TEAM "
                    "VOICE) using `uv run python -m trading_bot.company.markets` and `uv run "
                    f"python -m trading_bot.company.fund` for real numbers. Save it as {rel_path}. "
                    "Reply with its headline and first paragraph.",
           "rosa": f"It's Sunday {day}: write your weekly risk check of the model portfolio "
                   "(concentration, sectors, drawdown vs SPY, overlap with SPY, every mandate "
                   "limit) using `uv run python -m trading_bot.company.fund`. TEAM VOICE, first "
                   f"line starts with PASS or FAIL. Save it as {rel_path}. Reply with its "
                   "headline and first paragraph.",
           "hq-memo": f"It's the first weekend of the month ({day}): write the monthly letter "
                      f"(600 words max) and save it as {rel_path}. Reply with its headline.",
           "theo": f"It's the first weekend of the month ({day}): write your short Bot lab note "
                   f"and save it as {rel_path}. If Part D isn't built yet, say so in it. "
                   "Reply with its headline."}[role]
    before = {p: p.stat().st_mtime for p in (R.ROOT / "company" / "reports").glob("*/*")}
    reply = chat.run_claude(chat.command(role, ask, None))
    after = {p: p.stat().st_mtime for p in (R.ROOT / "company" / "reports").glob("*/*")}
    files = sorted(str(p.relative_to(R.ROOT)) for p, t in after.items() if before.get(p) != t)
    return reply.text, files


def post(role: str, day: str, text: str, files: list[str]) -> None:
    gid = GROUP_OF[role]
    name = chat.NAMES[role]
    chat.post(gid, role, text, files)
    if gid != "g-hq":
        g = chat.group(gid)
        chat.post("g-hq", role, f"{text.split(chr(10))[0][:160]} (more in {g['name'] if g else gid})",
                  files[:1])
    verdict = text.lstrip("*").split(":")[0] if role == "rosa" else ""
    notify("Swift & Steady", f"{name}: " + (f"Risk check {verdict}" if verdict in ("PASS", "FAIL")
                                            else {"quinn": "weekly market rundown is in",
                                                  "rosa": "weekly risk check is in",
                                                  "hq-memo": "monthly letter is in",
                                                  "theo": "Bot lab note is in"}[role]))


def main(now: datetime | None = None) -> int:
    now = now or datetime.now(NY)
    state = load_state()
    for role, day in due(now):
        key = f"{day}:{role}"
        if key in state:
            continue
        try:
            text, files = run_claude_product(role, day)
        except (subprocess.SubprocessError, OSError) as e:
            text, files = f"I couldn't make today's product: {type(e).__name__}.", []
        post(role, day, text, files)
        state[key] = datetime.now(NY).isoformat(timespec="seconds")
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=1))
        print(f"{key}: posted ({text[:80]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())


