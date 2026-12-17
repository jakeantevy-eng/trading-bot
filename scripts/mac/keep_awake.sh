#!/bin/bash
# Paper trading bot (fake money). Runs every minute as an Apple background job (installed by
# install_keep_awake.sh). Keeps the Mac awake on weekdays 8:50 AM-4:05 PM New York time while
# plugged in, even with the lid closed. On battery it allows sleep after a 5-minute grace, so
# the bot has time to notice the battery and sell everything first. Mac only: a cloud server
# never sleeps, so this file is not needed there.
# Test without changing anything: DRY=1 DOW=4 HM=1000 AC=1 ./keep_awake.sh
STATE=${STATE:-/var/tmp/tradingbot_battery_since}
DOW=${DOW:-$(TZ=America/New_York date +%u)}   # 1=Monday ... 7=Sunday
HM=${HM:-$(TZ=America/New_York date +%H%M)}
if [ -z "$AC" ]; then /usr/bin/pmset -g batt | grep -q "AC Power" && AC=1 || AC=0; fi
want=0
if [ "$DOW" -le 5 ] && [ "$((10#$HM))" -ge 850 ] && [ "$((10#$HM))" -lt 1605 ]; then
  if [ "$AC" = 1 ]; then
    rm -f "$STATE"; want=1
  else
    [ -f "$STATE" ] || date +%s > "$STATE"
    [ $(( $(date +%s) - $(cat "$STATE") )) -lt 300 ] && want=1
  fi
else
  rm -f "$STATE"
fi
if [ -n "$DRY" ]; then echo "keep awake: $want"; exit 0; fi
cur=$(/usr/bin/pmset -g | awk '/SleepDisabled/{print $2}')
if [ "$cur" != "$want" ]; then
  /usr/bin/pmset -a disablesleep "$want"
  echo "$(date '+%Y-%m-%d %H:%M') sleep blocked: $want (weekday $DOW, $HM, plugged in: $AC)" >> /var/log/tradingbot_keep_awake.log
fi
