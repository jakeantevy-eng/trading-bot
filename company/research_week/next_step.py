"""data: decides what today's research-week run does (used by the GitHub workflow).

Prints KEY=VALUE lines for $GITHUB_OUTPUT: week, step (screen | model | valuation | memo |
pitch | wait | none), and why. Never skips ahead: the first step that isn't done is next; a
failed step is retried. A new week starts on Mondays (or when started by hand) only after the
last week's decision is in.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
PIPE = ROOT / "research" / "pipeline"
GROUPS = [("screen", ["screen", "pick"]), ("model", ["model"]), ("valuation", ["valuation"]),
          ("memo", ["memo"]), ("pitch", ["pitch"])]


def main() -> None:
    now = datetime.now(ZoneInfo("America/New_York"))
    manual = os.environ.get("EVENT") == "workflow_dispatch"
    if not manual and (now.weekday() > 4 or now.hour != 7):
        print("step=none\nwhy=not 7 AM on a weekday in New York (the other cron is for summer/winter time)")
        return
    weeks = sorted(p for p in PIPE.glob("*/status.json"))
    last = json.loads(weeks[-1].read_text()) if weeks else None
    def done(st, key):
        return any(s["key"] == key and s["status"] == "done" for s in st["steps"])
    if last and not done(last, "decision"):
        for group, keys in GROUPS:
            if not all(done(last, k) for k in keys):
                print(f"week={last['week']}\nstep={group}\nwhy=next unfinished step")
                return
        print(f"week={last['week']}\nstep=wait\nwhy=the pitch is ready: waiting for Jake's decision")
        return
    if manual or now.weekday() == 0:
        week = now.strftime("%G-W%V")
        if last and last["week"] == week:
            week = now.strftime("%G-W%V-") + now.strftime("%a").lower()
        print(f"week={week}\nstep=screen\nwhy=a new research week starts")
        return
    print("step=none\nwhy=the next research week starts on Monday (or press Start next research now)")


if __name__ == "__main__":
    sys.exit(main())
