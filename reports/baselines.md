# Baselines: SPY daily bars 2016-2026, fake money, risk limits scaled to balance

| Strategy | Balance | Profit | Profit % | Sharpe | Worst drop | Daily halts | Ended early | Beats T-bills | Edge test |
|---|---|---|---|---|---|---|---|---|---|
| 1 Buy and hold SPY (benchmark, no loss limits) | $50 | $+63.08 | +126.2% | 0.79 | 13.2% | 0 | no | yes | pass |
| 1 Buy and hold SPY (with limits) | $50 | $+6.26 | +12.5% | 0.26 | 15.1% | 1 | 2020-03-18 | no | pass |
| 2 Coin flip SPY (seed 0) | $50 | $-7.65 | -15.3% | -0.66 | 15.3% | 0 | 2020-03-05 | no | fail |
| B Cash in T-bills | $50 | $+14.63 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |
| 1 Buy and hold SPY (benchmark, no loss limits) | $10,000 | $+13,146.83 | +131.5% | 0.79 | 13.4% | 0 | no | yes | pass |
| 1 Buy and hold SPY (with limits) | $10,000 | $+1,371.02 | +13.7% | 0.28 | 15.1% | 2 | 2020-03-19 | no | pass |
| 2 Coin flip SPY (seed 0) | $10,000 | $+306.31 | +3.1% | 0.08 | 8.1% | 0 | no | no | fail |
| B Cash in T-bills | $10,000 | $+2,925.55 | +29.3% | 14.21 | 0.0% | 0 | no | - | n/a |

## 1 Buy and hold SPY (benchmark, no loss limits) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $+63.08 (+126.2%), Sharpe 0.79, worst drop $13.29 (13.2%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+30.13 (+60.3%), Sharpe 0.69, worst drop $12.95 (15.6%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+32.95 (+41.1%), Sharpe 1.02, worst drop $13.29 (13.2%)
- **Trades** 1 round trips, win rate 100%, turnover 0.1x a year
- **Per trade** profit before costs $63.1293 (53560.5 ticks) vs cost $0.0491 (41.6 ticks)
- **Costs paid** fees $0.03, spread + slippage $0.02
- **Orders** 2 sent, 0 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 100%
- **Sensitivity (whole-period profit)** slippage -50% $+63.09, slippage +50% $+63.08, latency x2 $+64.31 -> PASS
- **vs Baseline B (T-bills) same period** $+14.63 -> beats it
- **Edge test (profit per trade >= 2x cost)** PASS

## 1 Buy and hold SPY (with limits) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $+6.26 (+12.5%), Sharpe 0.26, worst drop $9.97 (15.1%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+6.26 (+12.5%), Sharpe 0.31, worst drop $9.97 (15.1%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 2 round trips, win rate 50%, turnover 0.1x a year
- **Per trade** profit before costs $3.1670 (2139.1 ticks) vs cost $0.0380 (39.0 ticks)
- **Costs paid** fees $0.06, spread + slippage $0.02
- **Orders** 4 sent, 0 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 1 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 56.27 vs peak 66.23 on 2020-03-18
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 80%
- **Sensitivity (whole-period profit)** slippage -50% $+6.26, slippage +50% $+6.25, latency x2 $+41.46 -> PASS
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** PASS

## 2 Coin flip SPY (seed 0) — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $-7.65 (-15.3%), Sharpe -0.66, worst drop $7.65 (15.3%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $-7.65 (-15.3%), Sharpe -0.79, worst drop $7.65 (15.3%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 118 round trips, win rate 38%, turnover 14.5x a year
- **Per trade** profit before costs $0.0086 (11.9 ticks) vs cost $0.0734 (100.1 ticks)
- **Costs paid** fees $7.37, spread + slippage $1.29
- **Orders** 749 sent, 12 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 42.36 vs peak 50.00 on 2020-03-05
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 1%
- **Sensitivity (whole-period profit)** slippage -50% $-7.53, slippage +50% $-7.55, latency x2 $+5.95 -> FAIL
- **vs Baseline B (T-bills) same period** $+14.63 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Luck check: the same coin flip with 100 different seeds made $-8.71 to $+2.43 (middle $-6.90).

## B Cash in T-bills — $50

- **Whole period** 2016-01-04 to 2026-12-11: profit $+14.63 (+29.3%), Sharpe 14.21, worst drop $0.00 (0.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+5.84 (+11.7%), Sharpe 11.79, worst drop $0.00 (0.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+8.79 (+15.7%), Sharpe 25.42, worst drop $0.00 (0.0%)
- **Trades** 0 round trips, win rate 0%, turnover 0.0x a year
- **Per trade** profit before costs $0.0000 (0.0 ticks) vs cost $0.0000 (0.0 ticks)
- **Costs paid** fees $0.00, spread + slippage $0.00; T-bill interest earned $14.63
- **Orders** 0 sent, 0 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 100%
- **Edge test (profit per trade >= 2x cost)** n/a (no trades)

Never trades. Its Sharpe is meaningless: cash never goes down.

## 1 Buy and hold SPY (benchmark, no loss limits) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $+13146.83 (+131.5%), Sharpe 0.79, worst drop $2767.05 (13.4%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+6282.22 (+62.8%), Sharpe 0.69, worst drop $2695.87 (16.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+6864.60 (+42.2%), Sharpe 1.02, worst drop $2767.05 (13.4%)
- **Trades** 1 round trips, win rate 100%, turnover 0.1x a year
- **Per trade** profit before costs $13151.2195 (53578.2 ticks) vs cost $4.3924 (17.9 ticks)
- **Costs paid** fees $0.42, spread + slippage $3.97
- **Orders** 5 sent, 0 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 100%
- **Sensitivity (whole-period profit)** slippage -50% $+13147.90, slippage +50% $+13145.75, latency x2 $+13206.24 -> PASS
- **vs Baseline B (T-bills) same period** $+2925.55 -> beats it
- **Edge test (profit per trade >= 2x cost)** PASS

## 1 Buy and hold SPY (with limits) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $+1371.02 (+13.7%), Sharpe 0.28, worst drop $2017.74 (15.1%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+1371.02 (+13.7%), Sharpe 0.33, worst drop $2017.74 (15.1%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+0.00 (+0.0%), Sharpe 0.00, worst drop $0.00 (0.0%)
- **Trades** 3 round trips, win rate 33%, turnover 0.2x a year
- **Per trade** profit before costs $458.7466 (1554.2 ticks) vs cost $1.7411 (8.7 ticks)
- **Costs paid** fees $0.40, spread + slippage $4.82
- **Orders** 10 sent, 0 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 2 daily-loss halts (each restarted the next trading day); ended for good by max drawdown: 11371.83 vs peak 13388.76 on 2020-03-19
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 82%
- **Sensitivity (whole-period profit)** slippage -50% $+1372.32, slippage +50% $+1369.71, latency x2 $+8523.66 -> PASS
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** PASS

## 2 Coin flip SPY (seed 0) — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $+306.31 (+3.1%), Sharpe 0.08, worst drop $853.22 (8.1%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+42.56 (+0.4%), Sharpe 0.03, worst drop $853.22 (8.1%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+263.75 (+2.6%), Sharpe 0.19, worst drop $832.99 (7.9%)
- **Trades** 346 round trips, win rate 51%, turnover 32.6x a year
- **Per trade** profit before costs $2.9998 (22.2 ticks) vs cost $2.1145 (23.8 ticks)
- **Costs paid** fees $59.64, spread + slippage $671.99
- **Orders** 2374 sent, 30 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 61%
- **Sensitivity (whole-period profit)** slippage -50% $+487.93, slippage +50% $+124.69, latency x2 $+3146.82 -> PASS
- **vs Baseline B (T-bills) same period** $+2925.55 -> does NOT beat it
- **Edge test (profit per trade >= 2x cost)** FAIL

Luck check: the same coin flip with 100 different seeds made $-1,102.59 to $+4,015.67 (middle $+2,680.55).

## B Cash in T-bills — $10,000

- **Whole period** 2016-01-04 to 2026-12-11: profit $+2925.55 (+29.3%), Sharpe 14.21, worst drop $0.03 (0.0%) (10.9 years)
- **Train (first 70%)** 2016-01-04 to 2023-08-28: profit $+1168.28 (+11.7%), Sharpe 11.79, worst drop $0.03 (0.0%)
- **Test (last 30%)** 2023-08-29 to 2026-12-11: profit $+1757.27 (+15.7%), Sharpe 25.42, worst drop $0.00 (0.0%)
- **Trades** 0 round trips, win rate 0%, turnover 0.0x a year
- **Per trade** profit before costs $0.0000 (0.0 ticks) vs cost $0.0000 (0.0 ticks)
- **Costs paid** fees $0.00, spread + slippage $0.00; T-bill interest earned $2925.55
- **Orders** 0 sent, 0 refused at random, 0 part-filled, 0 blocked by risk rules
- **Halts** 0 daily-loss halts (each restarted the next trading day); never ended early
- **Settings tried** 1; deflated Sharpe (chance it's real, not luck) 100%
- **Edge test (profit per trade >= 2x cost)** n/a (no trades)

Never trades. Its Sharpe is meaningless: cash never goes down.
