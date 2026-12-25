from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from trading_bot.ops import cloud_shift as cs
from trading_bot.ops.cloud_shift import NY, decide, missing, started_today

FLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


@pytest.fixture(autouse=True)
def no_real_github(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never run the real `gh` from a test: on a logged-in computer it would start workflows."""
    def refuse(*args: str) -> str:
        raise AssertionError(f"a test tried to run the real gh {args}")
    monkeypatch.setattr(cs, "gh", refuse)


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
    ("success", (8, 47), {"1": "in_progress"}, ["relay"]),  # holiday: relay to the next day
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
    monkeypatch.setattr(cs, "start_alarm", lambda: begun.append("relay"))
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


def test_next_wake_is_todays_845_or_the_next_weekday() -> None:
    assert cs.next_wake(at(2026, 12, 23, 3, 5)) == at(2026, 12, 23, 8, 45)
    assert cs.next_wake(at(2026, 12, 23, 10, 0)) == at(2026, 12, 23, 8, 45)  # late: act now
    assert cs.next_wake(at(2026, 12, 23, 16, 5)) == at(2026, 12, 24, 8, 45)
    assert cs.next_wake(at(2026, 12, 25, 16, 5)) == at(2026, 12, 28, 8, 45)  # Fri -> Mon
    assert cs.next_wake(at(2026, 12, 26, 9, 0)) == at(2026, 12, 28, 8, 45)  # Saturday


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def sleep(self, s: float) -> None:
        self.now += timedelta(seconds=s)


@pytest.mark.parametrize(("start", "relays", "shifts"), [
    (at(2026, 12, 23, 16, 5), 1, []),  # after shift 2: nap, then pass on
    (at(2026, 12, 23, 21, 35), 1, []),
    (at(2026, 12, 24, 3, 5), 0, ["1"]),  # close enough: wait for 8:45, start shift 1
    (at(2026, 12, 26, 10, 0), 1, []),  # weekend: keep relaying
])
def test_alarm_relays_through_the_night(monkeypatch: pytest.MonkeyPatch, start: datetime,
                                         relays: int, shifts: list[str]) -> None:
    clock = Clock(start)

    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def, override]
            return clock.now.astimezone(tz) if tz else clock.now

    passed: list[datetime] = []
    begun: list[str] = []
    monkeypatch.setattr(cs, "datetime", FakeDT)
    monkeypatch.setattr(cs.time, "sleep", clock.sleep)
    monkeypatch.setattr(cs, "today_so_far", dict)
    monkeypatch.setattr(cs, "start", begun.append)
    monkeypatch.setattr(cs, "start_alarm", lambda: passed.append(clock.now))
    cs.alarm()
    assert len(passed) == relays and begun == shifts
    assert clock.now - start <= cs.MAX_WAIT  # every alarm fits in GitHub's 6-hour limit
    if shifts:
        assert clock.now.astimezone(NY).strftime("%H:%M") == "08:45"


def test_one_relay_chain_covers_a_whole_weekend(monkeypatch: pytest.MonkeyPatch) -> None:
    """Friday 4:05 PM to Monday 8:45 AM, alarm after alarm, ends with shift 1 on time."""
    clock = Clock(at(2026, 12, 25, 16, 5))

    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def, override]
            return clock.now.astimezone(tz) if tz else clock.now

    begun: list[str] = []
    relays = [0]
    monkeypatch.setattr(cs, "datetime", FakeDT)
    monkeypatch.setattr(cs.time, "sleep", clock.sleep)
    monkeypatch.setattr(cs, "today_so_far", dict)
    monkeypatch.setattr(cs, "start", begun.append)
    monkeypatch.setattr(cs, "start_alarm", lambda: relays.__setitem__(0, relays[0] + 1))
    while not begun:
        before = relays[0]
        cs.alarm()
        assert begun or relays[0] == before + 1
        clock.now += timedelta(minutes=1)  # GitHub takes a moment to start the next one
    assert begun == ["1"] and relays[0] == 11
    assert clock.now.astimezone(NY).strftime("%a %H:%M") == "Mon 08:46"


def test_shift_2_and_a_late_shift_2_start_the_relay() -> None:
    flow = yaml.safe_load((FLOWS / "paper.yml").read_text())
    gate = [s.get("run", "") for s in flow["jobs"]["gate"]["steps"]]
    shift = [s.get("run", "") for s in flow["jobs"]["shift"]["steps"]]
    assert any(r.endswith("cloud_shift.py relay") for r in gate)
    assert any(r.endswith("cloud_shift relay") for r in shift)


def run_alarm(monkeypatch: pytest.MonkeyPatch, now: datetime,
              started: dict[str, str]) -> tuple[list[str], list[datetime], Clock]:
    clock = Clock(now)

    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def, override]
            return clock.now.astimezone(tz) if tz else clock.now

    begun: list[str] = []
    passed: list[datetime] = []
    monkeypatch.setattr(cs, "datetime", FakeDT)
    monkeypatch.setattr(cs.time, "sleep", clock.sleep)
    monkeypatch.setattr(cs, "today_so_far", lambda: started)
    monkeypatch.setattr(cs, "start", begun.append)
    monkeypatch.setattr(cs, "start_alarm", lambda: passed.append(clock.now))
    cs.alarm()
    return begun, passed, clock


def test_holiday_keeps_the_relay_going(monkeypatch: pytest.MonkeyPatch) -> None:
    """Thu 12-24 (early close): shift 1 stood down at 8:46 and started an alarm. That alarm
    must not just stop (it did): it starts shift 2 at 12:30, which stands down and relays on."""
    begun, passed, clock = run_alarm(monkeypatch, at(2026, 12, 24, 8, 46), {"1": "completed"})
    assert begun == ["2"] and not passed
    assert clock.now.astimezone(NY).strftime("%H:%M") == "12:30"


def test_after_shift_2_today_is_done_even_before_345(monkeypatch: pytest.MonkeyPatch) -> None:
    """A holiday's shift 2 stands down at 12:31 and starts an alarm: it naps and relays."""
    assert cs.next_wake(at(2026, 12, 24, 12, 31), {"1": "completed", "2": "completed"}) == \
        at(2026, 12, 25, 8, 45)
    begun, passed, _ = run_alarm(monkeypatch, at(2026, 12, 24, 12, 31),
                                 {"1": "completed", "2": "completed"})
    assert begun == [] and len(passed) == 1


def test_alarm_while_shift_1_runs_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    begun, passed, _ = run_alarm(monkeypatch, at(2026, 12, 28, 10, 17), {"1": "in_progress"})
    assert begun == [] and passed == []
