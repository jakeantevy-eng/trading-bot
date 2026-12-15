# Paper vs simulator, 2026-12-14

data: day profit in dollars per strategy (fake money). Simulator = each strategy alone, per-strategy limits ($20 max), next-minute fills with spread, slippage, fees and 1% random rejects.

| strategy | live $ | sim SIP $ | sim IEX $ | live orders | sim SIP orders | live 1st buy | sim SIP 1st buy |
|---|---|---|---|---|---|---|---|
| coin_flip_day | -0.2313 | -0.2786 | -0.2764 | 9 | 13 | 10:00 | 10:00 |
| ma_cross_day | -0.1018 | -0.1213 | -0.1200 | 6 | 8 | 09:39 | 09:39 |
| momentum_day | -0.0102 | -0.0237 | -0.0313 | 3 | 4 | 09:37 | 09:37 |
| orb_day | +0.0000 | +0.0000 | +0.0000 | 0 | 0 | - | - |
| channel_day | +0.0213 | -0.0215 | -0.0050 | 6 | 8 | 09:32 | 09:32 |
| rsi_day | -0.1526 | -0.2162 | -0.1884 | 24 | 30 | 10:02 | 10:00 |
| vwap_day | -0.0392 | -0.0612 | -0.0686 | 9 | 8 | 10:04 | 10:03 |
| bollinger_day | -0.1069 | -0.1473 | -0.1598 | 23 | 35 | 09:59 | 09:59 |
| gap_follow_day | +0.0000 | +0.0000 | +0.0000 | 0 | 0 | - | - |
| gap_fade_day | +0.0000 | +0.0000 | +0.0000 | 0 | 0 | - | - |
| volume_spike_day | -0.0175 | -0.0572 | -0.0300 | 3 | 8 | 13:12 | 13:47 |
| ml_day | +0.0000 | +0.0000 | +0.0000 | 0 | 0 | - | - |
| **total** | **-0.6382** | **-0.9272** | **-0.8794** | | | | |

Gap live vs simulator (SIP): 31% of the simulator's profit (CLAUDE.md Phase 4: over 30% = stop and diagnose).

## Diagnosis (gap over 30%)
- Live fills cost +0.48 basis points on average vs the same minute's SIP open (median +0.34;
  83 fills). The simulator charges about 1.85 (half-spread 0.85 + slippage at least 1). With
  live-like costs (no half-spread, slippage x0.25) the simulator total is -0.7546: gap 15%.
- The simulator also splits each $20 buy into two $10 orders a minute apart; live sends the
  second one a second later. Different volume on IEX vs SIP changes volume_spike_day.
- The first version of this comparison gave the simulator 7 days of warm-up vs the live 5,
  so ml_day trained on different data and traded only in the simulator. Fixed: both use 5.
- Decision: keep the simulator's stricter costs. Alpaca paper fills are kinder than real ones.
- Alpaca paper balance after the day: $99,999.36 = $100,000 - $0.64, matching the bot's own
  books exactly (no fees charged on paper).
