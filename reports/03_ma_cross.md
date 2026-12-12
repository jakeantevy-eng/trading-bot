# Experiment 3: moving-average cross vs baselines (SPY 2016-2026, fake money)

| Strategy | Balance | Profit | Profit % | Sharpe | Worst drop | Daily halts | Ended early | Beats T-bills | Edge test |
|---|---|---|---|---|---|---|---|---|---|
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $50 | $+156.10 | +312.2% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $50 | $-8.02 | -16.0% | -0.68 | 16.0% | 0 | 2020-03-12 | no | fail |
| B Cash in T-bills | $50 | $+14.63 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 3 MA cross day (20/120 min) | $50 | $-6.69 | -13.4% | -1.53 | 14.9% | 0 | 2017-06-23 | no | fail |
| 3 MA cross swing (10/50 days) | $50 | $+2.90 | +5.8% | 0.33 | 2.9% | 0 | no | no | pass |
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $10,000 | $+31,228.86 | +312.3% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $10,000 | $-196.42 | -2.0% | -0.01 | 11.5% | 0 | no | no | fail |
| B Cash in T-bills | $10,000 | $+2,925.55 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 3 MA cross day (20/120 min) | $10,000 | $-1,259.60 | -12.6% | -1.16 | 15.0% | 0 | 2018-03-26 | no | fail |
| 3 MA cross swing (5/100 days) | $10,000 | $+1,012.94 | +10.1% | 0.76 | 2.1% | 0 | no | no | pass |

## 3 MA cross day (20/120 min) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $-6.69 (-13.4%), Sharpe -1.53, worst drop $7.58 (14.9%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-6.69 (-13.4%), Sharpe -1.83, worst drop $7.58 (14.9%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 846 round trips, win rate 25%, turnover 70.4x a year
- **Per trade** profit before costs $0.0038 (3.1 ticks) vs cost $0.0117 (11.0 ticks)
- **Costs paid** fees $3.63, spread + slippage $6.26
- **Orders** 3671 sent, 40 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 43.32 vs peak 50.97 on 2017-06-23
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-6.54, slippage +50% $-6.83, latency x2 $-6.82 -> FAIL
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 9 settings tried: 3 MA cross day (5/30 min): -2.26, 3 MA cross day (5/60 min): -2.29, 3 MA cross day (5/120 min): -1.93, 3 MA cross day (10/30 min): -2.23, 3 MA cross day (10/60 min): -2.42, 3 MA cross day (10/120 min): -1.93, 3 MA cross day (20/30 min): -2.28, 3 MA cross day (20/60 min): -2.28, 3 MA cross day (20/120 min): -1.83. Picked the best on train only.

## 3 MA cross swing (10/50 days) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $+2.90 (+5.8%), Sharpe 0.33, worst drop $1.56 (2.9%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+3.75 (+7.5%), Sharpe 0.57, worst drop $1.05 (2.1%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $-0.85 (-1.6%), Sharpe -0.34, worst drop $1.56 (2.9%)
- **Trades** 32 round trips, win rate 56%, turnover 2.2x a year
- **Per trade** profit before costs $0.1433 (207.9 ticks) vs cost $0.0526 (102.8 ticks)
- **Costs paid** fees $1.45, spread + slippage $0.23
- **Orders** 146 sent, 1 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 33%
- **Sensitivity (whole-period profit)** slippage -50% $+2.96, slippage +50% $+2.84, latency x2 $+1.20 -> PASS
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** PASS

Train Sharpe of all 9 settings tried: 3 MA cross swing (5/30 days): 0.04, 3 MA cross swing (5/50 days): -0.01, 3 MA cross swing (5/100 days): 0.55, 3 MA cross swing (10/30 days): 0.44, 3 MA cross swing (10/50 days): 0.57, 3 MA cross swing (10/100 days): 0.19, 3 MA cross swing (20/30 days): 0.29, 3 MA cross swing (20/50 days): 0.17, 3 MA cross swing (20/100 days): -0.07. Picked the best on train only.

## 3 MA cross day (20/120 min) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $-1259.60 (-12.6%), Sharpe -1.16, worst drop $1539.09 (15.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-1259.60 (-12.6%), Sharpe -1.39, worst drop $1539.09 (15.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 1245 round trips, win rate 29%, turnover 102.6x a year
- **Per trade** profit before costs $0.5644 (2.3 ticks) vs cost $1.5761 (7.9 ticks)
- **Costs paid** fees $110.77, spread + slippage $1851.53
- **Orders** 8575 sent, 97 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 8741.23 vs peak 10286.40 on 2018-03-26
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-1203.97, slippage +50% $-1303.66, latency x2 $-1305.18 -> FAIL
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 9 settings tried: 3 MA cross day (5/30 min): -2.23, 3 MA cross day (5/60 min): -2.23, 3 MA cross day (5/120 min): -1.88, 3 MA cross day (10/30 min): -2.22, 3 MA cross day (10/60 min): -2.22, 3 MA cross day (10/120 min): -1.88, 3 MA cross day (20/30 min): -2.29, 3 MA cross day (20/60 min): -2.15, 3 MA cross day (20/120 min): -1.39. Picked the best on train only.

## 3 MA cross swing (5/100 days) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $+1012.94 (+10.1%), Sharpe 0.76, worst drop $224.33 (2.1%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+774.19 (+7.7%), Sharpe 0.77, worst drop $224.33 (2.1%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+238.74 (+2.2%), Sharpe 0.77, worst drop $106.95 (1.0%)
- **Trades** 20 round trips, win rate 75%, turnover 1.4x a year
- **Per trade** profit before costs $52.2837 (464.8 ticks) vs cost $1.6367 (14.7 ticks)
- **Costs paid** fees $2.76, spread + slippage $29.97
- **Orders** 117 sent, 1 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 85%
- **Sensitivity (whole-period profit)** slippage -50% $+1021.04, slippage +50% $+1004.84, latency x2 $+768.12 -> PASS
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** PASS

Train Sharpe of all 9 settings tried: 3 MA cross swing (5/30 days): 0.23, 3 MA cross swing (5/50 days): 0.17, 3 MA cross swing (5/100 days): 0.77, 3 MA cross swing (10/30 days): 0.60, 3 MA cross swing (10/50 days): 0.68, 3 MA cross swing (10/100 days): 0.25, 3 MA cross swing (20/30 days): 0.45, 3 MA cross swing (20/50 days): 0.29, 3 MA cross swing (20/100 days): 0.03. Picked the best on train only.
