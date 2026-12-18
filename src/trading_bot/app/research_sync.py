"""Keeps the Mac and the private research repo in step (runs every 15 minutes while the app is
open, every 10 minutes, and once when it opens):

1. git pull --ff-only the research repo (the GitHub research week's newest work);
2. post new progress notes (research/pipeline/<week>/notes.jsonl) in the Research chat, with a
   Mac notification when a step finishes;
3. start making the voices for any new pitch, so the meeting plays instantly;
4. once a day after the close, refresh the price snapshot the screen uses (read-only market
   data; prices only, never keys);
5. commit and push the Mac's own changes (decisions, portfolio, meeting transcripts, prices).
"""

from __future__ import annotations

import json
import subprocess
import threading
from datetime import datetime
from typing import Any

from trading_bot.app import chat, pitch
from trading_bot.company.roles import PRIVATE, ROOT

RESEARCH = ROOT / "research"
STATE = PRIVATE / "research_sync.json"
_lock = threading.Lock()


def git(*args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(RESEARCH), *args], capture_output=True, text=True,
                          timeout=timeout, check=False)


def _state() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(STATE.read_text()) if STATE.exists() else {
        "_": "state: what the research sync has already done", "notes": {}, "voices": [],
        "prices_day": ""}
    return data


def import_notes(state: dict[str, Any], notify: Any) -> int:
    n = 0
    for f in sorted(RESEARCH.glob("pipeline/*/notes.jsonl")):
        seen = state["notes"].get(f.parent.name, 0)
        lines = f.read_text().splitlines()
        for line in lines[seen:]:
            try:
                x = json.loads(line)
            except json.JSONDecodeError:
                continue
            who = x.get("who", "mia") if x.get("who") in chat.NAMES else "mia"
            chat.post("g-research", who, str(x.get("text", ""))[:2000],
                      [p for p in x.get("files", []) if isinstance(p, str)])
            n += 1
        state["notes"][f.parent.name] = len(lines)
    return n


def new_pitch_voices(state: dict[str, Any]) -> list[str]:
    started = []
    for p in pitch.ids():
        if p["sample"] or p["id"] in state["voices"]:
            continue
        if pitch.problems(pitch.load(p["id"])):
            continue                      # not presentable yet: no voices for a broken pitch
        pitch.pregenerate(p["id"])
        state["voices"].append(p["id"])
        started.append(p["id"])
    return started


def run_once(notify: Any = None) -> dict[str, Any]:
    from trading_bot.app.daily_posts import notify as mac_notify
    notify = notify or mac_notify
    if not (RESEARCH / ".git").exists():
        from trading_bot.app import alerts
        return {"ok": False, "text": "research repo not set up", "alerts": alerts.scan()}
    with _lock:
        out: dict[str, Any] = {"ok": True}
        st = git("status", "--porcelain")
        if st.stdout.strip():
            git("add", "-A")
            git("commit", "-q", "-m", f"mac: decisions, meetings, prices {datetime.now():%Y-%m-%d %H:%M}")
        pull = git("pull", "--ff-only", "-q")
        out["pull"] = "ok" if pull.returncode == 0 else pull.stderr.strip()[:200]
        state = _state()
        out["notes"] = import_notes(state, notify)
        out["voices"] = new_pitch_voices(state)
        now = datetime.now()
        if now.weekday() < 5 and now.hour >= 17 and state["prices_day"] != now.date().isoformat():
            from trading_bot.company import screen
            try:
                subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "-m",
                                "trading_bot.company.screen", "--prices"], cwd=ROOT,
                               capture_output=True, timeout=900, check=True)
                state["prices_day"] = now.date().isoformat()
                git("add", str(screen.PRICES))
                git("commit", "-q", "-m", f"mac: price snapshot {now:%Y-%m-%d}")
            except (subprocess.SubprocessError, OSError) as e:
                out["prices"] = f"skipped: {type(e).__name__}"
        from trading_bot.app import alerts
        try:
            out["alerts"] = alerts.scan()
        except Exception as e:  # noqa: BLE001 - never take the app down; try next time
            out["alerts"] = f"skipped: {type(e).__name__}"
        push = git("push", "-q")
        out["push"] = "ok" if push.returncode == 0 else push.stderr.strip()[:200]
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=1))
        return out


def start_background(every_s: float = 600) -> threading.Thread:
    def loop() -> None:
        import time
        while True:
            try:
                run_once()
            except Exception:  # noqa: BLE001, S110 - never take the app down; try again later
                pass
            time.sleep(every_s)
    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return t


