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
GROUP_OF = {"quinn": "g-trading", "rosa": "g-risk", "theo": "g-testing", "mia": "g-portfolio",
            "hq-memo": "g-hq"}


def due(now: datetime) -> list[tuple[str, str]]:
    """(role, day) tasks that should exist by now: today, plus yesterday if it was missed."""
    out = []
    for back in (1, 0):
        d = now.date() - timedelta(days=back)
        end_of_day = back == 1
        hm = (now.hour, now.minute)
        if d.weekday() < 5 and (end_of_day or hm >= (16, 20)):
            out += [("quinn", d.isoformat()), ("rosa", d.isoformat())]
        if d.weekday() == 4 and (end_of_day or hm >= (16, 30)):
            out.append(("hq-memo", d.isoformat()))
        if d.weekday() == 5 and (end_of_day or hm >= (9, 0)):
            out.append(("theo", d.isoformat()))
            if d.day <= 7:
                out.append(("mia", d.isoformat()))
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
    ask = {"hq-memo": f"Make this week's HQ memo now and save it as "
                      f"company/reports/hq/{day}-hq-memo.md. Then reply with its first line.",
           "theo": f"It's Saturday {day}: make your weekly test report, or if Part D isn't built "
                   "yet, just say so in two sentences (no file).",
           "mia": f"It's the first Saturday of the month ({day}): make your monthly product and "
                  f"save it as company/reports/steady/{day}-mia.md. Then reply with its first "
                  "line."}[role]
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
    verdict = text.split(":")[0] if role == "rosa" else ""
    notify("Swift & Steady", f"{name}: " + (f"Risk check {verdict}" if verdict else
                                            {"quinn": "daily ranking is in",
                                             "hq-memo": "weekly memo is in",
                                             "theo": "weekly test report",
                                             "mia": "monthly study list"}[role]))


def main(now: datetime | None = None) -> int:
    now = now or datetime.now(NY)
    state = load_state()
    for role, day in due(now):
        key = f"{day}:{role}"
        if key in state:
            continue
        try:
            if role in ("quinn", "rosa"):
                text, files = run_tool(role, day)
            else:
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


