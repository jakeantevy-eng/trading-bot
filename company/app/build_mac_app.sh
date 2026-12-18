#!/bin/zsh
# data: rebuilds "Swift & Steady.app" (run it after any change to the starter, icon or name).
# The app runs the code straight from this bot folder, so ordinary code changes need no rebuild.
# Usage: company/app/build_mac_app.sh            (build + install in /Applications)
#        company/app/build_mac_app.sh --first-time (also Dock, Desktop alias, daily posts job)
set -euo pipefail
BOT="$(cd "$(dirname "$0")/../.." && pwd)"
APPS="/Applications"; [[ -w "$APPS" ]] || { APPS="$HOME/Applications"; mkdir -p "$APPS"; echo "Note: /Applications needs a password, using $APPS"; }
APP="$APPS/Swift & Steady.app"
PYHOME="$(cd "$(dirname "$(readlink "$BOT/.venv/bin/python")")/.." && pwd)"
PYLIB="$PYHOME/lib/libpython3.12.dylib"
[[ -f "$PYLIB" ]] || { echo "libpython not found at $PYLIB"; exit 1; }
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

echo "1/4 starter"
clang -O2 -Wall -DBOT="\"$BOT\"" -DPYLIB="\"$PYLIB\"" -DHOMEDIR="\"$HOME\"" \
  -o "$TMP/SwiftSteady" "$BOT/company/app/launcher.c"

echo "2/4 icon (from company/brand/mark.png)"
SET="$TMP/AppIcon.iconset"; mkdir -p "$SET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$BOT/company/brand/mark.png" --out "$SET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$BOT/company/brand/mark.png" --out "$SET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$SET" -o "$TMP/AppIcon.icns"

echo "3/4 bundle: $APP"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$TMP/SwiftSteady" "$APP/Contents/MacOS/SwiftSteady"
cp "$TMP/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
 <key>CFBundleName</key><string>Swift &amp; Steady</string>
 <key>CFBundleDisplayName</key><string>Swift &amp; Steady</string>
 <key>CFBundleIdentifier</key><string>com.jake.swiftsteady</string>
 <key>CFBundleExecutable</key><string>SwiftSteady</string>
 <key>CFBundleIconFile</key><string>AppIcon</string>
 <key>CFBundlePackageType</key><string>APPL</string>
 <key>CFBundleShortVersionString</key><string>1.0</string>
 <key>CFBundleVersion</key><string>1</string>
 <key>LSMinimumSystemVersion</key><string>12.0</string>
 <key>LSApplicationCategoryType</key><string>public.app-category.finance</string>
 <key>NSHighResolutionCapable</key><true/>
 <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
codesign --force --deep -s - "$APP" >/dev/null 2>&1 || true
touch "$APP"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" >/dev/null 2>&1 || true

echo "4/4 daily team posts (launchd, weekdays 4:20 PM, Fri 4:30 PM, Sat 9:00 AM)"
PL="$HOME/Library/LaunchAgents/com.jake.swiftsteady.daily.plist"
mkdir -p "$BOT/logs"
cat > "$PL" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
 <key>Label</key><string>com.jake.swiftsteady.daily</string>
 <key>ProgramArguments</key><array><string>$BOT/.venv/bin/python</string><string>-m</string><string>trading_bot.app.daily_posts</string></array>
 <key>WorkingDirectory</key><string>$BOT</string>
 <key>EnvironmentVariables</key><dict><key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
 <key>StartCalendarInterval</key><array>
  <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>16</integer><key>Minute</key><integer>20</integer></dict>
  <dict><key>Weekday</key><integer>2</integer><key>Hour</key><integer>16</integer><key>Minute</key><integer>20</integer></dict>
  <dict><key>Weekday</key><integer>3</integer><key>Hour</key><integer>16</integer><key>Minute</key><integer>20</integer></dict>
  <dict><key>Weekday</key><integer>4</integer><key>Hour</key><integer>16</integer><key>Minute</key><integer>20</integer></dict>
  <dict><key>Weekday</key><integer>5</integer><key>Hour</key><integer>16</integer><key>Minute</key><integer>20</integer></dict>
  <dict><key>Weekday</key><integer>5</integer><key>Hour</key><integer>16</integer><key>Minute</key><integer>30</integer></dict>
  <dict><key>Weekday</key><integer>6</integer><key>Hour</key><integer>9</integer><key>Minute</key><integer>0</integer></dict>
 </array>
 <key>StandardOutPath</key><string>$BOT/logs/daily_posts.log</string>
 <key>StandardErrorPath</key><string>$BOT/logs/daily_posts.log</string>
</dict></plist>
PLIST
launchctl bootout "gui/$(id -u)/com.jake.swiftsteady.daily" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PL"

if [[ "${1:-}" == "--first-time" ]]; then
  echo "Dock"
  DOCK="$(defaults read com.apple.dock persistent-apps)"
  if [[ "$DOCK" != *"Swift%20&%20Steady.app"* && "$DOCK" != *"Swift%20%26%20Steady.app"* ]]; then
    URL="file://${APP// /%20}/"; URL="${URL//&/&amp;}"
    defaults write com.apple.dock persistent-apps -array-add "<dict><key>tile-data</key><dict><key>file-data</key><dict><key>_CFURLString</key><string>$URL</string><key>_CFURLStringType</key><integer>15</integer></dict></dict></dict>"
    killall Dock
  fi
  echo "Desktop"
  mkdir -p "$BOT/legacy"
  [[ -e "$HOME/Desktop/Trading Dashboard.command" ]] && mv "$HOME/Desktop/Trading Dashboard.command" "$BOT/legacy/"
  if [[ ! -e "$HOME/Desktop/Swift & Steady" ]]; then
    osascript -e "tell application \"Finder\" to set a to make alias file to (POSIX file \"$APP\") at (POSIX file \"$HOME/Desktop\")" \
              -e 'tell application "Finder" to set name of a to "Swift & Steady"' >/dev/null 2>&1 \
      || ln -s "$APP" "$HOME/Desktop/Swift & Steady"
  fi
fi
echo "Done: $APP"
