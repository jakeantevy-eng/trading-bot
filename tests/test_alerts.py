"""In-app alerts: no duplicates, the banner, the dots, test alerts, the scanner, and nothing
leaves the app (no macOS notifications, never in git, no trading)."""

import subprocess
import time
from datetime import date
from pathlib import Path

import pytest

from trading_bot.app import alerts, chat, views_fund

ROOT = Path(__file__).resolve().parent.parent


def test_alerts_never_duplicate_and_banner_is_one_at_a_time(tmp_path: Path) -> None:
    f = tmp_path / "a.json"
    assert alerts.add("pitch-2026-W52", "pitch", "Mia's pitch is ready", "x", "pitch:P", 1, path=f)
    assert not alerts.add("pitch-2026-W52", "pitch", "again", "x", "pitch:P", 2, path=f)
    alerts.add("step-W52-model", "step", "Model done", "x", "pipe:W52:model", 3, path=f)
    alerts.add("risk-1", "risk", "Rosa flags a risk", "x", "portfolio:", 4, path=f)
    v = alerts.view(f)
    assert v["unread"] == 3 and next(a["id"] for a in v["alerts"]) == "risk-1"   # newest first
    assert v["banner"]["id"] == "risk-1"                       # newest big alert only
    alerts.dismiss("risk-1", f)
    assert alerts.view(f)["banner"]["id"] == "pitch-2026-W52"   # the next one waits its turn
    assert alerts.view(f)["unread"] == 3                       # × keeps it in the bell
    assert alerts.view(f)["dots"] == {"pitch": True, "pipe": True, "chat": False}
    alerts.opened("pipe", f)
    assert alerts.view(f)["dots"]["pipe"] is False
    alerts.mark_read(["step-W52-model"], f)
    assert alerts.view(f)["unread"] == 2
    alerts.mark_read(None, f)
    assert alerts.view(f)["unread"] == 0 and alerts.view(f)["banner"] is None
    with pytest.raises(ValueError):
        alerts.add("x", "email", "t", "t", "fund:", path=f)


def test_test_alerts_cover_every_type_and_clear(tmp_path: Path) -> None:
    f = tmp_path / "a.json"
    assert alerts.send_tests(f) == 7
    v = alerts.view(f)
    assert {a["type"] for a in v["alerts"]} == set(alerts.ICONS)
    assert all(a["title"].startswith("[TEST]") for a in v["alerts"])
    assert alerts.clear_tests(f) == 7
    assert alerts.view(f)["alerts"] == [] and not any(alerts.view(f)["dots"].values())


def test_scanner_finds_steps_failures_chats_and_waits(tmp_path: Path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    f = tmp_path / "a.json"
    monkeypatch.setattr(views_fund, "PIPE", tmp_path / "pipe")
    monkeypatch.setattr(chat, "CHATS", tmp_path / "chats")
    groups = tmp_path / "g.json"
    groups.write_text((ROOT / "company" / "team" / "groups.json").read_text())
    monkeypatch.setattr(chat, "GROUPS", groups)
    from trading_bot.company import deck
    deck.set_status("2026-W52", "screen", "done", 100, "screened", ["SEC"])
    deck.set_status("2026-W52", "pick", "done", 100, "Picked GOOD. Here's why.", ["SEC"],
                    company="Good Co")
    deck.set_status("2026-W52", "model", "failed", 0, "usage limit", ["run"])
    chat.post("g-markets", "quinn", "Tech carried the week")
    n = alerts.scan(date(2026, 12, 22), f, runs=[{"databaseId": 99}])
    titles = [a["title"] for a in alerts.view(f)["alerts"]]
    assert "Monday's pick is done: Good Co" in titles
    assert any("didn't finish" in t for t in titles) and "A research-week run didn't finish" in titles
    assert "Quinn posted in Markets" in titles
    assert not any("Traceback" in a["text"] or "Error" in a["text"] for a in alerts.view(f)["alerts"])
    assert alerts.scan(date(2026, 12, 22), f, runs=[{"databaseId": 99}]) == 0 and n >= 4
    chat.post("g-markets", "quinn", "One more")
    data = chat.load("g-markets")
    data["read_at"] = time.time() + 1
    chat.save("g-markets", data)                 # already read in the app: no alert
    assert alerts.scan(date(2026, 12, 22), f, runs=[]) == 0


def test_alerts_stay_inside_the_app_and_out_of_git() -> None:
    r = subprocess.run(["git", "check-ignore", "-q", "company/private/alerts.json"], cwd=ROOT,
                       check=False)
    assert r.returncode == 0
    for mod in ("alerts", "daily_posts", "research_sync", "api"):
        src = (ROOT / "src" / "trading_bot" / "app" / f"{mod}.py").read_text()
        assert "display notification" not in src and "terminal-notifier" not in src, mod
        for bad in ("submit_order", "TradingClient", "paper_runner", ".env\")"):
            assert bad not in src, (mod, bad)
