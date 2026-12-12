"""The report card every strategy gets (same one for all). Fake money only.

Sharpe: annualized, after all costs, from daily account values (no risk-free rate taken
off; compare with Baseline B for that). Deflated Sharpe: the chance the true Sharpe is
above zero after allowing for how many parameter combinations were tried.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np
import numpy.typing as npt
import polars as pl

from trading_bot.backtest.simulator import Fill, SimResult

TRAIN_FRACTION = 0.7  # walk-forward: first 70% of time = train, last 30% = test (never shuffled)
EULER = 0.5772156649


@dataclass
class Trade:
    symbol: str
    gross: float      # profit at the bars' own prices, before any cost
    cost: float       # spread + slippage + fees
    peak_qty: float

    @property
    def net(self) -> float:
        return self.gross - self.cost


def round_trips(fills: list[Fill]) -> list[Trade]:
    """A trade starts when a symbol's position leaves zero and ends when it is back at zero."""
    out: list[Trade] = []
    open_: dict[str, Trade] = {}
    pos: dict[str, float] = {}
    for f in fills:
        t = open_.setdefault(f.symbol, Trade(f.symbol, 0.0, 0.0, 0.0))
        t.gross -= f.qty * f.ref_price
        t.cost += f.spread_slip_cost + f.fee
        pos[f.symbol] = pos.get(f.symbol, 0.0) + f.qty
        t.peak_qty = max(t.peak_qty, abs(pos[f.symbol]))
        if abs(pos[f.symbol]) < 1e-12:
            out.append(open_.pop(f.symbol))
            pos[f.symbol] = 0.0
    return out


def daily_equity(r: SimResult) -> pl.DataFrame:
    df = pl.DataFrame({"ns": r.equity_ns, "eq": r.equity})
    df = df.with_columns(
        pl.from_epoch("ns", time_unit="ns").dt.replace_time_zone("UTC")
        .dt.convert_time_zone("America/New_York").dt.date().alias("day"))
    return df.group_by("day", maintain_order=True).agg(pl.col("eq").last(), pl.col("ns").last())


def sharpe(rets: npt.NDArray[np.float64], per_year: float) -> float:
    if len(rets) < 2 or rets.std(ddof=1) == 0:
        return 0.0
    return float(rets.mean() / rets.std(ddof=1) * math.sqrt(per_year))


def max_drawdown(eq: npt.NDArray[np.float64]) -> tuple[float, float]:
    """(dollars, fraction) worst fall from a previous high."""
    if len(eq) == 0:
        return 0.0, 0.0
    peak = np.maximum.accumulate(eq)
    dd = peak - eq
    i = int(dd.argmax())
    return float(dd[i]), float(dd[i] / peak[i]) if peak[i] else 0.0


def deflated_sharpe(rets: npt.NDArray[np.float64], n_trials: int) -> float:
    """Probability (0-1) the true Sharpe beats what luck alone gives the best of n_trials."""
    t = len(rets)
    if t < 3 or rets.std(ddof=1) == 0:
        return 0.0
    sr = float(rets.mean() / rets.std(ddof=1))
    z = (rets - rets.mean()) / rets.std(ddof=1)
    skew, kurt = float((z**3).mean()), float((z**4).mean())
    nd = NormalDist()
    sr0 = 0.0
    if n_trials > 1:
        sd = math.sqrt((1 + 0.5 * sr * sr) / t)
        sr0 = sd * ((1 - EULER) * nd.inv_cdf(1 - 1 / n_trials)
                    + EULER * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    denom = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr * sr))
    return nd.cdf((sr - sr0) * math.sqrt(t - 1) / denom)


@dataclass
class Period:
    start: str
    end: str
    pnl: float
    ret: float
    sharpe: float
    max_dd: float
    max_dd_frac: float


def period_stats(d: pl.DataFrame, start_eq: float, per_year: float) -> Period:
    eq = np.concatenate([[start_eq], d["eq"].to_numpy()])
    rets = eq[1:] / eq[:-1] - 1
    dd, ddf = max_drawdown(eq)
    return Period(str(d["day"][0]), str(d["day"][-1]), float(eq[-1] - start_eq),
                  float(eq[-1] / start_eq - 1), sharpe(rets, per_year), dd, ddf)


@dataclass
class Card:
    name: str
    full: Period
    train: Period
    test: Period
    years: float
    per_year: float
    trades: int
    win_rate: float
    avg_gross: float
    avg_cost: float
    avg_gross_ticks: float
    avg_cost_ticks: float
    turnover: float
    fees: float
    spread_slip: float
    interest: float
    orders: int
    rejected: int
    partial: int
    vetoes: int
    halt: str | None
    halt_day: str | None
    daily_halts: int
    n_trials: int
    deflated: float
    sens: dict[str, float]
    tbill_pnl: float | None

    @property
    def edge_ok(self) -> bool:
        return self.trades > 0 and self.avg_gross >= 2 * self.avg_cost

    @property
    def sens_ok(self) -> bool:
        return all(v > 0 for k, v in self.sens.items() if k in ("slippage +50%", "latency x2"))


def card(r: SimResult, tick: float, n_trials: int = 1,
         sens: dict[str, SimResult] | None = None, tbill: SimResult | None = None) -> Card:
    d = daily_equity(r)
    start = r.config.start_cash
    years = max((int(d["ns"][-1]) - int(r.equity_ns[0])) / 1e9 / 86400 / 365.25, 1 / 365)
    per_year = d.height / years
    cut = int(d.height * TRAIN_FRACTION)
    train, test = d[:cut], d[cut:]
    trades = round_trips(r.fills)
    traded = sum(abs(f.qty * f.price) for f in r.fills)
    mean_eq = float(d["eq"].to_numpy().mean()) if d.height else start
    rets = np.diff(np.concatenate([[start], d["eq"].to_numpy()])) / np.concatenate(
        [[start], d["eq"].to_numpy()[:-1]])
    tb = None
    if tbill is not None:
        tb = float(np.interp(d["ns"][-1], tbill.equity_ns, tbill.equity) - tbill.config.start_cash)
    return Card(
        name=r.name, full=period_stats(d, start, per_year),
        train=period_stats(train, start, per_year),
        test=period_stats(test, float(train["eq"][-1]), per_year),
        years=years, per_year=per_year, trades=len(trades),
        win_rate=(sum(t.net > 0 for t in trades) / len(trades)) if trades else 0.0,
        avg_gross=float(np.mean([t.gross for t in trades])) if trades else 0.0,
        avg_cost=float(np.mean([t.cost for t in trades])) if trades else 0.0,
        avg_gross_ticks=float(np.mean([t.gross / (t.peak_qty * tick) for t in trades]))
        if trades else 0.0,
        avg_cost_ticks=float(np.mean([t.cost / (t.peak_qty * tick) for t in trades]))
        if trades else 0.0,
        turnover=traded / mean_eq / years,
        fees=r.total_fees, spread_slip=r.total_spread_slip, interest=r.interest,
        orders=r.orders, rejected=r.rejected, partial=r.partial, vetoes=len(r.vetoes),
        halt=r.halt,
        halt_day=str(pl.from_epoch(pl.Series([r.halt_ns]), time_unit="ns")[0].date())
        if r.halt_ns else None,
        daily_halts=sum("daily loss" in why for _, why in r.halt_log),
        n_trials=n_trials, deflated=deflated_sharpe(rets, n_trials),
        sens={k: v.pnl for k, v in (sens or {}).items()}, tbill_pnl=tb,
    )


def table(rows: list[tuple[str, float, Card]]) -> str:
    """One line per (strategy, balance): the quick comparison."""
    out = [("| Strategy | Balance | Profit | Profit % | Sharpe | Worst drop | Daily halts | "
            "Ended early | Beats T-bills | Edge test |"),
           "|---|---|---|---|---|---|---|---|---|---|"]
    for name, bal, c in rows:
        beats = "-" if c.tbill_pnl is None else ("yes" if c.full.pnl > c.tbill_pnl else "no")
        edge = "n/a" if c.orders == 0 else ("pass" if c.edge_ok else "fail")
        out.append(f"| {name} | ${bal:,.0f} | ${c.full.pnl:+,.2f} | {c.full.ret:+.1%} | "
                   f"{c.full.sharpe:.2f} | {c.full.max_dd_frac:.1%} | {c.daily_halts} | "
                   f"{c.halt_day or 'no'} | {beats} | {edge} |")
    return "\n".join(out) + "\n"


def render(c: Card, note: str = "") -> str:
    def p(x: Period) -> str:
        return (f"{x.start} to {x.end}: profit ${x.pnl:+.2f} ({x.ret:+.1%}), Sharpe {x.sharpe:.2f}, "
                f"worst drop ${x.max_dd:.2f} ({x.max_dd_frac:.1%})")
    lines = [
        f"## {c.name}",
        "",
        f"- **Whole period** {p(c.full)} ({c.years:.1f} years)",
        f"- **Train (first 70%)** {p(c.train)}",
        f"- **Test (last 30%)** {p(c.test)}",
        (f"- **Trades** {c.trades} round trips, win rate {c.win_rate:.0%}, "
        f"turnover {c.turnover:.1f}x a year"),
        (f"- **Per trade** profit before costs ${c.avg_gross:.4f} ({c.avg_gross_ticks:.1f} ticks) "
        f"vs cost ${c.avg_cost:.4f} ({c.avg_cost_ticks:.1f} ticks)"),
        f"- **Costs paid** fees ${c.fees:.2f}, spread + slippage ${c.spread_slip:.2f}"
        + (f"; T-bill interest earned ${c.interest:.2f}" if c.interest else ""),
        (f"- **Orders** {c.orders} sent, {c.rejected} refused at random, {c.partial} part-filled, "
        f"{c.vetoes} blocked by risk rules"),
        f"- **Halts** {c.daily_halts} daily-loss halts (each restarted the next trading day); "
        + (f"ended for good by {c.halt} on {c.halt_day}" if c.halt else "never ended early"),
        (f"- **Settings tried** {c.n_trials}; deflated Sharpe (chance it's real, not luck) "
        f"{c.deflated:.0%}"),
    ]
    if c.sens:
        s = ", ".join(f"{k} ${v:+.2f}" for k, v in c.sens.items())
        lines.append(f"- **Sensitivity (whole-period profit)** {s} -> "
                     f"{'PASS' if c.sens_ok else 'FAIL'}")
    if c.tbill_pnl is not None:
        beat = c.full.pnl > c.tbill_pnl
        lines.append(f"- **vs Baseline B (T-bills) same period** ${c.tbill_pnl:+.2f} -> "
                     f"{'beats it' if beat else 'does NOT beat it'}")
    edge = ("n/a (no trades)" if c.trades == 0 and c.orders == 0
            else "PASS" if c.edge_ok else "FAIL")
    lines.append(f"- **Edge test (profit per trade >= 2x cost)** {edge}")
    if note:
        lines += ["", note]
    return "\n".join(lines) + "\n"
