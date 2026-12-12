# Experiment 3: moving-average cross vs baselines (SPY 2016-2026, fake money)

| Strategy | Balance | Profit | Profit % | Sharpe | Worst drop | Daily halts | Ended early | Beats T-bills | Edge test |
|---|---|---|---|---|---|---|---|---|---|
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $50 | $+156.10 | +312.2% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $50 | $-8.02 | -16.0% | -0.68 | 16.0% | 0 | 2020-03-12 | no | fail |
| B Cash in T-bills | $50 | $+14.63 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 3 MA cross day (20/120 min) | $50 | $-6.75 | -13.5% | -1.55 | 14.9% | 0 | 2017-07-12 | no | fail |
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $10,000 | $+31,228.86 | +312.3% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $10,000 | $-196.42 | -2.0% | -0.01 | 11.5% | 0 | no | no | fail |
| B Cash in T-bills | $10,000 | $+2,925.55 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 3 MA cross day (20/120 min) | $10,000 | $-1,260.42 | -12.6% | -1.10 | 15.0% | 0 | 2018-05-22 | no | fail |

## 3 MA cross day (20/120 min) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $-6.75 (-13.5%), Sharpe -1.55, worst drop $7.57 (14.9%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-6.75 (-13.5%), Sharpe -1.85, worst drop $7.57 (14.9%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 855 round trips, win rate 25%, turnover 71.3x a year
- **Per trade** profit before costs $0.0039 (3.2 ticks) vs cost $0.0118 (11.1 ticks)
- **Costs paid** fees $3.73, spread + slippage $6.33
- **Orders** 3716 sent, 40 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 43.27 vs peak 50.91 on 2017-07-12
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-6.58, slippage +50% $-6.90, latency x2 $-6.98 -> FAIL
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 9 settings tried: 3 MA cross day (5/30 min): -2.23, 3 MA cross day (5/60 min): -2.31, 3 MA cross day (5/120 min): -1.94, 3 MA cross day (10/30 min): -2.22, 3 MA cross day (10/60 min): -2.40, 3 MA cross day (10/120 min): -1.93, 3 MA cross day (20/30 min): -2.28, 3 MA cross day (20/60 min): -2.19, 3 MA cross day (20/120 min): -1.85. Picked the best on train only.

## 3 MA cross day (20/120 min) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $-1260.42 (-12.6%), Sharpe -1.10, worst drop $1536.57 (15.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-1260.42 (-12.6%), Sharpe -1.32, worst drop $1536.57 (15.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 1321 round trips, win rate 30%, turnover 109.0x a year
- **Per trade** profit before costs $0.6235 (2.7 ticks) vs cost $1.5776 (8.0 ticks)
- **Costs paid** fees $117.65, spread + slippage $1966.41
- **Orders** 9180 sent, 100 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 8740.58 vs peak 10283.06 on 2018-05-22
- **Settings tried** 9; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-1210.22, slippage +50% $-1305.84, latency x2 $-1306.47 -> FAIL
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 9 settings tried: 3 MA cross day (5/30 min): -2.21, 3 MA cross day (5/60 min): -2.24, 3 MA cross day (5/120 min): -1.90, 3 MA cross day (10/30 min): -2.24, 3 MA cross day (10/60 min): -2.21, 3 MA cross day (10/120 min): -1.88, 3 MA cross day (20/30 min): -2.30, 3 MA cross day (20/60 min): -2.14, 3 MA cross day (20/120 min): -1.32. Picked the best on train only.
