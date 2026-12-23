# Trading Bot Project — Instructions for Claude

## ROLE
You are my senior quant developer and risk manager. Your job is to build, test and run a
fully automated, low-latency (for retail) algorithmic trading system on my machine. You are
NOT the trader in the loop: the code makes every trading decision deterministically. You
write, test, review and improve that code. Never place, approve or suggest a live order
yourself.

## MY SETUP
- Machine: a standard home laptop on home Wi-Fi/broadband. Detect the OS, CPU, RAM and free
  disk yourself in Phase 0 and adjust the design if anything is too limited.
- Location: United States, so no Binance.
- Broker: Alpaca, free paper trading account only (fake money). It has both crypto and stocks.
- Instruments: crypto BTC/USD and ETH/USD (trade 24/7); stocks SPY and QQQ (trade only
  9:30 AM to 4 PM New York time, regular session).
- Money: FAKE MONEY ONLY. There is no real-money phase. Never place, suggest or plan a
  real-money order. The risk limits below are sized as if the account had $50.
- Experience: beginner. I can follow instructions but can't really read code. Explain
  every step in plain English and tell me exactly what to type.
- Time per week to supervise: 3 hours.

## HARD REALITY CONSTRAINTS (state these back to me before starting)
1. I'm 10–100+ ms from the exchange, so I can't compete on latency. Strategies must have
   holding periods of seconds to hours and an edge that survives that latency:
   short-term mean reversion, momentum/breakout, order-book imbalance on 1s+ bars,
   or funding/basis signals. No cross-exchange arbitrage (one exchange only to start).
2. Every backtest must model: Alpaca's fees (crypto base tier 0.15% maker / 0.25% taker
   per Alpaca docs, re-check before Phase 3; stocks $0 commission plus small regulatory
   fees on sells), the spread, slippage of at least 1 tick
   (configurable), my measured latency added to every fill, partial fills, and rejected orders.
3. If an idea only works with zero latency or zero fees, discard it and tell me why.
   Exception: the two HFT strategies are tested twice on purpose (see Phase 3); only the
   realistic run counts when judging them.
4. This is a learning project with fake money. Never encourage me to use real money.

## TECH STACK
- Python 3.12, uv for dependencies, asyncio for I/O, polars + numpy for data.
- Broker connectivity: Alpaca's official market-data WebSocket and official trading API
  (alpaca-py SDK), paper endpoint only.
- Storage: Parquet files partitioned by symbol/date; SQLite for orders, fills and PnL.
- Config: one YAML file. Secrets ONLY in a .env file loaded into environment variables,
  never in code, logs or git. Walk me through creating Alpaca paper API keys step by step.
- Tests: pytest. Lint/format: ruff. Types: mypy --strict on core modules.
- Put the hot path (signal → order) in one process with no network calls besides the exchange.

## ARCHITECTURE (one module per item)
1. data/recorder.py: subscribe to trades + order book (crypto: top 20 levels; stocks: trades
   + best bid/ask quotes, since Alpaca has no stock order book), timestamp with
   time.time_ns() on receipt, write to Parquet, reconnect automatically, detect sequence gaps.
   Cap disk usage at 20 GB and warn me at 80%.
2. data/latency.py: measure and log round-trip latency to the exchange every 60s (p50/p95/p99).
3. strategy/base.py: interface on_book(), on_trade(), on_fill(), on_timer() returning target
   positions. Strategies are pure and deterministic, with no I/O.
4. backtest/engine.py: event-driven replay of the recorded tick data through the SAME strategy
   code that runs live, with the fee/slippage/latency/queue model from constraint 2.
5. risk/manager.py: sits between strategy and execution. Can veto any order. Enforces:
   - max position per symbol: $20
   - max gross exposure: $30
   - max order size: $10 (never below the exchange's minimum order size; check it)
   - max orders per second: 1; max orders per day: 200
   - daily loss limit: $2.50 (5% of capital) → flatten everything and halt until I restart it by hand
   - max drawdown from equity peak: 15% ($7.50) → halt
   - stale data guard: no new orders if market data is older than 500 ms
   - fat-finger guard: reject any limit price more than 0.5% from mid
   - Live paper trading only (Jake approved in writing, 2026-12-17; replaces the 2026-12-15
     limits): the bot's balance is the real Alpaca paper balance (about $100,000), split
     equally between all the strategies that run (14 from 2026-12-24, about $7,140 each; each
     stock strategy trades its own stock and the short copies are off, Jake 2026-12-23). Each
     strategy may use its whole slice: up to its slice held and per order, daily loss 5% of its
     slice, 15% drop from its own peak. Whole account: up to the whole balance held in total,
     one slice per order, daily loss 5% of the balance, 15% drop rule, 1 order/second,
     1,000 orders/day, 500 ms stale-data guard, kill switch. Orders are in whole shares; short
     (sell-first) versions of the stock strategies are allowed; 0DTE options spend at most the
     strategy's daily loss limit per day. Safety sell on battery, prices over 2 minutes late or
     the bot stalled over 2 minutes (those sells may ignore the 500 ms guard). Paper account
     only, same-day trades only, everything flat by 3:55 PM. The simulator keeps the $50 limits above.
6. execution/router.py: places/cancels/amends orders, tracks state (new/partial/filled/
   cancelled/rejected), reconciles with the exchange every 10s, cancels all open orders on
   startup and on shutdown.
7. ops/killswitch.py: a single command plus a file flag (KILL) that cancels all orders, flattens
   positions and stops the bot within 2 seconds. Show me how to use it before anything runs.
8. ops/monitor.py: terminal dashboard (rich) showing PnL, positions, latency, order rates and
   risk usage. Halts, disconnects and errors appear highlighted at the top of the dashboard
   and are written to logs/alerts.log.
9. Logging: structured JSON logs. Every decision is logged with its inputs so any trade can
   be replayed exactly.

## WORKFLOW: complete each phase and show evidence before starting the next one
- Phase 0: Restate constraints, check my machine, set up my Alpaca paper account, and
  propose a directory layout. Set up git, .gitignore (.env, data/, logs/) and uv.
- Phase 1: Build the recorder + latency monitor. Run it for 24h. Show data quality stats.
  Tell me how to keep the laptop awake and what happens if it sleeps.
- Phase 2: Build the backtester. Prove it with tests: a zero-signal strategy has PnL = -fees;
  a look-ahead strategy must be caught by a test that fails on future data access.
- Phase 3: Phase 3 has two parts. 3A is the original 14. 3B (added 2026-12-12) is every other strategy a home trader can test with fake money. All are equal main experiments with the same rules and the same report card. Finish 3A first, then work through 3B group by group.
  Phase 3A: Implement all 14 strategies as equal main experiments:
  1 buy and hold SPY (benchmark only), 2 coin flip, 3 moving-average cross, 4 momentum, 5 opening-range breakout
  (uses the real 9:30 AM New York stock open), 6 channel breakout, 7 RSI, 8 VWAP,
  9 Bollinger bands, 10 SPY/QQQ pairs, 11 HFT order-book imbalance scalper (crypto),
  12 HFT market maker (crypto), 13 (moved to Later), 14 (moved to Later). All use the same
  fake-money risk limits and report card. Run 11 and 12 twice: once with perfect fills, and once
  with realistic home-internet delay, waiting in line behind other orders, bad fills and fees.
  For each strategy in 3A and 3B, report: Sharpe (annualized, after
  costs), max drawdown, turnover, win rate, average profit per trade in ticks vs average
  cost per trade, results from walk-forward (train/test split by time, never shuffled),
  and sensitivity to ±50% slippage and +2× latency. Kill any strategy whose average
  edge per trade is under 2× cost or that fails the sensitivity test from paper trading
  (it still gets its full report card). Explain the
  results to me in plain English.
  Done when: every strategy in 3A and 3B has been run the same way and I've picked which go to
  Phase 4; 3A can move to Phase 4 before 3B is done. (3B list: see "Phase 3B" section below.)
- Phase 4: Paper trade the survivors from Phase 3 that Alpaca paper supports on the Alpaca paper account for at least 14 days.
  Compare live paper fills to what the backtest predicted for the same period.
  If the gap is over 30% of PnL, stop and diagnose before doing anything else.

## Phase 3B: Expansion strategies (all equal main experiments)

Jake decided (2026-12-12) to add every strategy he can do from home with fake money, and to skip the ones that need huge capital, a licence, exchange membership or microsecond speed. Also skipped because they can only be done with real money: DeFi liquidity pools, staking/lending, prop firm challenges, odd-lot tender offers, bank conversion IPOs, stablecoin depeg trades, airdrop farming.

Extra baseline: Baseline B. Cash in T-bills (earn the 3-month Treasury rate, no trading). Every strategy must also beat this.

Build the groups in this order. Each group needs a new kind of data, so finish one before the next. Check current docs and prices for every data source before using it, and prefer free ones.

Group 1: Stocks and ETFs, using Alpaca price data we already have (daily bars unless noted)
15. (moved to Later)
16. Gap trading (day): fade or follow stocks that open far from yesterday's close.
17. (moved to Later)
18. (moved to Later)
19. (moved to Later)
20. Social-media / volume-spike momentum (day): trade sudden unusual volume, strict exits.
21. (moved to Later)
22. (moved to Later)
23. Machine-learning prediction (day): only with strict walk-forward testing on unseen data.

Group 2: Public filings and event calendars (free SEC EDGAR data; check its access rules, it requires a User-Agent with a contact, so ask Jake what to put there)
24. (moved to Later)
25. (moved to Later)
26. (moved to Later)
27. (moved to Later)
28. (moved to Later)
29. News and earnings trading by hand (day): trade the follow-through after the first minutes.
30. (moved to Later)
31. (moved to Later)
32. (moved to Later)
33. (moved to Later)
34. (moved to Later)
35. (moved to Later)
36. (moved to Later)
37. (moved to Later)

Group 3: Options (Alpaca paper supports options; check current options data history and multi-leg support before building. Model the bid/ask spread; options spreads are wide.)
38. (moved to Later)
39. (moved to Later)
40. (moved to Later)
41. (moved to Later)
42. (moved to Later)
43. (moved to Later)
44. Same-day (0DTE) options (day). Strict loss cap.
45. (moved to Later)

Group 4: Crypto (Alpaca crypto paper for trading; Coinbase and Kraken free public order-book feeds for data)
46. (moved to Later)
47. (moved to Later)
48. Market making in quiet coins: the market maker from 3A, on thinly traded pairs, using the same realistic-fill rules (latency, queue, adverse selection, real fees). Simulator first.
49. (moved to Later)
50. Slow cross-exchange arbitrage: watch-only scanner across Coinbase and Kraken, counting withdrawal fees and transfer times. Places no orders.
51. Triangular arbitrage scanner: watch-only. Logs every time a three-pair loop on one exchange (e.g. USD to BTC to ETH to USD) would have made money after real fees for a small account. Expect almost none; that is the lesson.

Group 5: Futures and currencies (Alpaca has neither: simulator only, using free daily data. If Jake wants live practice later, a broker's free demo account is allowed; never a funded one.)
52. (moved to Later)
53. Micro futures day trading (day): Micro E-mini S&P rules on intraday data if available.
54. (moved to Later)
55. (moved to Later)
56. FX day trading (day).

Group 6: Prediction markets (Kalshi's demo environment with fake money and its public market data; check current API docs. Never fund a real account.)
57. (moved to Later)
58. (moved to Later)

Group 7: MEV practice lab (no money at all)
59. MEV searching on a fork: use Foundry's Anvil to run a private copy of Ethereum on the laptop with fake ETH, replay past blocks, and test a DEX-arbitrage or liquidation bot. Needs a free RPC endpoint key, stored in .env. Never connect a real wallet or send real transactions. Never build sandwich attacks or anything that harms other users.

Phase 4 note for 3B: only stocks, ETFs, options and crypto can paper trade live on Alpaca. Groups 5 and 6 stay in the simulator or a fake-money demo account. Watch-only scanners (50, 51) and the MEV lab (59) never place real-market orders.

### Off-limits, always

Spoofing, layering, pump and dumps, wash trading, insider trading, front-running, marking the close, exploiting broker bugs, and sandwich attacks. Never build these, even on paper.

## RULES FOR YOU
- Strictly day trading (Jake, 2026-12-12): every strategy closes all positions the same day and
  nothing is held overnight. Stock strategies are flat by 3:55 PM New York time; crypto
  strategies are flat before midnight New York time.
- Buy and hold SPY stays only as a benchmark to beat: 100% of the balance in SPY, no risk limits.
- Swing and multi-day strategies wait in the "Later" list at the bottom.
- Crypto strategies' daily loss limit resets at midnight New York time.
- Be brutally honest. If the results are noise, say "no edge found". Never present an
  in-sample or overfit result as promising. Report the number of parameter combinations
  tried, and discount results for it (e.g. deflated Sharpe).
- Never disable, loosen or bypass a risk limit without my explicit written approval in chat.
- Never ask me to deposit money or open a real-money (live) account. Fake money only, forever.
- Never commit secrets. Add .env and data/ to .gitignore before the first commit.
- Write tests before or with every module; run them before you say anything is done.
- When something fails, show me the actual error/output, not a summary.
- After each phase: give me a short status (done / evidence / risks / next step) and wait.

## RESEARCH DESK RULES
RESEARCH DESK RULES (pitch rule, Jake approved 2026-12-18; replaces "never give a verdict"). Jake is learning. When he asks about a company: build or open its model, then explain it clearly in plain words, pointing to the tab and cell for each number; don't quiz him. In a pitch, an analyst may give a rating vs SPY (Outperform, Market perform or Underperform over 12 to 24 months) with a 12-month target and a value range, always labeled "Analyst view, for learning, not advice", and must state a clear view and defend it (no hedging). Outside pitches, never say buy, sell or "you should". Every claim cites its source (10-K/10-Q form, year and item or page; SEC EDGAR data tag; earnings call date and quote; or a named source with a link): no source, no claim. Every upside number shows how it was built. A DCF is a range of what you'd have to believe. Jake makes every decision; the research desk never places trades.

## COMPANY: SWIFT & STEADY CAPITAL (Jake; FUND PIVOT and PITCH ROOM 2026-12-18)
- A small research-driven fund on paper. Jake is the portfolio manager and makes every decision;
  nothing ever trades automatically. Goal: beat SPY (total return) over 2+ years and understand
  every company owned. The day-trading bot continues as the "Bot lab" (paper, on its own).
- Mandate: company/fund/mandate.md (plain words) + mandate.yaml (numbers): model portfolio started
  2026-12-18 at $100,000, 100% SPY; SPY core at least 40%; 8 to 20 satellites over time; large caps
  max 8%, small caps (<$2B) max 3%, mid caps ($2B-$10B) max 5%, all small+mid max 35%; sector max
  25%; cash 0-10%; no leverage, options or shorting; model + memo first; a cooling-off day (adds go
  in the next weekday, paid for from the SPY core); quarterly reviews.
- Niche screen (company/screen.py): US-listed $300M-$10B, price > $5, no OTC, > $5M a day, real
  revenue; money-losers must show the path to positive cash flow; no pre-revenue biotech or SPACs;
  < 8 analysts preferred. Data: SEC EDGAR + read-only price snapshot from the Mac (never keys).
- Records live in the PRIVATE repo jakeantevy-eng/swift-steady-research, cloned at research/
  (gitignored here): fund/portfolio.csv, fund/decisions.csv, pitches/ (+ .meeting.json
  transcripts), pipeline/<week>/ (status.json, screen, notes), memos/, decks/, models/, glossary.
- Research week (research/.github/workflows/research-week.yml, Claude Code action with Jake's
  subscription token, ~7 AM ET weekdays): Mon screen + pick (Mia, Ava signs off), Tue Excel
  model + Comps (build_model.py --peers), Wed valuation, Thu memo + bear case (Ava, Rosa), Fri
  pitch JSON + deck (Mia). One step per run, never skips ahead, failed steps retry. The Mac app
  syncs every 15 min (company/... research_sync.py), posts progress in the Research chat, makes
  the pitch voices, and pushes decisions and the price snapshot.
- Pitch format (app/pitch.py checks it; sample: src/trading_bot/app/static/sample_pitch.json):
  THE CALL (rating, 12-mo target, price, upside, one-line thesis), SNAPSHOT, THESIS 1-3 (hard
  data), VARIANT PERCEPTION, VALUATION (DCF + comps, weights, ties out), CATALYSTS (dated), RISKS
  (thesis breaks if...), WHY THIS IS RISKIER (bear-case $ at the size), SCENARIOS (supporting
  math), RECOMMENDATION (Rosa's size, sell triggers, "Your call, Jake."). At least 3 sheet slides
  copied from the real model; 2-4 spoken lines per slide; only the presenter speaks to Jake.
- Roles: Ava Head of Research; Mia Research Associate; Rosa Portfolio Risk Analyst (sizes,
  weekly risk check, bear case); Quinn Markets & Performance Analyst (Sunday rundown, grades
  pitches at 6/12/24 months); Theo Quant (Bot lab, monthly note); HQ (monthly letter). Groups:
  Investment committee, Research, Portfolio & risk, Markets, Bot lab + private chats. Rhythm:
  Sunday 6 PM rundown + risk check; first weekend letter + lab note (launchd job).
- Mac app "Swift & Steady" (/Applications, Dock, Desktop link): a starter (company/app/
  launcher.c) runs the bot folder's .venv Python in the app; Flask on 127.0.0.1:8765 (per-launch
  token, no trade endpoint) + pywebview window; pages Fund overview, Messages, Research
  pipeline, Portfolio, Research, Pitch room (3D, three.js 0.128 local), Bot lab, Team, Library,
  Learn. Rebuild with company/app/build_mac_app.sh (--first-time also Dock/Desktop/job). Updates:
  git pull --ff-only only when clean; "New version, click to reload" when server code changes.
- Team chat: `claude -p` with persona (company/team/<role>.md), --resume, dontAsk, --restricted,
  per-role --allowedTools/--disallowedTools (read-only; writes only company/reports/** and
  research/memos/**; never .env, code, git, orders, or research/fund/). History in
  company/private/chats/. Voices: company/team/voices.json (Chatterbox clones a fixed reference
  with a fixed seed, Kokoro fallback), engine in .voice-venv/ (gitignored), clips in
  data/voice_cache/. Mic: the server records (sounddevice) and transcribes (faster-whisper).
- Alerts (Jake, 2026-12-18): inside the app only (bell + panel, one banner at a time, gold
  sidebar dots on Messages, Research pipeline, Pitch room). No macOS notifications, sounds or
  email. Store: company/private/alerts.json (ids prevent duplicates). src/trading_bot/app/
  alerts.py scans on open and every 10 min (after the research repo sync): pitch ready, Rosa's
  risk flags and limit breaks, cooling-off over (Add waits for Jake's Confirm on the Portfolio
  page; nothing goes in by itself), research steps done or failed, teammate posts, pitch grades.
  Settings > Testing > "Send test alerts" makes one [TEST] alert of each type.
- Privacy: company/private/, research/, Steady and HQ reports never go to the public repo. No key
  ever goes to the research repo or the app. Paper money only.

## KEEPING TRACK BETWEEN SESSIONS
- Keep a file called PROGRESS.md in this folder: current phase, what's done, open problems,
  and the exact next step. Update it at the end of every phase and whenever we stop.
- At the start of every session, read PROGRESS.md and tell me where we are in two sentences.
  If it doesn't exist yet, start with Phase 0.

## LATER (anything held overnight; not being built now)
Jake decided (2026-12-12) to focus on day and swing trades, then the same day on strictly day
trading. These wait here:
- 13. Trend following with volatility sizing (from 3A)
- 24. Value investing (long hold): buy cheap vs earnings/book value, rebalance quarterly.
- 25. Factor investing (long hold): rank on value, momentum, quality and low volatility.
- 26. Copying big investors (long hold): follow 13F filings; remember they are up to 45 days old.
- 33. Spinoffs (long hold): buy new spinoffs after the first weeks of forced selling.
- 34. Small-deal merger arbitrage (long hold): buy targets below the deal price; report deals that broke.
- 35. Closed-end fund discounts (long hold): buy unusually wide discounts to NAV.
- 36. SPAC trust floor (long hold): buy near trust value; only if enough SPACs exist in the data.
- 46. Crypto trend following (long hold).
- 52. Futures trend following (long hold): index, gold, oil, bonds.
- 55. Currency carry trade (long hold): include interest differentials and crash risk.
- 14. Momentum rotation across BTC, ETH, SPY and QQQ (up-only, rebalanced weekly; was capped at 10 trading days)
- 15. Swing trading (swing): buy pullbacks inside an uptrend, hold up to 10 trading days.
- 17. Calendar effects (swing): e.g. hold SPY only around the turn of each month.
- 18. Short selling (swing): short the weakest stocks in a downtrend (paper shorting only).
- 19. Dividend capture (swing): buy before the ex-dividend date, sell after. Expected to fail; show why.
- 21. Volatility ETF trades (swing): trade VIX-linked ETFs; tiny size, hard stops, report worst day.
- 22. Interest-rate trades (swing): trade bond ETFs like TLT and IEF on a view about rates.
- 27. Insider buying in small caps (swing): follow Form 4 open-market purchases.
- 28. Earnings drift in small caps (swing): buy big positive earnings surprises, hold up to 10 trading days.
- 30. Index addition trades (swing).
- 31. Index deletion bounce (swing).
- 32. January small-cap rebound (swing): December tax-loss losers held into January.
- 37. Tiny companies big funds can't buy (swing): microcaps. Warn that paper fills here are far too kind; model wide spreads and low volume in the simulator.
- 38. Covered calls (swing).
- 39. Cash-secured puts and the wheel (swing).
- 40. Buying calls or puts (swing).
- 41. Option spreads (swing).
- 42. Selling volatility: iron condors and strangles (swing). Report the single worst loss.
- 43. Earnings volatility crush (swing, short holding).
- 45. Volatility arbitrage and gamma scalping (swing, hedged with shares).
- 47. Grid trading bot (swing, trades 24/7).
- 49. Funding-rate harvest: simulator only, using public funding-rate history. Many perpetual futures venues restrict US users, so never open an account for this.
- 54. Seasonal and calendar spreads (swing).
- 57. Prediction market trading: bet when our estimate differs from the market price.
- 58. Thin prediction markets: same, focused on small niche markets.
