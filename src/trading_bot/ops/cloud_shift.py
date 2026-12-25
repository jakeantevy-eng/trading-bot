"""Starts the cloud trading shifts (GitHub Actions) on time. Fake money, paper account only.

GitHub's timers can fire hours late or not at all (Wed 12-23: three early timers never went
off and the spare was 91 minutes late), so the shifts don't depend on them. Instead:
- Night relay: when shift 2 ends (or a holiday's shift 1 stops by itself), it starts the
  alarm clock. An alarm that is too early to wait for 8:45 AM inside GitHub's 6-hour limit
  sleeps 5.5 hours and starts the next alarm, like a relay, through the night and weekends.
  The last one waits until 8:45 AM New York and starts shift 1. Starting a run this way
  (workflow_dispatch with the built-in token) happens within seconds, unlike the timers.
- The alarm clock's timers (.github/workflows/alarm.yml) are only spares that restart the
  relay if it ever breaks. Alarms share one queue, so two relays merge into one.
- Any alarm at or after 8:45 starts shift 1 if nobody has started it today; one that fires
  after 12:30 PM starts shift 2 instead, if that is missing.
- Shift 1 (8:45 AM to 12:45 PM, hands over without selling) starts shift 2 when it is done.
- Shift 2 trades until everything is sold by 3:55 PM, then posts the 4:05 PM ranking.
Holidays and early-close days: the runner itself checks Alpaca's calendar and doesn't trade.

Commands (plain Python with no extra packages, so the alarm needs no install step):
  cloud_shift.py gate <1|2>          may this shift start now? writes go=true/false
  cloud_shift.py alarm               wait for 8:45 AM (or pass on to the next alarm), then start
                                     whichever shift is missing
  cloud_shift.py next <job status>   at the end of shift 1: start shift 2
  cloud_shift.py relay               at the end of shift 2: start the night relay
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
WORKFLOW = "paper.yml"
ALARM = "alarm.yml"
WAKE = 8 * 60 + 45      # the alarm starts shift 1 at 8:45 AM New York
MAX_WAIT = timedelta(hours=5, minutes=45)  # longest wait that fits in GitHub's 6-hour limit
NAP = timedelta(hours=5, minutes=30)  # an alarm too early for that sleeps this long, then
#                                       starts the next alarm
SHIFT_2 = 12 * 60 + 30  # from here on, a missing shift 2 is started instead of shift 1
LAST_START = {"1": SHIFT_2, "2": 15 * 60 + 45}  # too late to start this shift after this


def minute(now: datetime) -> int:
    ny = now.astimezone(NY)
    return ny.hour * 60 + ny.minute


def decide(shift: str, now: datetime) -> str | None:
    """None = trade now; otherwise the reason not to."""
    if shift not in LAST_START:
        return f"unknown shift {shift!r}"
    ny = now.astimezone(NY)
    if ny.weekday() >= 5:
        return "weekend"
    if minute(now) >= LAST_START[shift]:
        return f"too late to start shift {shift} ({ny:%H:%M} New York)"
    return None


def started_today(runs: list[dict[str, str]], now: datetime) -> dict[str, str]:
    """Today's (New York) shifts and their status, from GitHub's list of runs (newest first).

    A shift counts as started even if it failed or was cancelled, so nothing restarts it.
    """
    out: dict[str, str] = {}
    for r in runs:
        made = datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00"))
        if made.astimezone(NY).date() != now.astimezone(NY).date():
            continue
        for shift in LAST_START:  # the run's title is set by run-name in paper.yml
            if r["displayTitle"].startswith(f"Shift {shift}"):
                out.setdefault(shift, r["status"])
    return out


def missing(started: dict[str, str], now: datetime) -> tuple[str | None, str]:
    """Which shift the alarm should start now (None = none), and why."""
    shift = "1" if minute(now) < SHIFT_2 else "2"
    why = decide(shift, now)
    if why:
        return None, why
    if shift in started:
        return None, f"shift {shift} was already started today"
    if shift == "2" and started.get("1", "completed") != "completed":
        return None, "shift 1 is still running and will start shift 2 itself"
    return shift, f"shift {shift} hasn't been started today"


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60,
                          check=True).stdout


def today_so_far() -> dict[str, str]:
    runs = gh("run", "list", "--workflow", WORKFLOW, "--limit", "50", "--json",
              "displayTitle,status,createdAt")
    return started_today(json.loads(runs), datetime.now(UTC))


def start(shift: str) -> None:
    """Start the shift, then make sure GitHub really lists it (fails loudly if not)."""
    gh("workflow", "run", WORKFLOW, "--ref", os.environ.get("GITHUB_REF_NAME", "main"),
       "-f", f"mode=shift{shift}")
    for _ in range(12):
        time.sleep(5)
        if shift in today_so_far():
            print(f"Started shift {shift} at {datetime.now(NY):%H:%M:%S} New York.", flush=True)
            return
    sys.exit(f"Asked GitHub to start shift {shift}, but it never showed up.")


def wait_until(mins: int) -> None:
    """Sleep until this New York minute of today (returns at once if it has passed)."""
    now = datetime.now(NY)
    when = now.replace(hour=mins // 60, minute=mins % 60, second=0, microsecond=0)
    if now < when:
        print(f"{now:%H:%M} New York: waiting until {when:%H:%M}.", flush=True)
    while (left := when - datetime.now(NY)) > timedelta(0):
        time.sleep(min(30.0, max(0.5, left.total_seconds())))


def next_wake(now: datetime, started: dict[str, str] | None = None) -> datetime:
    """When the alarm should act: today's 8:45 AM while today's shifts can still start (even if
    8:45 has passed: then at once), otherwise 8:45 AM on the next weekday. Once today's shift 2
    has been started, today is done: the next weekday."""
    ny = now.astimezone(NY)
    t = ny.replace(hour=WAKE // 60, minute=WAKE % 60, second=0, microsecond=0)
    if ny.weekday() < 5 and minute(now) < LAST_START["2"] and "2" not in (started or {}):
        return t
    t += timedelta(days=1)
    while t.weekday() >= 5:
        t += timedelta(days=1)
    return t


def start_alarm() -> None:
    """Start the next alarm (the night relay). Alarms share one queue: if one is already
    waiting there, GitHub drops the older one, so there is never more than one relay."""
    gh("workflow", "run", ALARM, "--ref", os.environ.get("GITHUB_REF_NAME", "main"))
    print(f"{datetime.now(NY):%Y-%m-%d %H:%M} New York: started the next alarm.", flush=True)


def alarm() -> None:
    wake = next_wake(datetime.now(UTC), today_so_far())
    if wake - datetime.now(NY) > MAX_WAIT:
        nap_until = datetime.now(NY) + NAP
        print(f"{datetime.now(NY):%a %H:%M} New York: the next shift 1 is {wake:%a %H:%M}, too "
              f"far off for one run. Sleeping until {nap_until:%a %H:%M}, then passing on to "
              "the next alarm.", flush=True)
        while (left := nap_until - datetime.now(NY)) > timedelta(0):
            time.sleep(min(60.0, max(0.5, left.total_seconds())))
        start_alarm()
        return
    wait_until(WAKE)
    started = today_so_far()
    shift, why = missing(started, datetime.now(UTC))
    if (shift is None and started.get("1") == "completed" and "2" not in started
            and minute(datetime.now(UTC)) < SHIFT_2):
        # shift 1 stood down early (holiday or short day) and started this alarm: start shift 2
        # at 12:30, which stands down too and passes the relay on to the next trading day
        print(f"{datetime.now(NY):%H:%M} New York: shift 1 is over early (no full trading day). "
              "Starting shift 2 at 12:30 to keep the relay going.", flush=True)
        wait_until(SHIFT_2)
        started = today_so_far()
        shift, why = missing(started, datetime.now(UTC))
    print(f"{datetime.now(NY):%H:%M} New York: {why}.", flush=True)
    if shift:
        start(shift)


def after_shift_1(status: str) -> None:
    if status == "success" and minute(datetime.now(UTC)) < SHIFT_2:
        print("Shift 1 ended early without a problem (not a full trading day): no shift 2. "
              "Starting the night relay for the next trading day instead.")
        start_alarm()
        return
    wait_until(SHIFT_2)  # only waits if shift 1 failed early
    if "2" in today_so_far():
        print("Shift 2 was already started today.")
        return
    start("2")


def gate(shift: str) -> None:
    why = decide(shift, datetime.now(UTC))
    print(f"Shift {shift}: " + ("go" if why is None else f"skip: {why}"))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"go={'true' if why is None else 'false'}\n")


def main() -> None:
    match sys.argv[1:]:
        case ["gate", shift]:
            gate(shift)
        case ["alarm"]:
            alarm()
        case ["next", status]:
            after_shift_1(status)
        case ["relay"]:
            start_alarm()
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
