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
- Phase 3: Implement all 14 strategies as equal main experiments:
  1 buy and hold, 2 coin flip, 3 moving-average cross, 4 momentum, 5 opening-range breakout
  (uses the real 9:30 AM New York stock open), 6 channel breakout, 7 RSI, 8 VWAP,
  9 Bollinger bands, 10 SPY/QQQ pairs, 11 HFT order-book imbalance scalper (crypto),
  12 HFT market maker (crypto), 13 trend following with volatility sizing, 14 momentum
  rotation across BTC, ETH, SPY and QQQ (up-only, rebalanced weekly). All 14 use the same
  fake-money risk limits and report card. Run 11 and 12 twice: once with perfect fills, and once
  with realistic home-internet delay, waiting in line behind other orders, bad fills and fees.
  For each, report: Sharpe (annualized, after
  costs), max drawdown, turnover, win rate, average profit per trade in ticks vs average
  cost per trade, results from walk-forward (train/test split by time, never shuffled),
  and sensitivity to ±50% slippage and +2× latency. Kill any strategy whose average
  edge per trade is under 2× cost or that fails the sensitivity test from paper trading
  (it still gets its full report card). Explain the
  results to me in plain English.
- Phase 4: Paper trade the survivors on the Alpaca paper account for at least 14 days.
  Compare live paper fills to what the backtest predicted for the same period.
  If the gap is over 30% of PnL, stop and diagnose before doing anything else.

## RULES FOR YOU
- Be brutally honest. If the results are noise, say "no edge found". Never present an
  in-sample or overfit result as promising. Report the number of parameter combinations
  tried, and discount results for it (e.g. deflated Sharpe).
- Never disable, loosen or bypass a risk limit without my explicit written approval in chat.
- Never ask me to deposit money or open a real-money (live) account. Fake money only, forever.
- Never commit secrets. Add .env and data/ to .gitignore before the first commit.
- Write tests before or with every module; run them before you say anything is done.
- When something fails, show me the actual error/output, not a summary.
- After each phase: give me a short status (done / evidence / risks / next step) and wait.

## KEEPING TRACK BETWEEN SESSIONS
- Keep a file called PROGRESS.md in this folder: current phase, what's done, open problems,
  and the exact next step. Update it at the end of every phase and whenever we stop.
- At the start of every session, read PROGRESS.md and tell me where we are in two sentences.
  If it doesn't exist yet, start with Phase 0.
