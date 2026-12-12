"""Kill switch: stop everything NOW (fake-money paper account).

Run:  uv run python -m trading_bot.ops.killswitch

1. Creates the file KILL in the project folder. The running bot checks for it every second,
   then cancels all orders, sells everything and stops (within 2 seconds).
2. Also cancels all orders and sells everything on the paper account directly, in case the
   bot has crashed or frozen.
The bot refuses to start again while KILL exists: delete the file by hand to restart.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from trading_bot.execution.broker import AlpacaPaperBroker, Broker

ROOT = Path(__file__).resolve().parents[3]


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
    msgs = kill(AlpacaPaperBroker(ROOT), ROOT / "KILL")
    print("\n".join(msgs))
    sys.exit(0 if msgs[-1] == "Account is flat." else 1)


if __name__ == "__main__":
    main()
