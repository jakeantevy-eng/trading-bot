from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from trading_bot.ops import cloud_shift as cs
from trading_bot.ops.cloud_shift import NY, decide, missing, started_today

FLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def at(y: int, mo: int, d: int, h: int, mi: int) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=NY)


def run(title: str, when: datetime, status: str = "completed") -> dict[str, str]:
    return {"displayTitle": title, "status": status,
            "createdAt": when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}


def test_weekend_and_too_late() -> None:
    assert decide("1", at(2026, 12, 19, 9, 0)) == "weekend"
    assert decide("1", at(2026, 12, 18, 8, 45)) is None
    assert "too late" in (decide("1", at(2026, 12, 18, 12, 31)) or "")
    assert decide("2", at(2026, 12, 18, 12, 46)) is None
    assert "too late" in (decide("2", at(2026, 12, 18, 15, 46)) or "")
    assert "unknown" in (decide("3", at(2026, 12, 18, 9, 0)) or "")


def test_only_todays_shifts_count_as_started() -> None:
    now = at(2026, 12, 23, 9, 0)
    runs = [run("Test (no orders)", at(2026, 12, 23, 8, 0)),
            run("Shift 2 (afternoon)", at(2026, 12, 22, 12, 45)),
            run("Shift 1 (morning)", at(2026, 12, 22, 8, 45))]
    assert started_today(runs, now) == {}
    runs.insert(0, run("Shift 1 (morning)", at(2026, 12, 23, 8, 45), "in_progress"))
    assert started_today(runs, now) == {"1": "in_progress"}


def test_alarm_starts_the_missing_shift_once() -> None:
    morning, noon = at(2026, 12, 23, 8, 45), at(2026, 12, 23, 12, 57)
    assert missing({}, morning)[0] == "1"
    for status in ("queued", "in_progress", "completed"):  # completed includes failed
        assert missing({"1": status}, morning)[0] is None
    assert missing({}, noon)[0] == "2"  # shift 1 never ran
    assert missing({"1": "completed"}, noon)[0] == "2"  # shift 1 didn't manage to start it
    assert missing({"1": "in_progress"}, noon)[0] is None  # shift 1 will start it
    assert missing({"1": "completed", "2": "in_progress"}, noon)[0] is None
    assert missing({}, at(2026, 12, 23, 15, 50))[0] is None
    assert missing({}, at(2026, 12, 19, 9, 0))[0] is None


@pytest.mark.parametrize(("status", "clock", "already", "want"), [
    ("success", (12, 45), {"1": "in_progress"}, ["2"]),  # the normal hand-over
    ("success", (8, 47), {"1": "in_progress"}, []),  # holiday: the runner stopped by itself
    ("failure", (12, 45), {"1": "in_progress"}, ["2"]),
    ("success", (12, 45), {"1": "in_progress", "2": "queued"}, []),
])
def test_shift_1_starts_shift_2(monkeypatch: pytest.MonkeyPatch, status: str,
                                clock: tuple[int, int], already: dict[str, str],
                                want: list[str]) -> None:
    begun: list[str] = []
    monkeypatch.setattr(cs, "minute", lambda _now: clock[0] * 60 + clock[1])
    monkeypatch.setattr(cs, "wait_until", lambda _m: None)
    monkeypatch.setattr(cs, "today_so_far", lambda: already)
    monkeypatch.setattr(cs, "start", begun.append)
    cs.after_shift_1(status)
    assert begun == want


def test_first_alarm_fits_in_githubs_6_hours_in_both_seasons() -> None:
    flow = yaml.safe_load((FLOWS / "alarm.yml").read_text())
    crons = [c["cron"] for c in flow[True]["schedule"]]  # YAML reads the key `on` as True
    limit = timedelta(minutes=flow["jobs"]["alarm"]["timeout-minutes"])
    for day in ((2026, 12, 23), (2027, 6, 23)):
        early = 0
        for c in crons:
            mi, h = (int(x) for x in c.split()[:2])
            wait = at(*day, 8, 45) - datetime(*day, h, mi, tzinfo=UTC)
            assert wait < limit - timedelta(minutes=5)
            early += wait > timedelta(0)
        assert early >= 3


def test_run_titles_match_what_the_alarm_looks_for() -> None:
    text = (FLOWS / "paper.yml").read_text()
    assert "'Shift 1 (morning)'" in text and "'Shift 2 (afternoon)'" in text
    flow = yaml.safe_load(text)
    assert "schedule" not in flow[True]  # only the alarm starts shifts
    assert "concurrency" not in flow and "concurrency" not in flow["jobs"]["gate"]
    steps = flow["jobs"]["shift"]["steps"]
    assert steps[0]["with"]["ref"] == "${{ github.ref_name }}"  # newest books, not old ones
