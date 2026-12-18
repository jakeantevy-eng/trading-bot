#!/bin/zsh
# Swift & Steady Capital home app: double-click to open it in the browser (paper money, read-only).
# A copy lives on the Desktop as "Trading Dashboard.command". Close this window to stop it.
cd "$HOME/Documents/trading-bot" || exit 1
if /usr/bin/curl -s -o /dev/null http://localhost:8501; then
  /usr/bin/open http://localhost:8501   # already running: just show it
  exit 0
fi
echo "Starting Swift & Steady Capital (paper money, read-only)... it opens in your browser."
echo "Leave this window open while you use it; close it to stop the dashboard."
( for i in {1..60}; do /usr/bin/curl -s -o /dev/null http://localhost:8501 && { /usr/bin/open http://localhost:8501; break; }; sleep 1; done ) &
/opt/homebrew/bin/uv run --group dashboard streamlit run src/trading_bot/dashboard/app.py
