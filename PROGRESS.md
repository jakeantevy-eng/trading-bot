State: project progress tracker (not a rules file). Last updated 2026-12-10.

# Where we are
- Current phase: Phase 0 (setup), in progress.
- Broker: Alpaca free paper account (fake money). US-based, so no Binance.
- Money: fake money only. Real-money step removed from CLAUDE.md (approved by Jake 2026-12-10).

# The plan (5 steps)
1. Setup: laptop check, Alpaca paper account + keys, folders, git (save history).  <-- NOW
2. Recorder: collect live BTC, ETH, SPY, QQQ data for 24h+, check it is clean.
3. Simulator: build the fake-market tester and prove it can't cheat (tests).
4. Run all 12 strategies in the simulator, same rules, same report card. HFT ones twice.
5. Practice trading on Alpaca paper for 14+ days; compare to simulator.

# Setup steps (Phase 0)
- [x] a. Laptop check: Apple M3, 8 cores, 16 GB memory, 308 GB free. git, uv, Python 3.12 installed.
       Ping to Alpaca ~31 ms; one web request to Alpaca paper ~112 ms. Plenty for this project.
- [x] b. Jake made the Alpaca paper account (2026-12-10).
- [x] c. Paper keys in .env. Read-only check passed 2026-12-10: account ACTIVE, crypto ACTIVE, $100,000 fake cash.
- [ ] d. Claude makes folders, git, uv project + tools, first save. .gitignore already done.  <-- NEXT (waiting for Jake's OK)

# The 12 experiments (all equal)
1 Buy and hold, 2 Coin flip, 3 Moving-average cross, 4 Momentum,
5 Opening-range breakout (real 9:30 AM New York stock open), 6 Channel breakout, 7 RSI,
8 VWAP, 9 Bollinger bands, 10 SPY/QQQ pairs, 11 HFT order-book imbalance scalper,
12 HFT market maker.
- Stock strategies trade 9:30 AM to 4 PM New York time only.
- 11 and 12 run on crypto only (Alpaca has no stock order book). Each runs twice:
  A "perfect world" (instant fills, no fees), B "real world" (measured delay, line-waiting,
  bad/partial fills, rejections, fees). Only B counts.

# Facts checked (2026-12-10, Alpaca docs)
- Crypto fees, lowest tier: 0.15% maker / 0.25% taker. Stocks: $0 commission.
- Paper accounts can trade crypto in every US state.
- Alpaca won't let you short fractional shares, and crypto can't be shorted at all.

# Decisions
- SPY/QQQ pairs: long-only version (hold whichever looks cheaper, switch). Risk limits unchanged. (Jake, 2026-12-10)
- Jake will never spend real money: never ask him to deposit or open a live account. (Added to CLAUDE.md rules.)

# Open problems
- None yet.
