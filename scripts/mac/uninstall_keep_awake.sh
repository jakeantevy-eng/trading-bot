#!/bin/bash
# Run as administrator. Removes the keep-awake job and lets the Mac sleep normally again.
launchctl bootout system/com.tradingbot.keepawake 2>/dev/null || true
rm -f /Library/LaunchDaemons/com.tradingbot.keepawake.plist /usr/local/libexec/tradingbot_keep_awake.sh
pmset -a disablesleep 0
echo removed
