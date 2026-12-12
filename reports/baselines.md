# Baselines (SPY daily bars, $50 fake account, all risk limits on)

## 1 Buy and hold SPY

- **Whole period** 2016-01-04 to 2026-12-11: profit $+9.26 (+18.5%), Sharpe 0.39, worst drop $6.97 (10.5%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+9.26 (+18.5%), Sharpe 0.47, worst drop $6.97 (10.5%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 1 round trips, win rate 100%, turnover 0.1x a year
- **Per trade** profit before costs $9.3037 (7893.5 ticks) vs cost $0.0391 (33.2 ticks)
- **Costs paid** fees $0.03, spread + slippage $0.01
- **Orders** 2 sent, 0 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halted** daily loss limit: down 2.57 today on 2020-03-09
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 90%
- **Sensitivity (whole-period profit)** slippage -50% $+9.27, slippage +50% $+9.26, latency x2 $+9.71 -> PASS
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** PASS

## 2 Coin flip SPY (seed 0)

- **Whole period** 2016-01-04 to 2026-12-11: profit $-7.65 (-15.3%), Sharpe -0.66, worst drop $7.65 (15.3%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-7.65 (-15.3%), Sharpe -0.79, worst drop $7.65 (15.3%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 118 round trips, win rate 38%, turnover 14.5x a year
- **Per trade** profit before costs $0.0086 (11.9 ticks) vs cost $0.0734 (100.1 ticks)
- **Costs paid** fees $7.37, spread + slippage $1.29
- **Orders** 749 sent, 12 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halted** max drawdown: 42.36 vs peak 50.00 on 2020-03-05
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 1%
- **Sensitivity (whole-period profit)** slippage -50% $-7.53, slippage +50% $-7.55, latency x2 $+5.95 -> FAIL
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Luck check: the same coin flip with 100 different seeds made profits from $-8.71 to $+2.20 (middle $-6.87).

## B Cash in T-bills

- **Whole period** 2016-01-04 to 2026-12-11: profit $+14.63 (+29.3%), Sharpe 14.21, worst drop $0.00 (0.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+5.84 (+11.7%), Sharpe 11.79, worst drop $0.00 (0.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+8.79 (+15.7%), Sharpe 25.42, worst drop $0.00 (0.0%)
- **Trades** 0 round trips, win rate 0%, turnover 0.0x a year
- **Per trade** profit before costs $0.0000 (0.0 ticks) vs cost $0.0000 (0.0 ticks)
- **Costs paid** fees $0.00, spread + slippage $0.00; T-bill interest earned $14.63
- **Orders** 0 sent, 0 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halted** no
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 100%
- **Edge test (profit per trade >= 2x cost)** n/a (no trades)

Never trades, so the trade and edge lines don't apply.
