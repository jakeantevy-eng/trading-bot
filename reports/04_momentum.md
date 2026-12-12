# Experiment 4: momentum vs baselines (SPY 2016-2026, fake money)

| Strategy | Balance | Profit | Profit % | Sharpe | Worst drop | Daily halts | Ended early | Beats T-bills | Edge test |
|---|---|---|---|---|---|---|---|---|---|
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $50 | $+156.10 | +312.2% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $50 | $-8.02 | -16.0% | -0.68 | 16.0% | 0 | 2020-03-12 | no | fail |
| B Cash in T-bills | $50 | $+14.63 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 4 Momentum day (60 min, rise > 0.50%) | $50 | $-7.51 | -15.0% | -1.12 | 15.0% | 0 | 2020-03-20 | no | fail |
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $10,000 | $+31,228.86 | +312.3% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $10,000 | $-196.42 | -2.0% | -0.01 | 11.5% | 0 | no | no | fail |
| B Cash in T-bills | $10,000 | $+2,925.55 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 4 Momentum day (60 min, rise > 0.50%) | $10,000 | $-1,496.37 | -15.0% | -0.66 | 15.0% | 0 | 2025-02-27 | no | fail |

## 4 Momentum day (60 min, rise > 0.50%) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $-7.51 (-15.0%), Sharpe -1.12, worst drop $7.51 (15.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-7.51 (-15.0%), Sharpe -1.35, worst drop $7.51 (15.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 633 round trips, win rate 35%, turnover 52.3x a year
- **Per trade** profit before costs $0.0026 (2.9 ticks) vs cost $0.0144 (16.4 ticks)
- **Costs paid** fees $4.46, spread + slippage $4.68
- **Orders** 2810 sent, 34 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 42.51 vs peak 50.03 on 2020-03-20
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-7.49, slippage +50% $-7.51, latency x2 $-7.51 -> FAIL
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 9 settings tried: 4 Momentum day (15 min, rise > 0.10%): -2.33, 4 Momentum day (15 min, rise > 0.25%): -2.03, 4 Momentum day (15 min, rise > 0.50%): -1.43, 4 Momentum day (30 min, rise > 0.10%): -2.57, 4 Momentum day (30 min, rise > 0.25%): -3.03, 4 Momentum day (30 min, rise > 0.50%): -1.97, 4 Momentum day (60 min, rise > 0.10%): -2.10, 4 Momentum day (60 min, rise > 0.25%): -2.09, 4 Momentum day (60 min, rise > 0.50%): -1.35. Picked the best on train only.

## 4 Momentum day (60 min, rise > 0.50%) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $-1496.37 (-15.0%), Sharpe -0.66, worst drop $1496.37 (15.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-1196.14 (-12.0%), Sharpe -0.64, worst drop $1196.62 (12.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $-300.23 (-3.4%), Sharpe -0.85, worst drop $345.59 (3.9%)
- **Trades** 1799 round trips, win rate 40%, turnover 143.0x a year
- **Per trade** profit before costs $0.7413 (6.1 ticks) vs cost $1.5730 (13.0 ticks)
- **Costs paid** fees $159.06, spread + slippage $2670.85
- **Orders** 14593 sent, 149 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 8504.46 vs peak 10005.46 on 2025-02-27
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-1062.35, slippage +50% $-1497.49, latency x2 $-1500.34 -> FAIL
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 9 settings tried: 4 Momentum day (15 min, rise > 0.10%): -2.32, 4 Momentum day (15 min, rise > 0.25%): -1.91, 4 Momentum day (15 min, rise > 0.50%): -1.13, 4 Momentum day (30 min, rise > 0.10%): -2.45, 4 Momentum day (30 min, rise > 0.25%): -2.09, 4 Momentum day (30 min, rise > 0.50%): -1.21, 4 Momentum day (60 min, rise > 0.10%): -2.01, 4 Momentum day (60 min, rise > 0.25%): -1.34, 4 Momentum day (60 min, rise > 0.50%): -0.64. Picked the best on train only.
