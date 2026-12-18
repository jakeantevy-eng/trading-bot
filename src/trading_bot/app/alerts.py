"""In-app alerts: the bell, the banner and the sidebar dots. Inside the app only (no macOS
notifications, no sounds, no email).

Store: company/private/alerts.json (private, gitignored, never on GitHub). Each alert has an id
(the same thing never alerts twice, even after a restart), type, title, text, link, time, read,
and big (big ones also show as the banner, one at a time). Read-only: alerts never trade, never
change the portfolio and never touch .env or keys. The scanner runs when the app opens and every
10 minutes, after the research repo sync.
"""

from __future__ import annotations

import json
import subprocess
import threading
import time
from datetime import date
from pathlib import Path
from typing import Any

from trading_bot.company.roles import PRIVATE, ROOT

STORE = PRIVATE / "alerts.json"
PAGES = ("pitch", "pipe", "chat")
ICONS = {"pitch": "presentation", "risk": "shield-alert", "confirm": "calendar-check",
         "step": "git-commit-horizontal", "chat": "message-square", "grade": "award",
         "fail": "alert-triangle"}
BIG = {"pitch", "risk", "confirm"}
_lock = threading.Lock()


def _load(path: Path | None = None) -> dict[str, Any]:
    path = path or STORE
    if path.exists():
        try:
            data: dict[str, Any] = json.loads(path.read_text())
            return data
        except json.JSONDecodeError:
            pass
    return {"_": "state: in-app alerts (private, stays on this Mac)", "alerts": [],
            "dots": {p: 0 for p in PAGES}, "opened": {p: 0 for p in PAGES},
            "watched": [], "chat_seen": 0}


def _save(data: dict[str, Any], path: Path | None = None) -> None:
    path = path or STORE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)


def page_of(link: str) -> str:
    return link.split(":", 1)[0]


def add(aid: str, kind: str, title: str, text: str, link: str, when: float | None = None,
        test: bool = False, path: Path | None = None) -> bool:
    """Add one alert unless that id already exists. Returns True if it is new."""
    if kind not in ICONS:
        raise ValueError(f"unknown alert type {kind}")
    with _lock:
        data = _load(path)
        if any(a["id"] == aid for a in data["alerts"]):
            return False
        prefix = "[TEST] " if test else ""
        data["alerts"].append({"id": aid, "type": kind, "title": prefix + title[:120],
                               "text": text[:240], "link": link, "time": when or time.time(),
                               "read": False, "big": kind in BIG, "dismissed": False,
                               "icon": ICONS[kind], "test": test, "added": time.time()})
        p = page_of(link)
        if p in data["dots"]:                     # dots: anything that arrived since you looked
            data["dots"][p] = max(data["dots"][p], time.time())
        _save(data, path)
        return True


def view(path: Path | None = None) -> dict[str, Any]:
    """What the page shows: newest first, unread count, the one banner, the sidebar dots."""
    data = _load(path)
    items = sorted(data["alerts"], key=lambda a: a["time"], reverse=True)
    banner = next((a for a in items if a["big"] and not a["read"] and not a["dismissed"]), None)
    return {"alerts": items[:100], "unread": sum(not a["read"] for a in items),
            "banner": banner, "watched": data["watched"],
            "dots": {p: data["dots"][p] > data["opened"][p] for p in PAGES}}


def mark_read(ids: list[str] | None = None, path: Path | None = None) -> None:
    """Mark these alerts read (None = all)."""
    with _lock:
        data = _load(path)
        for a in data["alerts"]:
            if ids is None or a["id"] in ids:
                a["read"] = True
        _save(data, path)


def dismiss(aid: str, path: Path | None = None) -> None:
    """The banner's ×: it stops being the banner but stays in the bell."""
    with _lock:
        data = _load(path)
        for a in data["alerts"]:
            if a["id"] == aid:
                a["dismissed"] = True
        _save(data, path)


def opened(page: str, path: Path | None = None) -> None:
    """Opening a page clears its sidebar dot."""
    if page not in PAGES:
        return
    with _lock:
        data = _load(path)
        data["opened"][page] = time.time()
        _save(data, path)


def watched(pid: str, path: Path | None = None) -> None:
    with _lock:
        data = _load(path)
        if pid not in data["watched"]:
            data["watched"].append(pid)
        for a in data["alerts"]:
            if a["link"] == f"pitch:{pid}":
                a["read"] = True
        _save(data, path)


def clear_tests(path: Path | None = None) -> int:
    with _lock:
        data = _load(path)
        before = len(data["alerts"])
        data["alerts"] = [a for a in data["alerts"] if not a.get("test")]
        data["dots"] = {pg: max([a.get("added", a["time"]) for a in data["alerts"]
                                 if page_of(a["link"]) == pg], default=0) for pg in PAGES}
        _save(data, path)
        return before - len(data["alerts"])


def send_tests(path: Path | None = None) -> int:
    """One fake alert of each type, marked [TEST] (Settings > Send test alerts)."""
    now = time.time()
    t = int(now)
    samples = [
        ("pitch", "Mia's pitch is ready: Kestrel Grid Systems", ("11 slides with voices. "
         "Open the Pitch room when you have 20 minutes."), "pitch:sample-KGS"),
        ("risk", "Rosa flags KGS: retention fell below 105%", ("That's one of the sell "
         "triggers. Rosa suggests a review; nothing changes unless you decide."), "portfolio:"),
        ("confirm", "Kestrel can go into the paper portfolio today. Confirm?", ("The cooling-off "
         "day is over. Nothing is bought until you press Confirm."), "portfolio:confirm"),
        ("step", "Tuesday's Excel model is done", "Mia built the model; every check row is 0.",
         "pipe::model"),
        ("chat", "Quinn posted in Markets", "Tech carried the week while energy lagged.",
         "chat:g-markets"),
        ("grade", "KGS pitch graded at 6 months", "It beat SPY by 4.1 points since the pitch.",
         "research:"),
        ("fail", "Wednesday's valuation step didn't finish", ("The team will try again "
         "tomorrow morning. Nothing for you to do."), "pipe::valuation"),
    ]
    n = 0
    for k, (kind, title, text, link) in enumerate(samples):
        n += add(f"test-{t}-{kind}", kind, title, text, link, now - (len(samples) - k) * 60,
                 test=True, path=path)
    return n


# ---------------------------------------------------------------- the scanner
def scan(today: date | None = None, path: Path | None = None,
         runs: list[dict[str, Any]] | None = None) -> int:
    """Turn whatever changed into alerts. Safe to run any time; ids prevent duplicates."""
    from trading_bot.app import chat, pitch, views_fund
    from trading_bot.company import fund
    today = today or date.today()
    new = 0
    # 1. pitches ready: script passes the rules, the deck exists, every voice clip is made
    for p in pitch.ids():
        if p["sample"]:
            continue
        data = pitch.load(p["id"])
        deck = fund.RESEARCH / "decks" / f"{p['id']}.pptx"
        clips = len(pitch.jobs(data))
        made = len(list(pitch.audio_dir(p["id"]).glob("[sad]*_*.mp3")))
        if not pitch.problems(data) and deck.exists() and made >= clips:
            new += add(f"pitch-{p['id']}", "pitch",
                       f"{chat.NAMES.get(data.get('analyst', 'mia'), 'Mia')}'s pitch is ready: "
                       f"{p['company']}", f"{len(data['slides'])} slides, deck and voices are "
                       "ready. Open the Pitch room when you have 20 minutes.",
                       f"pitch:{p['id']}", path=path)
    # 2. research week steps done or failed
    names = {"pick": "Monday's pick", "model": "Tuesday's Excel model",
             "valuation": "Wednesday's DCF and comps", "memo": "Thursday's memo and Rosa's size"}
    for wk in views_fund.weeks():
        st = wk["status"]
        for s in st.get("steps", []):
            k = s["key"]
            if s.get("status") == "done" and k in names:
                new += add(f"step-{wk['week']}-{k}", "step", f"{names[k]} is done"
                           + (f": {st['company']}" if st.get("company") else ""),
                           (s.get("note") or "")[:200], f"pipe:{wk['week']}:{k}", path=path)
            if s.get("status") == "failed":
                new += add(f"fail-{wk['week']}-{k}-{s.get('updated', '')}", "fail",
                           f"{s['name']} didn't finish this time",
                           "The team will try that step again on the next weekday morning. "
                           "Nothing for you to do.", f"pipe:{wk['week']}:{k}", path=path)
    # 3. GitHub runs that failed before they could even write status.json
    for r in runs if runs is not None else _failed_runs():
        new += add(f"run-{r['databaseId']}", "fail", "A research-week run didn't finish",
                   "The team will try again on the next weekday morning. Nothing for you to do.",
                   "pipe::", path=path)
    # 4. teammates posted (messages Jake hasn't read yet)
    data = _load(path)
    seen = data.get("chat_seen", 0)
    newest = seen
    for t in chat.threads():
        d = chat.load(t["id"])
        for m in d["messages"]:
            if m["from"] == "jake" or m["ts"] <= max(seen, d.get("read_at", 0)) or m.get("error"):
                continue
            who = chat.NAMES.get(m["from"], m["from"])
            new += add(f"chat-{t['id']}-{m['id']}", "chat", f"{who} posted in {t['name']}",
                       m["text"].replace("*", "").split("\n")[0][:160], f"chat:{t['id']}",
                       m["ts"], path=path)
            newest = max(newest, m["ts"])
    with _lock:
        data = _load(path)
        data["chat_seen"] = max(data.get("chat_seen", 0), newest)
        _save(data, path)
    # 5. pitches graded vs SPY at 6, 12 and 24 months
    for s in views_fund.scorecard():
        for m, due in s["grades"].items():
            if due <= today.isoformat():
                new += add(f"grade-{s['ticker']}-{s['date']}-{m}", "grade",
                           f"{s['ticker']} pitch is {m} months old", "Quinn grades it against "
                           "SPY over the same dates.", "research:", path=path)
    # 6. Rosa's risk output: a FAIL in her latest check, or a mandate limit broken
    rosa = sorted((ROOT / "company" / "reports").glob("*/*-rosa.md"))
    if rosa:
        first = rosa[-1].read_text().split("\n", 1)[0].strip("*# ")
        if first.upper().startswith("FAIL"):
            new += add(f"risk-{rosa[-1].stem}", "risk", "Rosa flags a risk", first[:200],
                       "portfolio:", path=path)
    try:
        lots = fund.read_portfolio()
        if lots:
            st = views_fund.fund_status()
            for c in st["checks"]:
                if not c["ok"]:
                    new += add(f"risk-{c['rule']}-{today.isoformat()}", "risk",
                               f"Rosa flags a limit: {c['rule']}", c["detail"], "portfolio:",
                               path=path)
    except Exception:  # noqa: BLE001, S110 - no prices right now: try next scan
        pass
    # 7. cooling-off over: an Add Jake chose can go in today (he still has to press Confirm)
    for p in pending():
        if p["effective"] <= today.isoformat():
            new += add(f"confirm-{p['ticker']}-{p['effective']}", "confirm",
                       f"{p['ticker']} can go into the paper portfolio today. Confirm?",
                       f"The cooling-off day is over ({p['size_pct']:.1%} chosen on {p['date']}). "
                       "Nothing is bought until you press Confirm.", "portfolio:confirm",
                       path=path)
    return new


def pending() -> list[dict[str, Any]]:
    from trading_bot.company import fund
    f = fund.FUND / "pending.json"
    data: list[dict[str, Any]] = json.loads(f.read_text()) if f.exists() else []
    return data


def _failed_runs() -> list[dict[str, Any]]:
    try:
        out = subprocess.run(["gh", "run", "list", "-R", "jakeantevy-eng/swift-steady-research",
                              "--workflow", "research-week.yml", "--limit", "10", "--json",
                              "databaseId,conclusion,createdAt"], capture_output=True, text=True,
                             timeout=20, check=True).stdout
        return [r for r in json.loads(out) if r.get("conclusion") == "failure"]
    except (subprocess.SubprocessError, FileNotFoundError, json.JSONDecodeError):
        return []


