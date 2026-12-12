import json
import math
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

from trading_bot.backtest.simulator import Costs
from trading_bot.data.recorder import Log
from trading_bot.execution.broker import Bar, FakeBroker
from trading_bot.execution.paper_runner import Book, Ledger, Runner, State
from trading_bot.ops.killswitch import kill
from trading_bot.risk.manager import Limits
from trading_bot.strategy.base import NY
from trading_bot.strategy.day_swing import ny_minute
from trading_bot.strategy.ma_cross import MACross
from trading_bot.strategy.momentum import Momentum
from trading_bot.strategy.orb import OpeningRangeBreakout

COSTS = Costs(half_spread_bps={"SPY": 1.0})
S = 1_000_000_000


def ns(day: int, h: int, m: int) -> int:
    return int(datetime(2024, 1, day, h, m, tzinfo=NY).timestamp()) * S


def session(day: int, price: Callable[[int], float]) -> list[Bar]:
    out = []
    for i in range(390):
        p = price(i)
        out.append(Bar(ns(day, 9, 30) + i * 60 * S, p, p + 0.05, p - 0.05, p, 1e6))
    return out


def wave(i: int) -> float:
    return 100 + 2 * math.sin(i / 40)  # ups and downs all day: plenty of signals


def make(tmp: Path, bars: list[Bar], limits: Limits | None = None,
         state: State | None = None) -> tuple[Runner, FakeBroker]:
    fb = FakeBroker({"SPY": bars}, COSTS)
    books = [Book("ma_cross_day", MACross("SPY", 5, 20, 6.66, "day")),
             Book("momentum_day", Momentum("SPY", 10, 0.002, 6.66, "day")),
             Book("orb_day", OpeningRangeBreakout("SPY", 15, "mid", 6.66))]
    r = Runner(books, fb, limits or Limits(), Log(tmp, "paper"),
               state or State.load(tmp / "state.json", 50.0), Ledger(tmp / "p.sqlite"),
               kill_path=tmp / "KILL")
    return r, fb


def run_day(r: Runner, fb: FakeBroker, day: int, until: tuple[int, int] = (16, 30),
            on_tick: Callable[[int], None] | None = None) -> int:
    t = ns(day, 9, 25)
    fb.now_ns = t
    r.preflight(t)
    while r.tick(t) and t < ns(day, *until):
        t += S
        fb.now_ns = t
        if on_tick:
            on_tick(t)
    return t


def events(tmp: Path) -> list[dict]:  # type: ignore[type-arg]
    return [json.loads(x) for x in (tmp / "paper.jsonl").read_text().splitlines()]


def test_full_day_three_strategies_labeled_capped_and_flat_by_355(tmp_path: Path) -> None:
    bars = session(2, wave) + session(3, wave)
    r, fb = make(tmp_path, bars)
    peak_total = 0.0

    def watch(t: int) -> None:
        nonlocal peak_total
        peak_total = max(peak_total, sum(b.value(r.price) for b in r.books))

    end = run_day(r, fb, 3, on_tick=watch)
    ev = events(tmp_path)
    orders = [e for e in ev if e["kind"] == "order"]
    labels = {e["strategy"] for e in orders}
    assert labels <= {"ma_cross_day", "momentum_day", "orb_day"} and len(labels) >= 2
    assert peak_total <= 20.0 + 0.5  # account-wide $20 limit (small drift allowed)
    assert all(e["notional"] is None or e["notional"] <= 10.0 for e in orders)
    assert fb.positions() == {}
    assert ny_minute(end) == 15 * 60 + 55 and r.stopped and "3:55" in r.stopped
    decisions = [e for e in ev if e["kind"] == "decision"]
    assert {e["strategy"] for e in decisions} == {"ma_cross_day", "momentum_day", "orb_day"}
    assert all("bar" in e and "target" in e for e in decisions)  # inputs logged for replay


def test_every_order_is_one_second_apart(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    run_day(r, fb, 3)
    ids = [o.client_id for o in fb.submitted]
    stamps = [int(c.rsplit("-", 1)[1]) // S for c in ids]
    assert len(stamps) == len(set(stamps))


def test_kill_file_stops_and_flattens_within_two_seconds(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    kill_at = ns(3, 11, 0)

    def maybe_kill(t: int) -> None:
        if t == kill_at:
            (tmp_path / "KILL").write_text("x")

    end = run_day(r, fb, 3, on_tick=maybe_kill)
    assert end - kill_at <= 2 * S
    assert r.stopped == "KILL file found" and fb.positions() == {}
    assert fb.closed_all_at and fb.closed_all_at[-1] - kill_at <= 2 * S


def test_killswitch_command_works_and_blocks_restart(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave))
    fb.qty = {"SPY": 0.01}
    msgs = kill(fb, tmp_path / "KILL")
    assert msgs[-1] == "Account is flat." and (tmp_path / "KILL").exists()
    with pytest.raises(SystemExit, match="KILL file exists"):
        r.preflight(ns(2, 9, 25))


def test_refuses_to_start_if_account_not_flat(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave))
    fb.qty = {"SPY": 0.5}
    with pytest.raises(SystemExit, match="must start flat"):
        r.preflight(ns(2, 9, 25))


def test_refuses_non_paper_account(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave))
    fb.paper = False
    with pytest.raises(RuntimeError, match="not the paper account"):
        r.preflight(ns(2, 9, 25))


def test_stale_quotes_block_orders(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    fb.quote_age_ns = 600_000_000  # 600 ms old: over the 500 ms limit
    run_day(r, fb, 3)
    assert fb.submitted == []
    assert any(e["kind"] == "veto" and e["reason"] == "stale quote" for e in events(tmp_path))


def test_daily_loss_halt_sells_everything_and_stops(tmp_path: Path) -> None:
    def crash(i: int) -> float:  # flat, rises (strategies buy), then drops 12% in a minute
        return 100.0 if i < 60 else (100 + 0.05 * (i - 60) if i < 120 else 90.0)

    lim = Limits(daily_loss=0.30)
    r, fb = make(tmp_path, session(2, wave) + session(3, crash), limits=lim)
    run_day(r, fb, 3)
    assert r.stopped and "risk halt" in r.stopped and "daily loss" in r.stopped
    assert fb.positions() == {}
    assert "ALERT stopped" in (tmp_path / "alerts.log").read_text()


def test_15pct_drop_blocks_start_for_good(tmp_path: Path) -> None:
    st = State(tmp_path / "state.json", 50.0, peak=60.0, closed_pnl=0.0)  # equity 50 < 51
    r, _ = make(tmp_path, session(2, wave), state=st)
    with pytest.raises(SystemExit, match="Stopped for good"):
        r.preflight(ns(2, 9, 25))


def test_rejected_order_alerts_and_is_retried(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    fb.reject_next = True
    run_day(r, fb, 3)
    assert fb.submitted[0].status == "rejected"
    assert any(o.status == "filled" for o in fb.submitted[1:])
    assert "order_rejected" in (tmp_path / "alerts.log").read_text()


def test_network_failure_is_logged_and_survived(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))

    def flaky(t: int) -> None:
        fb.fail_requests = ns(3, 10, 0) <= t < ns(3, 10, 2)

    run_day(r, fb, 3, on_tick=flaky)
    assert "tick_error" in (tmp_path / "alerts.log").read_text()
    assert r.stopped and "3:55" in r.stopped and fb.positions() == {}


def test_daily_pnl_saved_for_the_drop_rule(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    run_day(r, fb, 3)
    saved = json.loads((tmp_path / "state.json").read_text())
    assert saved["_"].startswith("state:")
    assert saved["closed_pnl"] == pytest.approx(sum(b.pnl(r.price) for b in r.books))
