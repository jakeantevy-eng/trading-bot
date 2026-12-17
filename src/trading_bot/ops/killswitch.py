"""Kill switch: stop everything NOW (fake-money paper account).

Run:  uv run python -m trading_bot.ops.killswitch

1. Creates the file KILL in the project folder. The running bot checks for it every second,
   then cancels all orders, sells everything and stops (within 2 seconds).
2. Also cancels all orders and sells everything on the paper account directly, in case the
   bot has crashed or frozen.
The bot refuses to start again while KILL exists: delete the file by hand to restart.
3. Cloud (GitHub Actions): first cancels any running or waiting trading shift, so it can't buy
   again, and afterwards saves the KILL file to GitHub, so later shifts refuse to start until
   it is deleted there.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from trading_bot.execution.broker import AlpacaPaperBroker, Broker

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = "paper.yml"


def _run(*cmd: str) -> str:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60,
                          check=True).stdout


def cloud_runs_stop() -> list[str]:
    """Cancel the cloud trading shifts that are running or waiting (from the Mac only)."""
    if os.environ.get("GITHUB_ACTIONS") == "true" or not shutil.which("gh"):
        return []
    try:
        ids = []
        for status in ("in_progress", "queued", "waiting"):
            out = _run("gh", "run", "list", "--workflow", WORKFLOW, "--status", status,
                       "--json", "databaseId", "--jq", ".[].databaseId")
            ids += out.split()
        for i in ids:
            _run("gh", "run", "cancel", i)
        return [f"Cancelled {len(ids)} cloud shift(s) on GitHub."]
    except Exception as e:  # noqa: BLE001 - still close everything on Alpaca
        return [f"Could not reach GitHub to cancel the cloud shift: {e!r}"]


def cloud_kill_flag() -> list[str]:
    """Save KILL to GitHub so no later cloud shift starts until it is deleted there."""
    if os.environ.get("GITHUB_ACTIONS") == "true" or not shutil.which("gh"):
        return []
    try:
        _run("git", "add", "-f", "KILL")
        _run("git", "commit", "-m", "KILL switch: no cloud shift may start", "--", "KILL")
        _run("git", "pull", "--rebase")
        _run("git", "push")
        return ["Saved KILL to GitHub: cloud shifts won't start until it is deleted there."]
    except Exception as e:  # noqa: BLE001
        return [f"Could not save KILL to GitHub: {e!r}"]


def kill(broker: Broker, kill_path: Path) -> list[str]:
    msgs = []
    kill_path.write_text(f"KILL requested at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    msgs.append(f"Created {kill_path}: the running bot will stop within 2 seconds.")
    for attempt in range(3):
        try:
            broker.cancel_all()
            broker.close_all()
            msgs.append("Cancelled all orders and sold all positions on the paper account.")
            break
        except Exception as e:  # noqa: BLE001 - report and retry
            msgs.append(f"Attempt {attempt + 1} to reach Alpaca failed: {e!r}")
            time.sleep(1)
    try:
        left = broker.positions()
        msgs.append("Account is flat." if not left else f"STILL HOLDING {left}: check Alpaca!")
    except Exception as e:  # noqa: BLE001
        msgs.append(f"Could not check positions: {e!r}")
    return msgs


def main() -> None:
    first = cloud_runs_stop()
    msgs = kill(AlpacaPaperBroker(ROOT), ROOT / "KILL")
    print("\n".join(first + msgs + cloud_kill_flag()))
    sys.exit(0 if msgs[-1] == "Account is flat." else 1)


if __name__ == "__main__":
    main()
