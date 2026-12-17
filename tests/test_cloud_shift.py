from datetime import datetime

from trading_bot.ops.cloud_shift import CRON, decide
from trading_bot.strategy.base import NY


def at(y: int, mo: int, d: int, h: int, mi: int) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=NY)


def test_exactly_one_start_time_trades_in_each_season() -> None:
    winter = at(2026, 12, 18, 8, 50)  # Friday, EST
    summer = at(2027, 6, 18, 8, 50)  # Friday, EDT
    for shift in ("1", "2"):
        w = [c for c in CRON[shift].values() if decide(shift, c, winter) is None]
        s = [c for c in CRON[shift].values() if decide(shift, c, summer) is None]
        assert w == [CRON[shift]["winter"]] and s == [CRON[shift]["summer"]]


def test_utc_start_times_are_the_right_new_york_times() -> None:
    from datetime import UTC
    for shift, want in (("1", (8, 50)), ("2", (12, 30))):
        for season, day in (("winter", (2026, 12, 18)), ("summer", (2027, 6, 18))):
            mi, h = (int(x) for x in CRON[shift][season].split()[:2])
            ny = datetime(*day, h, mi, tzinfo=UTC).astimezone(NY)
            assert (ny.hour, ny.minute) == want


def test_weekend_late_and_by_hand() -> None:
    assert decide("1", "", at(2026, 12, 19, 9, 0)) == "weekend"
    assert decide("1", "", at(2026, 12, 18, 9, 0)) is None  # started by hand
    assert "too late" in (decide("1", "", at(2026, 12, 18, 12, 31)) or "")
    assert decide("2", "", at(2026, 12, 18, 12, 46)) is None
    assert "too late" in (decide("2", "", at(2026, 12, 18, 15, 46)) or "")
