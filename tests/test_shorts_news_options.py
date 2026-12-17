"""Short versions, news follow-through, 0DTE options, many stocks at once, daily ranking."""

import json
import math
from pathlib import Path

import numpy as np
import pytest
from test_paper_runner import COSTS, S, ns, run_day, session, wave

from trading_bot.data.recorder import Log
from trading_bot.execution.broker import FakeBroker
from trading_bot.execution.daily_report import ranking, record_day, table
from trading_bot.execution.paper_runner import Book, Ledger, Runner, State
from trading_bot.risk.manager import Limits
from trading_bot.strategy.base import History, SymbolBars
from trading_bot.strategy.ma_cross import MACross
from trading_bot.strategy.momentum import Momentum
from trading_bot.strategy.news import NewsFollow
from trading_bot.strategy.options_orb import OptionsORB
from trading_bot.strategy.short import Inverted, Short


def events(tmp: Path) -> list[dict]:  # type: ignore[type-arg]
    return [json.loads(x) for x in (tmp / "paper.jsonl").read_text().splitlines()]


def runner(tmp: Path, books: list[Book], bars: dict, limits: Limits | None = None,  # type: ignore[type-arg]
           start: float = 50.0, **kw: object) -> tuple[Runner, FakeBroker]:
    fb = FakeBroker(bars, COSTS, **kw)  # type: ignore[arg-type]
    r = Runner(books, fb, limits or Limits(), Log(tmp, "paper"),
               State.load(tmp / "state.json", start), Ledger(tmp / "p.sqlite"),
               kill_path=tmp / "KILL", book_start=start)
    return r, fb


def test_inverted_chart_is_upside_down() -> None:
    c = np.array([1.0, 2.0, 4.0])
    sb = SymbolBars(np.arange(3, dtype=np.int64), np.arange(1, 4, dtype=np.int64),
                    {"open": c, "high": c * 1.1, "low": c * 0.9, "close": c, "volume": c * 10})
    h = History({"X": sb})
    h._reveal("X", 3, 3)
    h._pos = {"X": -5.0}
    v = Inverted(h)
    assert list(v.series("X")) == [1.0, 0.5, 0.25]
    assert v.bar("X", -1, "high") == pytest.approx(1 / (4 * 0.9))  # high = 1 / low
    assert v.bar("X", -1, "volume") == 40.0
    assert v.position("X") == 5.0  # a short looks like a holding on the upside-down chart


def test_short_version_sells_first_and_buys_back_by_355(tmp_path: Path) -> None:
    def fall(i: int) -> float:
        return 100 - 3 * math.sin(i / 40) - i * 0.01

    short = Book("ma_cross_short", Short(MACross("SPY", 5, 20, 6.66, "day")))
    r, fb = runner(tmp_path, [short], {"SPY": session(2, wave) + session(3, fall)})
    run_day(r, fb, 3)
    orders = [e for e in events(tmp_path) if e["kind"] == "order"]
    assert orders and orders[0]["side"] == "sell"  # sold first
    assert all(float(o["qty"]).is_integer() for o in orders)  # shorts are whole shares
    assert fb.positions() == {} and r.stopped and "3:55" in r.stopped
    assert not (tmp_path / "alerts.log").exists()


def test_long_and_short_on_the_same_stock_never_flip_in_one_order(tmp_path: Path) -> None:
    longb = Book("momentum_day", Momentum("SPY", 10, 0.0, 6.66, "day"))
    shortb = Book("momentum_short", Short(Momentum("SPY", 10, 0.0, 9.99, "day")))
    r, fb = runner(tmp_path, [longb, shortb], {"SPY": session(2, wave) + session(3, wave)})
    worst = {"diff": 0.0}

    def watch(t: int) -> None:
        if not any(b.order for b in r.books):
            worst["diff"] = max(worst["diff"], abs(fb.qty.get("SPY", 0.0) - longb.qty - shortb.qty))
    run_day(r, fb, 3, on_tick=watch)
    assert not [o for o in fb.submitted if o.status == "rejected"]  # Alpaca would refuse flips
    assert worst["diff"] < 1e-9  # each strategy's own books add up to the real account
    sides = {(o.client_id.split("-")[0], o.side) for o in fb.submitted}
    assert ("momentum_day", 1) in sides and ("momentum_short", -1) in sides


def test_no_short_sale_when_the_stock_cant_be_borrowed(tmp_path: Path) -> None:
    short = Book("ma_cross_short", Short(MACross("SPY", 5, 20, 6.66, "day")))
    r, fb = runner(tmp_path, [short], {"SPY": session(2, wave) + session(3, wave)},
                   no_short={"SPY"})
    run_day(r, fb, 3)
    assert not fb.submitted
    assert any("can't be sold short" in e.get("reason", "") for e in events(tmp_path))


def test_safety_sell_buys_back_shorts(tmp_path: Path) -> None:
    short = Book("ma_cross_short", Short(MACross("SPY", 5, 20, 6.66, "day")))
    r, fb = runner(tmp_path, [short], {"SPY": session(2, wave) + session(3, wave)})
    seen = {}

    def unplug(t: int) -> None:
        if short.qty < 0 and "at" not in seen:
            r.power_check = lambda: True
            r.last_power_ns = 0
            seen["at"] = t
        if "at" in seen and t == seen["at"] + 5 * S:
            seen["qty"] = short.qty
    run_day(r, fb, 3, on_tick=unplug)
    assert seen["qty"] == 0


def test_news_follow_through_long_and_short(tmp_path: Path) -> None:
    def up_after_news(i: int) -> float:  # 10:00 news, then +1% within 5 minutes
        return 100.0 if i < 30 else (101.0 if i < 60 else 100.0)

    def down_after_news(i: int) -> float:
        return 100.0 if i < 30 else (99.0 if i < 60 else 100.0)

    bars = {"SPY": session(2, wave) + session(3, wave),
            "AAPL": session(2, wave) + session(3, up_after_news),
            "MSFT": session(2, wave) + session(3, down_after_news)}
    news = [(ns(3, 10, 0) - 30 * S, ("AAPL",)), (ns(3, 10, 0) - 20 * S, ("MSFT",))]
    longb = Book("news_day", NewsFollow(("AAPL", "MSFT"), 5, 0.003, 30, 6.66))
    shortb = Book("news_short", Short(NewsFollow(("AAPL", "MSFT"), 5, 0.003, 30, 6.66)))
    r, fb = runner(tmp_path, [longb, shortb], bars, news_items=news)
    run_day(r, fb, 3)
    first = {}
    for o in fb.submitted:
        first.setdefault(o.client_id.split("-")[0], (o.symbol, o.side))
    assert first == {"news_day": ("AAPL", 1), "news_short": ("MSFT", -1)}
    assert fb.positions() == {}


def test_0dte_options_within_the_daily_loss_cap(tmp_path: Path) -> None:
    def breakout(i: int) -> float:  # opening range 100, then breaks up, then back down
        return 100.0 if i < 30 else (106.0 + 0.01 * i if i < 120 else 99.0)

    lim = Limits(max_position=1000.0, max_gross=1000.0, max_order=1000.0, daily_loss=200.0)
    ob = Book("options_0dte", OptionsORB("SPY", 30, 1000.0))
    r, fb = runner(tmp_path, [ob], {"SPY": session(2, wave) + session(3, breakout)}, lim,
                   start=4000.0)
    run_day(r, fb, 3)
    buys = [o for o in fb.submitted if o.side > 0]
    assert buys and all("C" in o.symbol[-9:] for o in buys)  # calls on the upside break
    paid = sum(o.filled_qty * o.avg_price * 100 for o in buys)
    assert 0 < paid <= 200.0  # never more than the daily loss limit
    assert fb.positions() == {}
    sells = [o for o in fb.submitted if o.side < 0]
    assert sells and sells[0].filled_qty == buys[0].filled_qty
    assert r.stopped and "3:55" in r.stopped
    assert sells[0].client_id.split("-")[1] < str(ns(3, 11, 35))  # sold when SPY fell back


def test_daily_ranking_table(tmp_path: Path) -> None:
    f = tmp_path / "results.csv"
    record_day(f, "2026-12-14", [("a", 1000.0, 10.0), ("b", 1000.0, -5.0)])
    record_day(f, "2026-12-15", [("a", 1010.0, -10.1), ("b", 995.0, 19.9)])
    record_day(f, "2026-12-15", [("a", 1010.0, -10.1), ("b", 995.0, 19.9)])  # rerun: replaced
    rows = ranking(f, "2026-12-15")
    assert [r[0] for r in rows] == ["b", "a"]
    assert rows[0][1] == pytest.approx(0.02) and rows[0][2] == pytest.approx(0.995 * 1.02 - 1)
    assert rows[1][2] == pytest.approx(1.01 * 0.99 - 1)
    t = table(f, "2026-12-15", 0.0123, -0.004)
    assert "SPY itself: +1.23% today, -0.40% this week" in t
    assert t.index("| 1 | b |") < t.index("| 2 | a |")
    assert ranking(f, "2026-12-21") == []  # a new week starts on Monday


def test_resizing_slices_resets_each_strategys_high_mark(tmp_path: Path) -> None:
    st = State(tmp_path / "state.json", 100_000.0, 100_000.0, 0.0,
               books={"ma_cross_day": {"closed_pnl": 10.0, "peak": 8343.0}})  # old 12-way split
    b = Book("ma_cross_day", MACross("SPY", 5, 20, 6.66, "day"))
    fb = FakeBroker({"SPY": session(2, wave) + session(3, wave)}, COSTS)
    r = Runner([b], fb, Limits(), Log(tmp_path, "paper"), st, Ledger(tmp_path / "p.sqlite"),
               kill_path=tmp_path / "KILL", book_start=3700.0)
    assert b.peak == 3710.0
    t = ns(3, 9, 25)
    fb.now_ns = t
    r.preflight(t)
    assert not b.halted  # not mistaken for a 15% drop
