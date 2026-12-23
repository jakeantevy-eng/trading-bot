State: project progress tracker (not a rules file). Last updated 2026-12-17 (Phase 4 paper trading, Parts A-C, E, F, G of Jake's 2026-12-17 list).

# Where we are
- Current phase: Phase 1 (recorder) — run #2 RUNNING, started Fri 2026-12-11 17:05 New York time, auto-stops Mon 2026-12-14 17:00 (71.9h).
- Broker: Alpaca free paper account (fake money). US-based, so no Binance.
- Money: fake money only. Real-money step removed from CLAUDE.md (approved by Jake 2026-12-10).

# The plan (5 steps)
1. Setup: laptop check, Alpaca paper account + keys, folders, git (save history).  DONE
2. Recorder: collect live BTC, ETH, SPY, QQQ data for 24h+, check it is clean.  RUNNING until Mon 5 PM
3. Simulator: build the fake-market tester and prove it can't cheat (tests).  <-- NOW
4. Run all 14 strategies in the simulator, same rules, same report card. HFT ones twice.
5. Practice trading on Alpaca paper for 14+ days; compare to simulator.

# Setup steps (Phase 0)
- [x] a. Laptop check: Apple M3, 8 cores, 16 GB memory, 308 GB free. git, uv, Python 3.12 installed.
       Ping to Alpaca ~31 ms; one web request to Alpaca paper ~112 ms. Plenty for this project.
- [x] b. Jake made the Alpaca paper account (2026-12-10).
- [x] c. Paper keys in .env. Read-only check passed 2026-12-10: account ACTIVE, crypto ACTIVE, $100,000 fake cash.
- [x] d. Folders, git, uv project + tools, first save (commit a84a494 amended). 8 tests pass, ruff + mypy clean.

# Phase 1 recording
- Started with: nohup caffeinate -i -m -s uv run python -m trading_bot.data.run 24 (from project folder)
- caffeinate keeps the Mac awake while the recorder runs and quits with it. Lid must stay OPEN
  (closing it sleeps the Mac anyway). Plug in: on battery the -s part does nothing and battery was 41%.
- Recorder process id is in logs/recorder.pid. Stop early: kill <that number>.
- Check data: uv run python -m trading_bot.data.quality
- Trial run 2026-12-10 showed sleep effect: laptop slept ~8 min, recording stopped, then auto-reconnected on wake.
- Run #1 (Thu 22:14 -> Fri 17:05): lost Friday's stock session. Power log: charger kept dropping
  overnight, Mac on battery from 07:24; Mac logged lid CLOSED 09:05 -> 16:57 ('Clamshell Sleep'),
  though Jake says the lid was open. Only 59% of time covered. Data kept in data/.
- Run #2 fix: DONE Fri 2026-12-11 via Mac password box: `sudo pmset -a disablesleep 1` (blocks all sleep, even lid-closed);
  undo after with `sudo pmset -a disablesleep 0`.
- Run #2 stopped Sat 2026-12-12 12:49 when the Mac restarted itself (cause not found in logs). ~19.7h of crypto recorded.
- Run #3 restarted by Claude Sat 12:53, 52.1h, auto-stops Mon 2026-12-14 17:00 New York. Charger was NOT plugged in (battery 100%, discharging).
- Next: when it finishes, run the quality report, show Jake, then Phase 2 (simulator).

# Phase 2 simulator (started 2026-12-12)
- Saved history (data/bars, data/rates): daily + 1-min bars, SPY/QQQ 2016-> (full-market feed,
  dividend-adjusted), BTC/ETH 2021->; 3-month T-bill rate from FRED. Refresh: uv run python -m trading_bot.data.bars
- Pieces done (each tested + saved): 1 bar download, 2 costs + risk manager, 3 replay loop
  (no-peek guard, next-open fills, partial fills, random refusals, halts), 4 report card, 5 baselines.
- Baseline results: reports/baselines.md. Run: uv run python -m trading_bot.backtest.run_baselines
- 2026-12-12: focus is day trades (close same day) and swing trades (max 10 trading days) only;
  long-hold strategies moved to the LATER list in CLAUDE.md. Buy and hold SPY = benchmark only
  (100% in SPY, no limits). Simulator now refuses buys beyond available cash.
- Experiment 3 MA cross done (day on 1-min, swing on daily; 9 settings each, picked on train only):
  reports/03_ma_cross.md. Run: uv run python -m trading_bot.backtest.run_ma_cross
  Day version: loses at both balances, fails edge test. Swing: small profit, passes edge and
  sensitivity, but does NOT beat T-bills or the benchmark; only 20-32 trades, so weak evidence.
- Item 14 (weekly rotation) capped at 10 trading days, stays in main list (Jake, 2026-12-12).
- Experiment 4 momentum done: reports/04_momentum.md, trade list reports/04_momentum_swing_trades.md.
  Run: uv run python -m trading_bot.backtest.run_momentum. Shared day/swing exit rules now in
  strategy/day_swing.py; standard experiment runner in backtest/experiment.py.
  Day: loses, fails edge test. Swing (20 days, >1%): +$7 / +$2,316, passes edge + sensitivity,
  does NOT beat T-bills or benchmark; test-period Sharpe only -0.09 / 0.20; 97-98 trades.
- 2026-12-12 (later): STRICTLY DAY TRADING. Swing/multi-day moved to LATER in CLAUDE.md.
  Day strategies now stop new trades 3:45 PM, sell from 3:50 PM (flat by 3:55). Re-run results
  (all FAIL edge test, all lose at $50 and $10,000): 3 MA cross day, 4 momentum day,
  5 ORB day (reports/05_orb.md).
- Paper runner built: src/trading_bot/execution/paper_runner.py (+ broker.py, ops/killswitch.py).
  Runs ma_cross_day, momentum_day, orb_day together on Alpaca PAPER, $6.67 each, account-wide
  $50-sized limits, labels in logs/paper.jsonl, orders in data/paper.sqlite, peak equity in
  data/paper_state.json. Prices by web request every 5 s (free plan = 1 live stream, used by
  recorder). Dry run on 2026-12-11 OK: 8 orders, flat by 3:55. 78 tests pass.
- 2026-12-13: --check against real Alpaca PASSED (paper account ACTIVE, no positions).
  Waiter started (logs/paper_auto.log): starts the runner Mon 2026-12-14 9:00 AM ET after the check.
- Auto start every weekday 9:00 AM ET: ~/Library/LaunchAgents/com.tradingbot.paper.plist opens
  Terminal with scripts/paper_auto.command (--auto). (A plain scheduled job can't write the
  existing logs: macOS privacy blocks it; Terminal can.) --auto skips holidays and short days,
  refuses if not flat / KILL file / risk halt saved (needs --clear-halt by Jake) / 15% drop.
  Only one runner can trade at a time (data/paper_runner.lock). Turn off: launchctl bootout
  gui/$(id -u)/com.tradingbot.paper && rm ~/Library/LaunchAgents/com.tradingbot.paper.plist
- 2026-12-13 (Jake): runner now trades EVERY day strategy Alpaca paper can run, 12 labels:
  coin_flip_day, ma_cross_day, momentum_day, orb_day, channel_day, rsi_day, vwap_day,
  bollinger_day, gap_follow_day, gap_fade_day, volume_spike_day, ml_day. Each has its own
  pretend $50 (own $50 limits: $20 position, $2.50/day, own halt; balance in logs and
  data/paper_state.json). Account-wide paper limits raised with Jake's written OK 2026-12-13:
  $240 per symbol and total, $30 daily loss, 15% drop from the $600 account peak; still $10
  per order, 1 order/s, 200 orders/day. Dry run 2026-12-11: 85 orders by 10 strategies, up to
  $160 held at once, 20 buys delayed a second by the 1 order/s limit, flat by 3:55 PM.
  New strategies 2 (day coin flip), 6-9, 16, 20, 23 use textbook settings; NOT yet run in the
  simulator. Not live: 10 pairs (needs shorting; Alpaca can't short part-shares, a whole SPY
  share > $20), 11/12/48 HFT (simulator only), 29 news (no news data yet), 44 0DTE options
  (no options code yet), 50/51 watch-only, 53/56 not on Alpaca, 59 no money.
- Paper trading strategies that failed or skipped the simulator goes against CLAUDE.md Phase 4
  (only survivors); Jake asked for it.
- 2026-12-14 (Mon): first live paper day ran by itself 9:00-3:55: 83 orders, all filled, flat,
  bot -$0.64 = Alpaca balance $99,999.36. vs simulator: reports/paper_vs_sim_2026-12-14.md;
  gap 31% (>30%) -> diagnosed: simulator costs ~1.85 bp per fill vs live 0.48 bp (gap 15%
  with live-like costs); kept the stricter simulator. Tool: backtest/compare_paper.py <day>.
- 2026-12-15 (Jake approved, paper only): balance = real Alpaca paper balance ($99,999.36),
  split 12 ways; each strategy $5,000 max, $2,000/order; account $20,000 total; daily loss
  5% (account $5,000, strategy 5% of its share); 15% drop, 1/s, 200/day unchanged. Buying
  stops when only 17 daily orders are left so every strategy can sell (the dry run hit 200
  at 2:56 PM before this). Old $50 state kept in data/paper_state_50dollar_until_2026-12-14.json.
  Schedule moved to 8:55 AM weekdays (Mac wakes 8:55: Jake runs the pmset commands; sudo).
- Next: after each close, run compare_paper for the day; 14 days for Phase 4.
- 2026-12-15..17: Mac slept on battery with the lid closed: prices reached the bot 3-15 min late
  (Tue-Thu results distorted). Tue 12:25 a lost reply made a duplicate $2,000 buy (~$12.58).
- 2026-12-17 Part A (commit 9725071): safety sell (battery / prices 2+ min late / bot stalled),
  order lookup before any retry (no duplicates), books matched with Alpaca at start and every
  5 min (leftovers sold at start), Mac keep-awake job 8:50-4:05 weekdays while plugged in
  (scripts/mac/, installed; undo: scripts/mac/uninstall_keep_awake.sh as admin), wake 8:50.
- 2026-12-17 Part B (Jake approved in writing, paper only): from Fri 2026-12-18, 27 strategies:
  the 12, plus 29 news follow-through (20 big stocks, Alpaca news), 44 SPY 0DTE options (spend
  at most 5% of its slice a day), plus 13 short versions (upside-down chart). Equal slices
  (~$3,700), each may use its whole slice; whole shares; 1,000 orders/day; 4:05 PM ranking table
  in reports/daily/<day>.md (data in reports/daily/results.csv). Skipped: 48 (sim only),
  50/51 (watch-only), 53/56 (not on Alpaca), 59 (no money); multi-day ones wait in Later.
  Not yet in the simulator: shorts, news, options (Part D).
- 2026-12-17 Part C: bot runs in the cloud: public repo github.com/jakeantevy-eng/trading-bot,
  workflow .github/workflows/paper.yml (shift 1 ~8:50 AM-12:45 PM hands over without selling;
  shift 2 12:45-3:55 PM + 4:05 ranking). Alpaca PAPER keys in GitHub repo secrets. Books and
  ledger (data/paper_state.json, data/paper.sqlite) and reports/daily are saved back to the
  repo after each shift; full logs are kept 30 days on the run page. Cloud test PASSED
  2026-12-17 17:52 ET (check + practice day 2026-12-16, 134 orders, flat).
  Mac 8:55 auto-start turned OFF (plist moved to ~/Library/LaunchAgents/disabled/). Don't run
  the runner on the Mac any more; `git pull` before working here. Commit email is GitHub's
  private noreply address.
- 2026-12-17 Part E: Mac dashboard (Desktop "Trading Dashboard", localhost:8501, read-only).
- 2026-12-17 Part F: Research Desk (research_desk/): build_model.py makes a learning workbook from
  free SEC EDGAR data (`uv run python research_desk/build_model.py AAPL`). AAPL and MSFT built:
  0 formula errors (LibreOffice recalc), every check row 0, 6 numbers matched the real 10-Ks.
  Journal and workbooks stay on the Mac (gitignored). Research desk rules added to CLAUDE.md.
  LibreOffice installed (brew) to check workbook formulas.
- 2026-12-17 Part G: Swift & Steady Capital. No quizzes (research desk rules updated; Your
  Turn/Answers tabs removed). Roles /quinn /rosa /theo /ava /mia /hq-memo (.claude/commands/,
  code in src/trading_bot/company/). Home app = the dashboard with HQ, Swift desk, Steady desk,
  Message the team, Library tabs, Lesson of the day. Private: company/private/ (gitignored).
  Rosa on real data: 12-16 and 12-17 PASS; 12-15 FAIL (the lost-reply order, known, fixed in Part A).
- 2026-12-17 Part H: "Swift & Steady.app" (Applications, Dock, Desktop link): sidebar app
  from the design kit (HQ, Messages, Swift desk, Steady desk, Team, Library, Learn), team chat
  through Claude Code with per-role permissions (live-tested: .env decoy never read), 8 group
  chats, daily posts at 4:20 PM via launchd, self-update (git pull --ff-only when clean).
  All 33 old features kept (company/app/FEATURES.md). Old Streamlit app in legacy/.
- 2026-12-18 TEAM VOICE (headline + short paragraphs + Next), FUND PIVOT (mandate, $100k
  paper model portfolio 100% SPY, roles/titles/groups/rhythm, Comps tab, deck + portfolio summary)
  and PITCH ROOM (niche screen, pitch rules, 3D room in the app with voices, questions, mic,
  decisions; private repo jakeantevy-eng/swift-steady-research with the research-week workflow).
- 2026-12-18 IN-APP ALERTS: bell, banner, sidebar dots, Pitch room watched list, Confirm after
  the cooling-off day; macOS notifications removed. Store: company/private/alerts.json.
- 2026-12-22 ON-TIME STARTS: on Tue 12-22 GitHub's timers fired ~6.5 h late, so both shifts
  skipped ("too late") and nothing traded. Now .github/workflows/alarm.yml goes off from 3:17 AM
  (several timers), waits until 8:45 AM New York and starts shift 1; shift 1 starts shift 2 when
  it hands over; a spare alarm (~12:57 PM winter) starts shift 2 if it is missing. The old shift
  timers in paper.yml are gone. Each shift now loads the newest saved books (before, a shift 2
  that waited in line would have loaded the books from before shift 1). Limits, keys and trading
  rules unchanged. On time = Actions page shows "Shift 1 (morning)" started about 8:45 AM.
- Open: Jake adds CLAUDE_CODE_OAUTH_TOKEN to the research repo (claude setup-token) so the
  research week can run; Jake allows the mic (and Documents access) for Swift & Steady; Jake
  picks the first niche company (Mia's list in the Research chat); Part D (practice runs) still
  to build for Theo.
- Cost facts (checked 2026-12-12): SEC fee $20.60 per $1M sold (sec.gov fee advisory 2026-2);
  FINRA TAF $0.000195/share sold, cap $9.79 (FINRA 2026 schedule; a Q4-2026 pause was proposed,
  not confirmed, so we still charge it); CAT $0.000001/3 per share both sides; Alpaca rounds
  each day's total UP to the cent (docs.alpaca.markets regulatory-fees). Crypto 0.25% taker.
- Spreads: half of median recorded spread (SPY 0.85, QQQ 0.70, BTC 1.40, ETH 1.39 basis points).
- Guesses to revisit after paper trading: 1% random order refusals; max 1% of a bar's volume.
- Decided by Jake 2026-12-12 (simulator only; live bot unchanged): a daily-loss halt restarts the
  next trading day; the 15% drop halt ends a test for good. Buy and hold SPY is a benchmark with
  no loss limits, plus a copy with limits. Every test runs at $50 and $10,000; dollar limits
  scale x200 at $10,000 (Claude's assumption), percentages and the $1 minimum stay the same.

# The 14 experiments (all equal, same fake-money limits and report card)
1 Buy and hold, 2 Coin flip, 3 Moving-average cross, 4 Momentum,
5 Opening-range breakout (real 9:30 AM New York stock open), 6 Channel breakout, 7 RSI,
8 VWAP, 9 Bollinger bands, 10 SPY/QQQ pairs, 11 HFT order-book imbalance scalper,
12 HFT market maker,
13 Trend following with volatility sizing: follow the price's direction, and bet smaller when prices are jumping around a lot.
14 Momentum rotation: once a week, put the money into whichever of BTC, ETH, SPY and QQQ has risen most lately (or stay out if none are rising).
- Stock strategies trade 9:30 AM to 4 PM New York time only.
- 11 and 12 run on crypto only (Alpaca has no stock order book). Each runs twice:
  A "perfect world" (instant fills, no fees), B "real world" (measured delay, line-waiting,
  bad/partial fills, rejections, fees). Only B counts.

- Phase 3B added 2026-12-12: 45 new strategies (numbered 15-59) plus Baseline B (cash in T-bills). See CLAUDE.md.

- 2026-12-23 (Jake asked, paper only, risk limits unchanged): the account was moving only ~0.01% a
  day because 25 of 27 strategies traded SPY and the short copies cancelled the long ones (net ~15
  SPY, about 11% of the balance in the market). From Thu 2026-12-24: 14 strategies, each stock
  strategy on its own stock (coin flip SPY, MA cross QQQ, momentum NVDA, ORB TSLA, channel AMD,
  RSI AAPL, VWAP MSFT, Bollinger AMZN, gap follow META, gap fade GOOGL, volume spike PLTR, ML IWM;
  news and 0DTE options as before), short copies off (code kept), so each slice is about $7,140.
  Morning start: GitHub's timers missed again on 12-23 (shift 1 began 10:50 AM), so shift 2 now
  starts a night relay of alarms (each sleeps 5.5 h and starts the next) that starts shift 1 at
  8:45; the timers are only spares. Watch: the 500 ms stale-quote guard may veto more on the
  thinner IEX quotes of single stocks; check the "veto" lines in the logs after the first day.

# Facts checked (2026-12-10, Alpaca docs)
- Crypto fees, lowest tier: 0.15% maker / 0.25% taker. Stocks: $0 commission.
- Paper accounts can trade crypto in every US state.
- Alpaca won't let you short fractional shares, and crypto can't be shorted at all.

# Decisions
- SPY/QQQ pairs: long-only version (hold whichever looks cheaper, switch). Risk limits unchanged. (Jake, 2026-12-10)
- Jake will never spend real money: never ask him to deposit or open a live account. (Added to CLAUDE.md rules.)

# Open problems
- Free stock feed is IEX only (a small slice of all US stock trading), so SPY/QQQ data is thinner than the real market.
- Alpaca crypto trades are sparse (0 trades seen in a 20s sample); check the 24h trade counts.
