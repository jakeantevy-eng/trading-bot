"""Should this cloud shift (GitHub Actions) trade now? Fake money, paper account only.

GitHub's timer runs on UTC, which has no daylight saving, so each shift has two UTC start
times: one meant for summer (New York on EDT) and one for winter (EST). Each run checks that
its start time belongs to the current season, so exactly one of the two trades each day.
GitHub may start a scheduled run late, so the start times are early and the runner itself
waits for 9:30 AM.

Shift 1: starts about 8:50 AM New York, hands over at 12:45 PM without selling.
Shift 2: starts at 12:30 PM (it waits for shift 1 to finish: they share one queue), trades
until everything is sold by 3:55 PM, then posts the 4:05 PM ranking.

Run: python -m trading_bot.ops.cloud_shift <1|2> "<cron line that started the run, or empty>"
Prints why not, and writes go=true/false for the workflow.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime

from trading_bot.strategy.base import NY

CRON = {"1": {"summer": "50 12 * * 1-5", "winter": "50 13 * * 1-5"},
        "2": {"summer": "30 16 * * 1-5", "winter": "30 17 * * 1-5"}}
LAST_START = {"1": 12 * 60 + 30, "2": 15 * 60 + 45}  # too late to start this shift after this


def decide(shift: str, schedule: str, now: datetime) -> str | None:
    """None = trade now; otherwise the reason not to."""
    if shift not in CRON:
        return f"unknown shift {shift!r}"
    ny = now.astimezone(NY)
    if ny.weekday() >= 5:
        return "weekend"
    if schedule:  # started by the timer (empty when started by hand)
        season = "summer" if ny.dst() else "winter"
        if schedule != CRON[shift][season]:
            return f"this start time is for the other season (now {season} time)"
    if ny.hour * 60 + ny.minute >= LAST_START[shift]:
        return f"too late to start shift {shift} ({ny:%H:%M} New York)"
    return None


def main() -> None:
    shift, schedule = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
    why = decide(shift, schedule.strip(), datetime.now(UTC))
    print(f"Shift {shift}: " + ("go" if why is None else f"skip: {why}"))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"go={'true' if why is None else 'false'}\n")


if __name__ == "__main__":
    main()
