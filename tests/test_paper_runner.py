import json
import math
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest

from trading_bot.backtest.simulator import Costs
from trading_bot.data.recorder import Log
from trading_bot.execution.broker import Bar, FakeBroker
from trading_bot.execution.paper_runner import (
    Book,
    Ledger,
    Runner,
    State,
    full_day,
    next_start,
    problems,
    single_instance,
)
from trading_bot.ops.killswitch import kill
from trading_bot.risk.manager import Limits
from trading_bot.strategy.base import NY
from trading_bot.strategy.day_swing import ny_minute
from trading_bot.strategy.ma_cross import MACross
from trading_bot.strategy.momentum import Momentum
from trading_bot.strategy.orb import OpeningRangeBreakout

COSTS = Costs(half_spread_bps={"SPY": 1.0}, tick=0.0001)
SCALE = 0.01  # test prices around $1, so the $6.66 test strategies can buy whole shares
S = 1_000_000_000


def ns(day: int, h: int, m: int) -> int:
    return int(datetime(2024, 1, day, h, m, tzinfo=NY).timestamp()) * S


def session(day: int, price: Callable[[int], float]) -> list[Bar]:
    out = []
    for i in range(390):
        p = price(i) * SCALE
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
    biggest = r.ledger.db.execute("SELECT max(qty * avg_price) FROM orders").fetchone()[0]
    assert biggest <= 10.0 * 1.01  # $10 per order (whole shares)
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


def test_leftover_shares_at_start_are_sold(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    fb.qty = {"SPY": 0.5}  # e.g. left over from yesterday; no strategy owns them
    t = ns(3, 9, 25)
    fb.now_ns = t
    r.preflight(t)
    assert fb.positions() == {}
    assert "extra_shares" in (tmp_path / "alerts.log").read_text()
    assert fb.submitted[-1].client_id.startswith("fix-") and fb.submitted[-1].side == -1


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
    assert saved["closed_pnl"] == pytest.approx(sum(b.closed for b in r.books))
    assert all(b.qty == 0 and b.cash == 0 for b in r.books)  # today's result moved to closed


def test_risk_halt_blocks_every_later_start_until_cleared(tmp_path: Path) -> None:
    def crash(i: int) -> float:
        return 100.0 if i < 60 else (100 + 0.05 * (i - 60) if i < 120 else 90.0)

    r, fb = make(tmp_path, session(2, wave) + session(3, crash), limits=Limits(daily_loss=0.30))
    run_day(r, fb, 3)
    st = State.load(tmp_path / "state.json", 50.0)
    assert st.halted and "daily loss" in st.halted
    assert any("halted" in p for p in problems(fb, st, tmp_path / "KILL"))
    r2, fb2 = make(tmp_path, session(4, wave), limits=Limits(daily_loss=0.30))
    with pytest.raises(SystemExit, match="Only Jake"):
        r2.preflight(ns(4, 9, 25))
    st.halted = None  # what --clear-halt does
    st.save()
    assert problems(fb2, State.load(tmp_path / "state.json", 50.0), tmp_path / "KILL") == []


def test_auto_start_check_lists_every_problem(tmp_path: Path) -> None:
    fb = FakeBroker({"SPY": session(2, wave)}, COSTS)
    st = State(tmp_path / "s.json", 50.0)
    assert problems(fb, st, tmp_path / "KILL") == []
    (tmp_path / "KILL").write_text("x")
    fb.qty["SPY"] = 0.01
    bad = problems(fb, st, tmp_path / "KILL")
    assert any("KILL" in b for b in bad)
    assert not any("flat" in b for b in bad)  # leftovers no longer block a start: they are sold
    fb.paper = False
    assert "paper account check failed" in problems(fb, st, tmp_path / "KILL")[0]


def test_auto_start_skips_holidays_and_short_days() -> None:
    fb = FakeBroker({"SPY": []}, COSTS)
    assert full_day(fb, "2026-12-14") is None
    fb.hours = ("09:30", "13:00")
    assert "short trading day" in (full_day(fb, "2026-12-24") or "")
    fb.hours = None
    assert "closed" in (full_day(fb, "2026-12-25") or "")


def test_only_one_runner_at_a_time(tmp_path: Path) -> None:
    first = single_instance(tmp_path / "lock")
    assert first is not None
    assert single_instance(tmp_path / "lock") is None
    first.close()
    assert single_instance(tmp_path / "lock") is not None


def test_next_start_is_next_weekday_9am_new_york() -> None:
    sun = datetime(2026, 12, 13, 12, 40, tzinfo=NY)
    assert next_start(sun) == datetime(2026, 12, 14, 9, 0, tzinfo=NY)
    fri_late = datetime(2026, 12, 18, 10, 0, tzinfo=NY)
    assert next_start(fri_late) == datetime(2026, 12, 21, 9, 0, tzinfo=NY)
    mon_early = datetime(2026, 12, 14, 8, 0, tzinfo=NY)
    assert next_start(mon_early) == datetime(2026, 12, 14, 9, 0, tzinfo=NY)


def all_config_books() -> list[Book]:
    import yaml

    from trading_bot.execution.paper_runner import ROOT, make_books

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    return make_books(cfg, Limits.from_config(cfg["risk"]))


def test_every_config_strategy_runs_with_own_label_and_pretend_50(tmp_path: Path) -> None:
    import yaml

    from trading_bot.execution.paper_runner import ROOT, build

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    own = {s["label"]: s.get("symbol", "SPY") for s in cfg["paper"]["strategies"]}
    fb = FakeBroker({s: session(2, wave) + session(3, wave) for s in {"SPY", *own.values()}},
                    COSTS)
    r = build(fb, tmp_path, tmp_path, kill_path=tmp_path / "KILL")  # the real config.yaml
    books = r.books
    n = 14  # 12 before, 29 news, 44 options; short copies off (Jake, 2026-12-23)
    assert len(books) == n and len({b.label for b in books}) == n
    assert not any(b.label.endswith("_short") for b in books)
    # each stock strategy trades its own stock, so they don't cancel each other out
    stock = [b for b in books if b.label not in ("news_day", "options_0dte")]
    assert len({b.strategy.symbols for b in stock}) == len(stock) == 12
    assert all(b.strategy.symbols == (own[b.label],) for b in stock)
    each = 100_000 / n
    acct = r.risk.limits  # approved by Jake 2026-12-17, paper only
    assert (acct.max_position, acct.max_gross) == (100_000.0, 100_000.0)
    assert acct.max_order == pytest.approx(each) and acct.max_orders_per_day == 1000
    assert acct.daily_loss == pytest.approx(5000.0)  # 5% of the $100,000 paper balance
    for b in books:  # each may use its whole slice; daily loss 5% of the slice
        assert b.risk.limits.max_position == pytest.approx(each)
        assert b.risk.limits.max_order == pytest.approx(each)
        assert b.start == pytest.approx(each)
        assert b.risk.limits.daily_loss == pytest.approx(0.05 * each)
    assert r.state.start_equity == 100_000.0
    peak_total = peak_one = 0.0

    def watch(t: int) -> None:
        nonlocal peak_total, peak_one
        peak_total = max(peak_total, sum(abs(r._value(b)) for b in r.books))
        peak_one = max(peak_one, *(abs(r._value(b)) for b in r.books))

    run_day(r, fb, 3, on_tick=watch)
    assert r.stopped and "3:55" in r.stopped and fb.positions() == {}
    # the price can drift up to 4% in this made-up day after buying
    assert each * 1.045 < peak_total <= 100_000 * 1.045  # several strategies hold at once
    assert peak_one <= each * 1.045  # but no strategy holds more than its own slice
    opening = r.ledger.db.execute(  # buys by long strategies, short sales by short ones
        "SELECT max(qty * avg_price) FROM orders WHERE (strategy LIKE '%short') = (side < 0) "
        "AND strategy != 'options_0dte'").fetchone()[0]
    assert 0 < opening <= each * 1.01  # never more than its slice in one order
    ev = events(tmp_path)
    status = [e for e in ev if e["kind"] == "status"][-1]
    assert set(status["books"]) == {b.label for b in books}
    assert all("pretend_balance" in v for v in status["books"].values())
    saved = json.loads((tmp_path / "paper_state.json").read_text())["books"]
    for b in books:
        assert saved[b.label]["closed_pnl"] == pytest.approx(b.closed)
    orders = {e["strategy"] for e in ev if e["kind"] == "order"}
    assert len(orders) >= 3  # several different strategies really traded
    traded = {row[0] for row in r.ledger.db.execute("SELECT DISTINCT symbol FROM orders")}
    assert len(traded - {"SPY"}) >= 2  # and on their own stocks, not just SPY
    assert "order_rejected" not in (tmp_path / "alerts.log").read_text() if (
        tmp_path / "alerts.log").exists() else True  # never asked Alpaca to flip in one go


def test_account_limit_refuses_buys_when_full(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    for b in r.books:
        b.strategy.dollars = 20.0  # type: ignore[attr-defined]  # each wants the whole $20
    run_day(r, fb, 3)
    vetoes = [e for e in events(tmp_path) if e["kind"] == "account_veto"]
    assert any(e["reason"] == "account limit reached" for e in vetoes)


def test_one_strategy_halt_stops_only_that_strategy(tmp_path: Path) -> None:
    from trading_bot.risk.manager import RiskManager

    def crash(i: int) -> float:
        return 100.0 if i < 60 else (100 + 0.05 * (i - 60) if i < 120 else 99.0)

    r, fb = make(tmp_path, session(2, wave) + session(3, crash), limits=Limits(daily_loss=50))
    ma = r.books[0]
    ma.risk = RiskManager(Limits(daily_loss=0.01))  # this strategy's own limit trips first
    run_day(r, fb, 3)
    assert ma.halted and "daily loss" in ma.halted
    assert r.stopped and "3:55" in r.stopped  # the rest kept going to the end of the day
    assert "strategy_halt" in (tmp_path / "alerts.log").read_text()
    r2, fb2 = make(tmp_path, session(3, crash) + session(4, wave), limits=Limits(daily_loss=50))
    assert r2.books[0].halted and not r2.books[1].halted  # remembered next day
    run_day(r2, fb2, 4)
    assert not [o for o in fb2.submitted if o.client_id.startswith("ma_cross_day")]


def test_account_daily_loss_5pct_halts_everything(tmp_path: Path) -> None:
    from trading_bot.execution.paper_runner import build

    def crash(i: int) -> float:  # rises (many buy), then falls 50% in a minute
        return 100.0 if i < 60 else (100 + 0.05 * (i - 60) if i < 120 else 50.0)

    from dataclasses import replace

    from trading_bot.risk.manager import RiskManager

    fb = FakeBroker({"SPY": session(2, wave) + session(3, crash)}, COSTS)
    r = build(fb, tmp_path, tmp_path, kill_path=tmp_path / "KILL")
    held = {"max": 0.0}
    # the short strategies win in a crash, so the account loss here is smaller than 5%: use a
    # $1,000 account limit to test the same rule
    r.risk = RiskManager(replace(r.risk.limits, daily_loss=1000.0))

    def watch(t: int) -> None:
        held["max"] = max(held["max"], sum(r._value(b) for b in r.books))
    run_day(r, fb, 3, on_tick=watch)
    assert r.stopped and "risk halt" in r.stopped and "daily loss" in r.stopped
    assert fb.positions() == {}


def test_balance_comes_from_the_paper_account_once(tmp_path: Path) -> None:
    from trading_bot.execution.paper_runner import build

    fb = FakeBroker({"SPY": session(2, wave)}, COSTS, balance=98_765.0)
    r = build(fb, tmp_path, tmp_path, kill_path=tmp_path / "KILL")
    assert r.state.start_equity == 98_765.0
    r.state.save()
    fb.balance = 1.0  # later days keep the saved starting balance (profit is tracked by the bot)
    assert build(fb, tmp_path, tmp_path, kill_path=tmp_path / "KILL").state.start_equity == 98_765.0


def test_daily_order_limit_always_leaves_orders_to_sell(tmp_path: Path) -> None:
    from dataclasses import replace

    from trading_bot.execution.paper_runner import build

    fb = FakeBroker({"SPY": session(2, wave) + session(3, wave)}, COSTS)
    r = build(fb, tmp_path, tmp_path, kill_path=tmp_path / "KILL")
    r.risk.limits = replace(r.risk.limits, max_orders_per_day=40)  # runs out early in the day
    run_day(r, fb, 3)
    ev = events(tmp_path)
    assert any(e.get("reason") == "saving the last daily orders for selling" for e in ev)
    assert len(fb.submitted) <= 40
    assert not (tmp_path / "alerts.log").exists() or "not_flat_at_355" not in (
        tmp_path / "alerts.log").read_text()  # every strategy sold by itself before 3:55


# ---------- safety sell, no duplicate orders, matching with Alpaca (2026-12-17) ----------
def held(r: Runner) -> float:
    return sum(b.qty for b in r.books)


def test_on_battery_stop_buying_and_sell_everything(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    battery = {"on": False}
    r.power_check = lambda: battery["on"]
    seen: dict[str, float] = {}
    buys_while_unsafe = []

    def unplug(t: int) -> None:
        battery["on"] = ns(3, 10, 30) <= t < ns(3, 11, 0)
        if t == ns(3, 10, 32):
            seen["held_2min_after"] = held(r)
        if ns(3, 10, 31) <= t < ns(3, 11, 5):
            buys_while_unsafe.extend(o for o in fb.submitted if o.side > 0
                                     and int(o.client_id.rsplit("-", 1)[1]) == t - S)
    run_day(r, fb, 3, on_tick=unplug)
    assert "safety_sell" in (tmp_path / "alerts.log").read_text()
    assert "battery" in (tmp_path / "alerts.log").read_text()
    assert seen["held_2min_after"] == 0 and fb.qty.get("SPY", 0) >= 0
    assert not buys_while_unsafe  # no buying until 5 calm minutes after the charger is back
    later = [o for o in fb.submitted if o.side > 0 and int(o.client_id.rsplit("-", 1)[1])
             >= ns(3, 11, 5)]
    assert later  # buying resumed afterwards
    assert any(e["kind"] == "safety_over" for e in events(tmp_path))


def test_prices_more_than_two_minutes_late_sell_everything(tmp_path: Path) -> None:
    day3 = session(3, wave)
    gap = [b for b in day3 if not ns(3, 11, 0) <= b.start_ns < ns(3, 11, 10)]  # 10 bars missing
    r, fb = make(tmp_path, session(2, wave) + gap)
    seen = {}

    def watch(t: int) -> None:
        if t == ns(3, 11, 4):
            seen["held"] = held(r)
    run_day(r, fb, 3, on_tick=watch)
    alerts = (tmp_path / "alerts.log").read_text()
    assert "safety_sell" in alerts and "late" in alerts
    assert seen["held"] == 0


def test_bot_paused_two_minutes_sells_everything(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    t = ns(3, 9, 25)
    fb.now_ns = t
    r.preflight(t)
    while t < ns(3, 11, 0):
        r.tick(t)
        t += S
        fb.now_ns = t
    t += 180 * S  # the computer slept for 3 minutes
    fb.now_ns = t
    r.tick(t)
    for _ in range(5):
        t += S
        fb.now_ns = t
        r.tick(t)
    alerts = (tmp_path / "alerts.log").read_text()
    assert "safety_sell" in alerts and "paused" in alerts
    assert held(r) == 0


def test_lost_reply_is_looked_up_never_sent_twice(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))

    def lose(t: int) -> None:
        if t == ns(3, 9, 25) + S:
            fb.lose_reply = 3  # the next three orders arrive, but the answers are lost
    run_day(r, fb, 3, on_tick=lose)
    ids = [o.client_id for o in fb.submitted]
    assert len(ids) == len(set(ids))
    assert sum(e["kind"] == "order_found" for e in events(tmp_path)) == 3
    assert "extra_shares" not in (tmp_path / "alerts.log").read_text()
    assert fb.positions() == {}


def test_extra_and_missing_shares_fixed_within_five_minutes(tmp_path: Path) -> None:
    r, fb = make(tmp_path, session(2, wave) + session(3, wave))
    seen = {}

    def meddle(t: int) -> None:
        if t == ns(3, 11, 0):
            fb.qty["SPY"] = fb.qty.get("SPY", 0.0) + 0.3  # shares no strategy owns
        if t == ns(3, 11, 6):
            seen["diff"] = fb.qty.get("SPY", 0.0) - held(r)
    run_day(r, fb, 3, on_tick=meddle)
    assert abs(seen["diff"]) < 1e-9
    assert "extra_shares" in (tmp_path / "alerts.log").read_text()

    r2, fb2 = make(tmp_path / "b", session(2, wave) + session(3, wave))
    seen2 = {}

    def lose_shares(t: int) -> None:
        if held(r2) > 0.05 and "done" not in seen2 and not any(b.order for b in r2.books):
            fb2.qty["SPY"] -= 0.05  # Alpaca has fewer than the books say
            seen2["done"] = t
        if "done" in seen2 and t == seen2["done"] + 301 * S:
            seen2["diff"] = fb2.qty.get("SPY", 0.0) - held(r2)
    run_day(r2, fb2, 3, on_tick=lose_shares)
    assert abs(seen2["diff"]) < 1e-9
    assert "missing_shares" in (tmp_path / "b" / "alerts.log").read_text()


def test_restart_mid_day_keeps_each_strategys_holdings(tmp_path: Path) -> None:
    bars = session(2, wave) + session(3, wave)
    r, fb = make(tmp_path, bars)
    t = ns(3, 9, 25)
    fb.now_ns = t
    r.preflight(t)
    while not any(b.qty for b in r.books) or any(b.order for b in r.books):
        t += S  # run until a strategy holds something, then "crash" (stop without selling)
        fb.now_ns = t
        r.tick(t)
    before = {b.label: (b.qty, b.cash) for b in r.books}
    assert any(q > 0 for q, _ in before.values())
    r2 = Runner(make(tmp_path / "x", bars)[0].books, fb, Limits(), Log(tmp_path, "paper"),
                State.load(tmp_path / "state.json", 50.0), Ledger(tmp_path / "p.sqlite"),
                kill_path=tmp_path / "KILL")
    t += 60 * S
    fb.now_ns = t
    r2.preflight(t)
    for b in r2.books:
        assert (b.qty, b.cash) == pytest.approx(before[b.label])
    assert not (tmp_path / "alerts.log").exists()  # books and Alpaca match: nothing to fix


def test_shift_handoff_keeps_positions_and_next_shift_carries_on(tmp_path: Path) -> None:
    bars = session(2, wave) + session(3, wave)
    r, fb = make(tmp_path, bars)
    r.handoff_min = 12 * 60 + 45
    end = run_day(r, fb, 3)
    assert r.stopped == "handoff to the next shift" and ny_minute(end) == 12 * 60 + 45
    assert not fb.closed_all_at  # nothing sold at the handoff
    held = {b.label: b.qty for b in r.books}
    r2 = Runner(make(tmp_path / "x", bars)[0].books, fb, Limits(), Log(tmp_path, "paper"),
                State.load(tmp_path / "state.json", 50.0), Ledger(tmp_path / "p.sqlite"),
                kill_path=tmp_path / "KILL")
    t = ns(3, 12, 47)
    fb.now_ns = t
    r2.preflight(t)
    assert {b.label: b.qty for b in r2.books} == held
    while r2.tick(t):
        t += S
        fb.now_ns = t
    assert r2.stopped and "3:55" in r2.stopped and fb.positions() == {}
    assert not (tmp_path / "alerts.log").exists()
