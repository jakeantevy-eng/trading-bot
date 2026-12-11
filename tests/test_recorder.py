from pathlib import Path

import polars as pl

from trading_bot.data.book import OrderBook, parse_ts_ns
from trading_bot.data.latency import percentiles
from trading_bot.data.quality import gaps, in_stock_hours
from trading_bot.data.recorder import Handler, Log, ParquetSink, disk_status


def test_parse_ts_ns_keeps_nanoseconds() -> None:
    assert parse_ts_ns("1970-01-01T00:00:01.000000005Z") == 1_000_000_005
    assert parse_ts_ns("1970-01-01T00:00:01.5Z") == 1_500_000_000
    assert parse_ts_ns("1970-01-01T00:00:02Z") == 2_000_000_000


def test_book_snapshot_update_delete_and_top() -> None:
    b = OrderBook()
    b.apply({"b": [{"p": 99, "s": 1}], "a": []})
    assert not b.ready  # updates before a snapshot don't count
    b.apply(
        {
            "r": True,
            "b": [{"p": 100, "s": 1}, {"p": 99, "s": 2}],
            "a": [{"p": 101, "s": 3}, {"p": 102, "s": 4}],
        }
    )
    assert b.ready
    b.apply({"b": [{"p": 100, "s": 0}], "a": [{"p": 100.5, "s": 5}]})
    bp, bs, ap, as_ = b.top(20)
    assert bp == [99.0] and bs == [2.0]
    assert ap == [100.5, 101.0, 102.0] and as_[0] == 5.0
    assert not b.crossed()
    b.apply({"b": [{"p": 101, "s": 1}], "a": []})
    assert b.crossed()


def test_top_is_capped_at_n_levels() -> None:
    b = OrderBook()
    b.apply({"r": True, "b": [{"p": float(i), "s": 1} for i in range(50)], "a": []})
    bp, _, _, _ = b.top(20)
    assert len(bp) == 20 and bp[0] == 49.0 and bp[-1] == 30.0


def test_handler_writes_partitioned_parquet(tmp_path: Path) -> None:
    sink = ParquetSink(tmp_path)
    h = Handler(sink, levels=20)
    t = "2026-12-11T01:00:00.123456789Z"
    h.handle({"T": "o", "S": "BTC/USD", "t": t, "b": [{"p": 1, "s": 1}], "a": []}, 10)
    assert sink.pending() == 0  # no snapshot yet -> nothing recorded
    h.handle(
        {
            "T": "o",
            "S": "BTC/USD",
            "t": t,
            "r": True,
            "b": [{"p": 1, "s": 1}],
            "a": [{"p": 2, "s": 1}],
        },
        1_765_414_800_000_000_000,
    )
    h.handle(
        {"T": "t", "S": "BTC/USD", "t": t, "p": 1.5, "s": 0.1, "i": 7, "tks": "B"},
        1_765_414_800_000_000_001,
    )
    h.handle(
        {"T": "q", "S": "SPY", "t": t, "bp": 1, "bs": 2, "ap": 3, "as": 4},
        1_765_414_800_000_000_002,
    )
    assert sink.flush() == 3
    files = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.parquet"))
    assert files[0].startswith("book/symbol=BTC-USD/date=2025-12-11/part-")
    assert files[1].startswith("quotes/symbol=SPY/date=")
    book = pl.read_parquet(tmp_path / files[0])
    assert book["bid_px"].to_list() == [[1.0]] and book["exch_ns"][0] == parse_ts_ns(t)
    assert not list(tmp_path.rglob("*.tmp"))


def test_disk_status_thresholds() -> None:
    cap = 20 * 10**9
    assert disk_status(0, cap, 0.8) == "ok"
    assert disk_status(16 * 10**9, cap, 0.8) == "warn"
    assert disk_status(20 * 10**9, cap, 0.8) == "full"


def test_alerts_go_to_alerts_log(tmp_path: Path) -> None:
    log = Log(tmp_path, "recorder")
    log.alert("disconnected", feed="crypto")
    assert "ALERT disconnected" in (tmp_path / "alerts.log").read_text()
    assert '"alert": true' in (tmp_path / "recorder.jsonl").read_text()


def test_percentiles() -> None:
    p = percentiles([float(x) for x in range(1, 101)])
    assert p["p50_ms"] == 50.5 and p["p99_ms"] > p["p95_ms"] > p["p50_ms"]
    assert percentiles([]) == {}


def test_gaps_and_stock_hours() -> None:
    s = 10**9
    assert gaps([0, 1 * s, 20 * s, 21 * s], 10) == [(1 * s, 19.0)]
    # Thu 2026-12-10 10:00 New York = 15:00 UTC -> open; 20:00 NY -> closed; Sat -> closed
    assert in_stock_hours(parse_ts_ns("2026-12-10T15:00:00Z"))
    assert not in_stock_hours(parse_ts_ns("2026-12-11T01:00:00Z"))
    assert not in_stock_hours(parse_ts_ns("2026-12-12T15:00:00Z"))
