#!/bin/zsh
# Started by the weekday 9:00 AM schedule (com.tradingbot.paper). Fake money, paper account only.
# Runs the same check as --check; trades only if it passes; stops itself flat by 3:55 PM.
cd "$HOME/Documents/trading-bot" || exit 1
/usr/bin/caffeinate -i -s /opt/homebrew/bin/uv run python -m trading_bot.execution.paper_runner --auto 2>&1 | tee -a logs/paper_auto.log
