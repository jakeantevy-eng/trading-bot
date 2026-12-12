import pytest

from trading_bot.backtest.simulator import Costs, StockFeeDay, round_up_cent
from trading_bot.risk.manager import Limits, RiskManager

C = Costs(half_spread_bps={"SPY": 1.0, "BTC/USD": 2.0})
DAY = "2024-01-02"


# ---- costs ----
def test_buyers_pay_up_sellers_get_less() -> None:
    buy, sell = C.fill_price("SPY", +1, 500.0), C.fill_price("SPY", -1, 500.0)
    # half spread 1 bp = $0.05, slippage max(1 tick, 1 bp) = $0.05
    assert buy == pytest.approx(500.10) and sell == pytest.approx(499.90)


def test_slippage_is_at_least_one_tick() -> None:
    assert C.slippage(1.0) == pytest.approx(0.01)  # 1 bp of $1 is tiny, so 1 tick wins


def test_slippage_multiplier_for_sensitivity_test() -> None:
    hi = Costs(half_spread_bps={}, slip_mult=1.5)
    assert hi.slippage(500.0) == pytest.approx(0.075)


def test_crypto_pays_taker_fee_both_ways() -> None:
    assert C.fee("BTC/USD", +1, 0.001, 10_000) == pytest.approx(0.025)
    assert C.fee("BTC/USD", -1, 0.001, 10_000) == pytest.approx(0.025)


def test_stock_fees_sells_only_except_tiny_cat() -> None:
    assert C.fee("SPY", +1, 1.0, 500) == pytest.approx(0.000000333)
    sell = C.fee("SPY", -1, 1.0, 500)
    assert sell == pytest.approx(500 * 20.60 / 1e6 + 0.000195 + 0.000000333)


def test_taf_is_capped() -> None:
    big = C.fee("SPY", -1, 1_000_000, 0.0)
    assert big == pytest.approx(9.79 + 0.333)


def test_daily_stock_fees_round_up_to_a_cent() -> None:
    assert round_up_cent(0.00083) == 0.01
    assert round_up_cent(0.01) == 0.01
    assert round_up_cent(0.0) == 0.0
    d = StockFeeDay()
    assert d.add("d1", 0.0002) == 0.0
    assert d.add("d1", 0.0002) == 0.0
    assert d.add("d2", 0.0001) == 0.01  # day 1 total charged as 1 cent when day 2 starts
    assert d.close_day() == 0.01


# ---- risk ----
def rm() -> RiskManager:
    return RiskManager(Limits())


def test_order_capped_at_10_and_position_at_20() -> None:
    r = rm()
    assert r.size_order("SPY", 100.0, 0.0, {}, 1 * 10**9, DAY) == 10.0
    assert r.size_order("SPY", 100.0, 15.0, {"SPY": 15.0}, 2 * 10**9, DAY) == 5.0


def test_gross_exposure_capped_at_30() -> None:
    r = rm()
    assert r.size_order("QQQ", 20.0, 0.0, {"SPY": 20.0}, 10**9, DAY) == 10.0
    assert r.size_order("QQQ", 20.0, 10.0, {"SPY": 20.0, "QQQ": 10.0}, 2 * 10**9, DAY) == 0.0


def test_no_shorting_and_tiny_orders_skipped_but_full_close_allowed() -> None:
    r = rm()
    assert r.size_order("SPY", -5.0, 0.0, {}, 10**9, DAY) == 0.0
    assert any("short" in v for v in r.vetoes)
    assert r.size_order("SPY", 10.5, 10.0, {"SPY": 10.0}, 2 * 10**9, DAY) == 0.0  # $0.50 < $1
    assert r.size_order("SPY", 0.0, 0.4, {"SPY": 0.4}, 3 * 10**9, DAY) == pytest.approx(-0.4)


def test_one_order_per_second_and_200_per_day() -> None:
    r = rm()
    assert r.size_order("SPY", 5.0, 0.0, {}, 10**9, DAY) == 5.0
    assert r.size_order("QQQ", 5.0, 0.0, {"SPY": 5.0}, 10**9 + 1, DAY) == 0.0
    r2 = RiskManager(Limits(max_orders_per_day=2))
    for i in range(2):
        assert r2.size_order("SPY", 5.0, 0.0, {}, (i + 1) * 10**9, DAY) == 5.0
    assert r2.size_order("SPY", 5.0, 0.0, {}, 9 * 10**9, DAY) == 0.0
    assert r2.size_order("SPY", 5.0, 0.0, {}, 99 * 10**9, "2024-01-03") == 5.0  # new day resets


def test_daily_loss_halts_and_blocks_orders() -> None:
    r = rm()
    assert r.on_equity(50.0, "d1") is None
    assert r.on_equity(49.0, "d2") is None  # day 2 counts from day 1's last value, 50
    assert r.on_equity(47.6, "d2") is None  # down 2.40
    assert "daily loss" in (r.on_equity(47.5, "d2") or "")  # down 2.50
    assert r.size_order("SPY", 10.0, 0.0, {}, 10**9, "d2") == 0.0


def test_drawdown_15pct_from_peak_halts() -> None:
    r = RiskManager(Limits(daily_loss=1e9))
    r.on_equity(50.0, "d1")
    r.on_equity(60.0, "d2")
    assert r.on_equity(51.1, "d3") is None
    assert "drawdown" in (r.on_equity(51.0, "d4") or "")


def test_stale_data_and_fat_finger() -> None:
    r = rm()
    assert r.stale(0, 501 * 10**6) and not r.stale(0, 499 * 10**6)
    assert r.fat_finger(100.6, 100.0) and not r.fat_finger(100.4, 100.0)


def test_daily_halt_lasts_until_restart_live_but_resumes_next_day_in_simulator() -> None:
    live = rm()
    live.on_equity(50.0, "d1")
    live.on_equity(47.0, "d1")
    assert live.halted and not live.maybe_resume("d2") and live.halted
    sim_rm = RiskManager(Limits(), resume_daily_halt=True)
    sim_rm.on_equity(50.0, "d1")
    sim_rm.on_equity(47.0, "d1")
    assert not sim_rm.maybe_resume("d1")  # same day: still halted
    assert sim_rm.maybe_resume("d2") and sim_rm.halted is None


def test_drawdown_halt_never_resumes() -> None:
    r = RiskManager(Limits(daily_loss=1e9), resume_daily_halt=True)
    r.on_equity(50.0, "d1")
    r.on_equity(42.0, "d2")
    assert not r.maybe_resume("d3") and r.final_halt
