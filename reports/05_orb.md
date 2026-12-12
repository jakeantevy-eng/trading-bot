# Experiment 5: opening-range breakout vs baselines (SPY 2016-2026, fake money)

| Strategy | Balance | Profit | Profit % | Sharpe | Worst drop | Daily halts | Ended early | Beats T-bills | Edge test |
|---|---|---|---|---|---|---|---|---|---|
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $50 | $+156.10 | +312.2% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $50 | $-8.02 | -16.0% | -0.68 | 16.0% | 0 | 2020-03-12 | no | fail |
| B Cash in T-bills | $50 | $+14.63 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 5 ORB day (30 min range, stop at range mid) | $50 | $-7.39 | -14.8% | -1.18 | 14.9% | 0 | 2019-08-28 | no | fail |
| 1 Buy and hold SPY (benchmark: 100% in, no limits) | $10,000 | $+31,228.86 | +312.3% | 0.83 | 18.8% | 0 | no | yes | pass |
| 2 Coin flip SPY (seed 0) | $10,000 | $-196.42 | -2.0% | -0.01 | 11.5% | 0 | no | no | fail |
| B Cash in T-bills | $10,000 | $+2,925.55 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 5 ORB day (15 min range, stop at range mid) | $10,000 | $-1,469.89 | -14.7% | -0.58 | 15.0% | 0 | 2024-09-05 | no | fail |

## 5 ORB day (30 min range, stop at range mid) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $-7.39 (-14.8%), Sharpe -1.18, worst drop $7.49 (14.9%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-7.39 (-14.8%), Sharpe -1.42, worst drop $7.49 (14.9%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 654 round trips, win rate 31%, turnover 54.4x a year
- **Per trade** profit before costs $0.0061 (6.2 ticks) vs cost $0.0174 (19.1 ticks)
- **Costs paid** fees $6.54, spread + slippage $4.84
- **Orders** 2884 sent, 35 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 42.63 vs peak 50.15 on 2019-08-28
- **Settings tried** 6; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-7.34, slippage +50% $-7.41, latency x2 $-7.43 -> FAIL
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 6 settings tried: 5 ORB day (5 min range, stop at range low): -1.60, 5 ORB day (5 min range, stop at range mid): -2.49, 5 ORB day (15 min range, stop at range low): -1.49, 5 ORB day (15 min range, stop at range mid): -1.80, 5 ORB day (30 min range, stop at range low): -1.44, 5 ORB day (30 min range, stop at range mid): -1.42. Picked the best on train only.

## 5 ORB day (15 min range, stop at range mid) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $-1469.89 (-14.7%), Sharpe -0.58, worst drop $1500.20 (15.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-1194.09 (-11.9%), Sharpe -0.57, worst drop $1246.14 (12.4%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $-275.80 (-3.1%), Sharpe -0.88, worst drop $339.53 (3.8%)
- **Trades** 1699 round trips, win rate 31%, turnover 137.2x a year
- **Per trade** profit before costs $0.7049 (5.5 ticks) vs cost $1.5701 (12.4 ticks)
- **Costs paid** fees $152.75, spread + slippage $2514.84
- **Orders** 12294 sent, 127 refused at random, 8 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 8530.94 vs peak 10038.32 on 2024-09-05
- **Settings tried** 6; deflated Sharpe (chance it's real, not luck) 0%
- **Sensitivity (whole-period profit)** slippage -50% $-880.21, slippage +50% $-1490.71, latency x2 $-1491.18 -> FAIL
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Train Sharpe of all 6 settings tried: 5 ORB day (5 min range, stop at range low): -1.06, 5 ORB day (5 min range, stop at range mid): -1.29, 5 ORB day (15 min range, stop at range low): -0.65, 5 ORB day (15 min range, stop at range mid): -0.57, 5 ORB day (30 min range, stop at range low): -0.95, 5 ORB day (30 min range, stop at range mid): -0.60. Picked the best on train only.
