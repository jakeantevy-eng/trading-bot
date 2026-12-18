**After 4 trading days the bot is up $113.17 (+0.11%) while SPY did +1.95%, and nothing in it looks like more than luck yet**

From Mon Dec 14 to Thu Dec 17 the strategies made +$113.17 on the $100,000 paper account, which is +0.11%, or about $28.29 (+0.03%) a day on average. SPY did +1.95% over the same 4 days, so the bot is about 1.8 points behind just holding the index. Alpaca's own balance says $100,099.56 at the Dec 17 close, so +$99.56. Most of the ~$13.61 gap is Tuesday's duplicate buy (a lost reply, about $12.58), which has been fixed since.

If that +0.03% a day held for a full year it would add up to about +7.4%, but I wouldn't count on it. It comes from 4 days: 2 down (-$0.64, -$52.48) and 2 up (+$91.51, +$74.79), and Monday doesn't really count because it ran on the old $50-per-strategy limits. The bigger reason the % is small: on an average day only about 7.5% of the $100k (roughly $7,500) was actually in trades, with a peak of $20,001.61. The rest sat in cash, and cash can't keep up with a rising market.

ma_cross_day is carrying the team with +$58.43, about half of everything, from 29 filled orders. channel_day (+$19.55) and vwap_day (+$12.82) follow, while rsi_day (-$4.64 on 47 orders) and volume_spike_day (-$2.99) are the only losers. gap_fade_day and ml_day never traded.

Is any of it skill? Not yet. 228 filled orders spread across 12 strategies is 0 to 55 each, and coin_flip_day, which picks at random, made +$4.65 and beat rsi_day. When a coin flip is mid-table, the leaderboard is mostly noise.

| Strategy | Made | Filled orders |
|---|---|---|
| ma_cross_day | +$58.43 | 29 |
| channel_day | +$19.55 | 10 |
| vwap_day | +$12.82 | 14 |
| coin_flip_day | +$4.65 | 55 |
| rsi_day | -$4.64 | 47 |

Next: today (Dec 18) is the first cloud day and isn't finished, so it's left out here; ask Theo for tests on years of data before reading anything into these names.

## All details

Source: the bot's own result files, Dec 14 to Dec 17, 2026. % = dollars divided by the $100,000 paper account. Mon Dec 14 used the old $50-per-strategy limits; from Tue each strategy had about $8,300 of the $100k.

| Strategy | Made | Filled orders |
|---|---|---|
| ma_cross_day | +$58.43 | 29 |
| channel_day | +$19.55 | 10 |
| vwap_day | +$12.82 | 14 |
| momentum_day | +$9.67 | 12 |
| bollinger_day | +$6.52 | 35 |
| orb_day | +$5.19 | 5 |
| coin_flip_day | +$4.65 | 55 |
| gap_follow_day | +$3.99 | 11 |
| gap_fade_day | $0.00 | 0 |
| ml_day | $0.00 | 0 |
| volume_spike_day | -$2.99 | 10 |
| rsi_day | -$4.64 | 47 |
| **Total** | **+$113.17** | **228** |

| Day | Made | % of $100k |
|---|---|---|
| Mon Dec 14 | -$0.64 | (old $50 limits) |
| Tue Dec 15 | -$52.48 | -0.05% |
| Wed Dec 16 | +$91.51 | +0.09% |
| Thu Dec 17 | +$74.79 | +0.07% |

| Measure | Value |
|---|---|
| Total, strategies' own count | +$113.17 (+0.11%) |
| Total, Alpaca balance ($100,099.56) | +$99.56 |
| Average per day | +$28.29 (+0.03%) |
| SPY, same 4 days | +1.95% |
| Daily average held for 1 year | about +7.4% |
| Average share of $100k in trades | about 7.5% |
| Peak dollars in trades | $20,001.61 |
