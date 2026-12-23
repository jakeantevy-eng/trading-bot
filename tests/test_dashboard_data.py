import sqlite3
from pathlib import Path

import pytest
import yaml

from trading_bot.dashboard.data import (
    Fill,
    ask_claude,
    holdings,
    ledger_fills,
    plain_rules,
    round_trips,
    slices,
    strategy_of,
    today_pnl,
    week_pct,
)

ROOT = Path(__file__).resolve().parents[1]


def test_order_ids_name_their_strategy() -> None:
    assert strategy_of("ma_cross_short-1797540607002564000") == "ma_cross_short"
    assert strategy_of("fix-1797540607002564000-SPY") == "fix"


def test_round_trips_long_short_open_and_options() -> None:
    f = [Fill(1, "a", "SPY", 1, 2, 100.0), Fill(2, "a", "SPY", -1, 2, 101.0),   # +2 win
         Fill(3, "b", "SPY", -1, 3, 100.0), Fill(4, "b", "SPY", 1, 3, 101.0),   # -3 loss (short)
         Fill(5, "a", "SPY", 1, 1, 100.0),                                       # still open
         Fill(6, "o", "SPY261218C00700000", 1, 2, 1.5),
         Fill(7, "o", "SPY261218C00700000", -1, 2, 2.0)]                         # +100 options
    t = round_trips(f, {"SPY": 103.0})
    got = {(x.strategy, x.side, x.closed_ns is None): x.pnl for x in t}
    assert got[("a", "long", False)] == pytest.approx(2.0)
    assert got[("b", "short", False)] == pytest.approx(-3.0)
    assert got[("a", "long", True)] == pytest.approx(3.0)  # open, valued at the mark
    assert got[("o", "long", False)] == pytest.approx(100.0)
    assert holdings(f) == {"a": {"SPY": 1.0}}
    assert today_pnl(f, {"SPY": 103.0})["a"] == pytest.approx(5.0)


def test_week_compounds_saved_days_and_today() -> None:
    rows = [{"day": "2026-12-14", "strategy": "a", "start_balance": "100", "day_pnl": "10"},
            {"day": "2026-12-15", "strategy": "a", "start_balance": "110", "day_pnl": "-11"},
            {"day": "2026-12-11", "strategy": "a", "start_balance": "100", "day_pnl": "50"}]
    assert week_pct(rows, "a", "2026-12-16", 0.01) == pytest.approx(1.1 * 0.9 * 1.01 - 1)
    assert week_pct(rows, "a", "2026-12-15", None) == pytest.approx(1.1 * 0.9 - 1)


def test_every_config_strategy_has_plain_rules_and_a_question() -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    for s in cfg["paper"]["strategies"]:
        text = plain_rules(s)
        assert "3:55 PM" in text and "{" not in text
        assert ("Short version" in text) == bool(s.get("short"))
        q = ask_claude(s["label"], text, None, 0.01, "50%", 4, "waiting")
        assert s["label"] in q and "Fake money only" in q
    sl = slices({"start_equity": 2700.0, "books": {"rsi_day": {"closed_pnl": -5.0}}}, cfg)
    assert sl["rsi_day"] == pytest.approx(2700.0 / len(cfg["paper"]["strategies"]) - 5.0) and len(sl) == len(cfg["paper"]["strategies"])


def test_ledger_is_read_without_changing_it(tmp_path: Path) -> None:
    p = tmp_path / "p.sqlite"
    db = sqlite3.connect(p)
    db.execute("CREATE TABLE orders (client_id TEXT, order_id TEXT, strategy TEXT, ts_ns INTEGER, "
               "symbol TEXT, side INTEGER, notional REAL, qty REAL, status TEXT, filled_qty REAL, "
               "avg_price REAL)")
    db.execute("INSERT INTO orders VALUES ('a-1','x','a',1,'SPY',1,NULL,2,'filled',2,100)")
    db.execute("INSERT INTO orders VALUES ('a-2','y','a',2,'SPY',-1,NULL,2,'rejected',0,0)")
    db.commit()
    db.close()
    assert ledger_fills(p) == [Fill(1, "a", "SPY", 1, 2.0, 100.0)]
