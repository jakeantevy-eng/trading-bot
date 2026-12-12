# Experiment 4: momentum vs baselines (SPY 2016-2026, fake money)

| Strategy | Balance | Profit | Profit % | Sharpe | Worst drop | Daily halts | Ended early | Beats T-bills | Edge test |
|---|---|---|---|---|---|---|---|---|---|
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $50 | $+156.10 | +312.2% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $50 | $-8.02 | -16.0% | -0.68 | 16.0% | 0 | 2020-03-12 | no | fail |
| B Cash in T-bills | $50 | $+14.63 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 4 Momentum day (60 min, rise > 0.50%) | $50 | $-7.49 | -15.0% | -0.96 | 15.0% | 0 | 2020-06-24 | no | fail |
| 4 Momentum swing (20 days, rise > 1.00%) | $50 | $+7.00 | +14.0% | 0.49 | 3.9% | 0 | no | no | pass |
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $10,000 | $+31,228.86 | +312.3% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $10,000 | $-196.42 | -2.0% | -0.01 | 11.5% | 0 | no | no | fail |
| B Cash in T-bills | $10,000 | $+2,925.55 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 4 Momentum day (60 min, rise > 0.50%) | $10,000 | $-1,497.19 | -15.0% | -0.63 | 15.0% | 0 | 2025-04-07 | no | fail |
| 4 Momentum swing (20 days, rise > 1.00%) | $10,000 | $+2,315.97 | +23.2% | 0.81 | 3.4% | 0 | no | no | pass |

## 4 Momentum day (60 min, rise > 0.50%) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $-7.49 (-15.0%), Sharpe -0.96, worst drop $7.49 (15.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-7.49 (-15.0%), Sharpe -1.15, worst drop $7.49 (15.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 769 round trips, win rate 36%, turnover 63.5x a year
- **Per trade** profit before costs $0.0043 (4.7 ticks) vs cost $0.0140 (16.3 ticks)
- **Costs paid** fees $5.11, spread + slippage $5.69
- **Orders** 3413 sent, 39 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 42.52 vs peak 50.03 on 2020-06-24
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-7.49, slippage +50% $-7.50, latency x2 $-7.52 -> FAIL
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 9 settings tried: 4 Momentum day (15 min, rise > 0.10%): -2.31, 4 Momentum day (15 min, rise > 0.25%): -2.03, 4 Momentum day (15 min, rise > 0.50%): -1.39, 4 Momentum day (30 min, rise > 0.10%): -2.53, 4 Momentum day (30 min, rise > 0.25%): -3.05, 4 Momentum day (30 min, rise > 0.50%): -1.93, 4 Momentum day (60 min, rise > 0.10%): -2.14, 4 Momentum day (60 min, rise > 0.25%): -2.12, 4 Momentum day (60 min, rise > 0.50%): -1.15. Picked the best on train only.

## 4 Momentum swing (20 days, rise > 1.00%) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $+7.00 (+14.0%), Sharpe 0.49, worst drop $2.26 (3.9%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+7.41 (+14.8%), Sharpe 0.70, worst drop $2.05 (3.6%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $-0.41 (-0.7%), Sharpe -0.09, worst drop $2.26 (3.9%)
- **Trades** 98 round trips, win rate 50%, turnover 6.4x a year
- **Per trade** profit before costs $0.1229 (170.9 ticks) vs cost $0.0515 (105.3 ticks)
- **Costs paid** fees $4.34, spread + slippage $0.71
- **Orders** 440 sent, 6 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 54%
- **Sensitivity (whole-period profit)** slippage -50% $+7.19, slippage +50% $+6.80, latency x2 $+6.79 -> PASS
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** PASS

Train Sharpe of all 9 settings tried: 4 Momentum swing (5 days, rise > 1.00%): -0.07, 4 Momentum swing (5 days, rise > 2.00%): 0.07, 4 Momentum swing (5 days, rise > 4.00%): -0.04, 4 Momentum swing (10 days, rise > 1.00%): 0.37, 4 Momentum swing (10 days, rise > 2.00%): 0.31, 4 Momentum swing (10 days, rise > 4.00%): 0.07, 4 Momentum swing (20 days, rise > 1.00%): 0.70, 4 Momentum swing (20 days, rise > 2.00%): 0.62, 4 Momentum swing (20 days, rise > 4.00%): 0.50. Picked the best on train only.

## 4 Momentum day (60 min, rise > 0.50%) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $-1497.19 (-15.0%), Sharpe -0.63, worst drop $1497.19 (15.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-1008.39 (-10.1%), Sharpe -0.53, worst drop $1008.87 (10.1%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $-488.80 (-5.4%), Sharpe -1.03, worst drop $538.92 (6.0%)
- **Trades** 1865 round trips, win rate 41%, turnover 146.5x a year
- **Per trade** profit before costs $0.7697 (5.7 ticks) vs cost $1.5725 (13.2 ticks)
- **Costs paid** fees $164.69, spread + slippage $2768.00
- **Orders** 15071 sent, 155 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 8503.26 vs peak 10005.46 on 2025-04-07
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-824.44, slippage +50% $-1496.80, latency x2 $-1530.53 -> FAIL
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 9 settings tried: 4 Momentum day (15 min, rise > 0.10%): -2.30, 4 Momentum day (15 min, rise > 0.25%): -1.92, 4 Momentum day (15 min, rise > 0.50%): -1.14, 4 Momentum day (30 min, rise > 0.10%): -2.46, 4 Momentum day (30 min, rise > 0.25%): -2.09, 4 Momentum day (30 min, rise > 0.50%): -0.98, 4 Momentum day (60 min, rise > 0.10%): -2.01, 4 Momentum day (60 min, rise > 0.25%): -1.33, 4 Momentum day (60 min, rise > 0.50%): -0.53. Picked the best on train only.

## 4 Momentum swing (20 days, rise > 1.00%) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $+2315.97 (+23.2%), Sharpe 0.81, worst drop $405.15 (3.4%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+2168.16 (+21.7%), Sharpe 1.02, worst drop $405.15 (3.4%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+147.81 (+1.2%), Sharpe 0.20, worst drop $394.97 (3.2%)
- **Trades** 97 round trips, win rate 55%, turnover 6.2x a year
- **Per trade** profit before costs $25.4831 (175.9 ticks) vs cost $1.6071 (16.5 ticks)
- **Costs paid** fees $12.98, spread + slippage $142.91
- **Orders** 541 sent, 8 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 87%
- **Sensitivity (whole-period profit)** slippage -50% $+2354.64, slippage +50% $+2277.29, latency x2 $+2078.76 -> PASS
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** PASS

Train Sharpe of all 9 settings tried: 4 Momentum swing (5 days, rise > 1.00%): 0.39, 4 Momentum swing (5 days, rise > 2.00%): 0.44, 4 Momentum swing (5 days, rise > 4.00%): 0.08, 4 Momentum swing (10 days, rise > 1.00%): 0.66, 4 Momentum swing (10 days, rise > 2.00%): 0.61, 4 Momentum swing (10 days, rise > 4.00%): 0.25, 4 Momentum swing (20 days, rise > 1.00%): 1.02, 4 Momentum swing (20 days, rise > 2.00%): 0.86, 4 Momentum swing (20 days, rise > 4.00%): 0.75. Picked the best on train only.
