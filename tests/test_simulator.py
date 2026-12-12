from datetime import UTC, date, datetime, timedelta

import numpy as np
import polars as pl
import pytest

from trading_bot.backtest.simulator import Costs, SimConfig, Simulator, to_symbol_bars
from trading_bot.risk.manager import Limits
from trading_bot.strategy.base import History, LookAheadError, SymbolBars

COSTS = Costs(half_spread_bps={"SPY": 1.0, "BTC/USD": 2.0})
NO_RANDOM = SimConfig(reject_prob=0.0, max_volume_fraction=1.0)


def daily(symbol: str, opens: list[float], closes: list[float] | None = None,
          lows: list[float] | None = None, volume: float = 1e9,
          start: datetime = datetime(2024, 1, 1, 5, tzinfo=UTC)) -> SymbolBars:
    n = len(opens)
    closes = closes or opens
    df = pl.DataFrame({
        "ts": [start + timedelta(days=i) for i in range(n)],
        "open": opens, "high": [max(o, c) for o, c in zip(opens, closes, strict=True)],
        "low": lows or [min(o, c) for o, c in zip(opens, closes, strict=True)],
        "close": closes, "volume": [volume] * n,
    })
    return to_symbol_bars(df, symbol, "1Day")


class Nothing:
    name, symbols = "nothing", ("SPY",)

    def on_bar(self, h: History) -> dict[str, float]:
        return {}


class Script:
    """Targets by bar count: {after_n_bars: {symbol: dollars}}."""

    def __init__(self, plan: dict[int, dict[str, float]], symbol: str = "SPY") -> None:
        self.name, self.symbols, self.plan, self.sym = "script", (symbol,), plan, symbol
        self.seen: list[int] = []

    def on_bar(self, h: History) -> dict[str, float]:
        self.seen.append(h.count(self.sym))
        return self.plan.get(h.count(self.sym), {})


def sim(cfg: SimConfig = NO_RANDOM, limits: Limits | None = None,
        rates: pl.DataFrame | None = None) -> Simulator:
    return Simulator(COSTS, limits or Limits(), cfg, rates)


def test_zero_signal_strategy_makes_exactly_zero() -> None:
    r = sim().run(Nothing(), {"SPY": daily("SPY", [100, 101, 99, 102])})
    assert r.fills == [] and r.pnl == 0.0


def test_trading_on_flat_prices_loses_exactly_the_costs() -> None:
    s = Script({1: {"SPY": 10.0}, 3: {"SPY": 0.0}})
    r = sim().run(s, {"SPY": daily("SPY", [100.0] * 6)})
    assert len(r.fills) == 2
    assert r.total_fees == pytest.approx(0.02)  # 1 cent CAT on buy day + 1 cent sell day
    assert r.pnl == pytest.approx(-(r.total_fees + r.total_spread_slip))
    assert r.pnl < 0


def test_crypto_flat_prices_lose_exactly_the_costs() -> None:
    s = Script({1: {"BTC/USD": 10.0}, 3: {"BTC/USD": 0.0}}, "BTC/USD")
    r = sim().run(s, {"BTC/USD": daily("BTC/USD", [100.0] * 6,
                                       start=datetime(2024, 1, 1, tzinfo=UTC))})
    assert r.total_fees == pytest.approx(0.0025 * 10 * 2, rel=1e-3)
    assert r.pnl == pytest.approx(-(r.total_fees + r.total_spread_slip))


class Peeker:
    name, symbols = "peeker", ("SPY",)

    def on_bar(self, h: History) -> dict[str, float]:
        h.bar("SPY", h.count("SPY"))  # tomorrow's close: must be refused
        return {}


def test_look_ahead_strategy_is_caught() -> None:
    with pytest.raises(LookAheadError):
        sim().run(Peeker(), {"SPY": daily("SPY", [100, 101, 102])})


def test_history_only_shows_finished_bars() -> None:
    s = Script({})
    sim().run(s, {"SPY": daily("SPY", [1, 2, 3])})
    assert s.seen == [1, 2, 3]


def test_order_fills_at_next_open_and_2x_latency_one_later() -> None:
    opens = [100.0, 110.0, 120.0, 130.0]
    r1 = sim().run(Script({1: {"SPY": 10.0}}), {"SPY": daily("SPY", opens)})
    assert r1.fills[0].ref_price == 110.0
    slow = SimConfig(reject_prob=0.0, max_volume_fraction=1.0, fill_delay_bars=2)
    r2 = sim(slow).run(Script({1: {"SPY": 10.0}}), {"SPY": daily("SPY", opens)})
    assert r2.fills[0].ref_price == 120.0


def test_stock_close_cannot_see_that_days_crypto_close() -> None:
    """Stock day closes 4 PM NY; the crypto day (UTC midnight) closes later, so at the stock
    close only the previous crypto day may be visible."""
    stock = daily("SPY", [1.0, 1.0], start=datetime(2024, 1, 2, 5, tzinfo=UTC))
    btc = daily("BTC/USD", [1.0, 1.0, 1.0], start=datetime(2024, 1, 1, tzinfo=UTC))
    seen: list[tuple[int, int]] = []

    class Watch:
        name, symbols = "watch", ("SPY", "BTC/USD")

        def on_bar(self, h: History) -> dict[str, float]:
            seen.append((h.count("SPY"), h.count("BTC/USD")))
            return {}

    sim().run(Watch(), {"SPY": stock, "BTC/USD": btc})
    # Jan 2 4 PM NY: SPY day 1 done; BTC Jan 1 done (ended Jan 2 00:00 UTC), BTC Jan 2 not yet
    assert (1, 1) in seen


def test_rejections_and_partial_fills() -> None:
    allrej = SimConfig(reject_prob=1.0, max_volume_fraction=1.0)
    r = sim(allrej).run(Script({1: {"SPY": 10.0}}), {"SPY": daily("SPY", [100.0] * 5)})
    assert r.fills == [] and r.rejected >= 1
    thin = SimConfig(reject_prob=0.0, max_volume_fraction=0.01)
    r = sim(thin).run(Script({1: {"SPY": 10.0}}), {"SPY": daily("SPY", [100.0] * 5, volume=5.0)})
    assert r.partial >= 1 and r.fills[0].qty == pytest.approx(0.05)


def test_daily_loss_halt_flattens_and_stops() -> None:
    # $20 position, then a day whose low is 20% down: -$4 > $2.50 limit
    opens = [100.0, 100.0, 100.0, 100.0, 100.0, 100.0]
    lows = [100.0, 100.0, 100.0, 100.0, 80.0, 100.0]
    s = Script({1: {"SPY": 20.0}, 2: {"SPY": 20.0}})
    r = sim().run(s, {"SPY": daily("SPY", opens, lows=lows)})
    assert r.halt is not None and "daily loss" in r.halt
    assert r.fills[-1].ref_price == 80.0  # sold at the worst price of the day
    assert len(s.seen) == 4  # never called after the halt


def test_tbill_interest_on_cash() -> None:
    rates = pl.DataFrame({"date": [date(2023, 12, 1)], "rate_pct": [3.6]})
    r = sim(rates=rates).run(Nothing(), {"SPY": daily("SPY", [1.0] * 11)})
    assert r.interest == pytest.approx(50 * 0.036 * 10 / 360, rel=1e-3)
    assert r.pnl == pytest.approx(r.interest)


def test_same_seed_same_result() -> None:
    cfg = SimConfig(reject_prob=0.5, max_volume_fraction=1.0, seed=7)
    bars = {"SPY": daily("SPY", list(np.linspace(100, 120, 30)))}
    plan = {i: {"SPY": 10.0 if i % 2 else 0.0} for i in range(30)}
    a = sim(cfg).run(Script(plan), bars)
    b = sim(cfg).run(Script(plan), bars)
    assert a.pnl == b.pnl and a.rejected == b.rejected


def test_targets_last_one_bar_and_position_is_visible() -> None:
    held: list[float] = []

    class Once:
        name, symbols = "once", ("SPY",)

        def on_bar(self, h: History) -> dict[str, float]:
            held.append(h.position("SPY"))
            return {"SPY": 10.0} if h.count("SPY") == 1 else {}

    prices = [100.0, 100.0, 150.0, 200.0, 200.0]
    r = sim().run(Once(), {"SPY": daily("SPY", prices)})
    assert len(r.fills) == 2  # one buy, then only the final sell: no trimming as price rises
    assert held[1] == pytest.approx(10.0) and held[3] == pytest.approx(20.0)


def test_stock_fees_charged_the_next_day_not_at_the_end() -> None:
    r = sim().run(Script({1: {"SPY": 10.0}, 3: {"SPY": 0.0}}), {"SPY": daily("SPY", [100.0] * 8)})
    assert r.equity[5] == pytest.approx(r.equity[-1])  # nothing changes once flat and paid
