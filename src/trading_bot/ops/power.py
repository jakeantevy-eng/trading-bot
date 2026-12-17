"""Is this computer running on battery? Used by the paper runner's safety rule: on battery,
stop buying and sell everything (a laptop on battery may fall asleep mid-trade).

Works on a Mac (asks `pmset`) and on Linux (reads /sys). A cloud server has no battery, so
this always answers False there: nothing to change when the bot moves off the Mac.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def on_battery() -> bool:
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["/usr/bin/pmset", "-g", "batt"], check=False, capture_output=True,
                                 text=True, timeout=3).stdout
            return "Battery Power" in out
        for p in Path("/sys/class/power_supply").glob("BAT*/status"):
            if p.read_text().strip() == "Discharging":
                return True
    except Exception:  # noqa: BLE001 - can't tell: assume plugged in, the price checks remain
        return False
    return False
