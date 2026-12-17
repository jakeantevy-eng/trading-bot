#!/bin/bash
# Run as administrator (asks for the Mac password once). Installs the keep-awake job and wakes
# the Mac at 8:50 AM on weekdays. Undo: uninstall_keep_awake.sh
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p /usr/local/libexec
install -m 755 -o root -g wheel "$HERE/keep_awake.sh" /usr/local/libexec/tradingbot_keep_awake.sh
install -m 644 -o root -g wheel "$HERE/com.tradingbot.keepawake.plist" /Library/LaunchDaemons/com.tradingbot.keepawake.plist
launchctl bootout system/com.tradingbot.keepawake 2>/dev/null || true
launchctl bootstrap system /Library/LaunchDaemons/com.tradingbot.keepawake.plist
pmset repeat wakeorpoweron MTWRF 08:50:00
echo installed
