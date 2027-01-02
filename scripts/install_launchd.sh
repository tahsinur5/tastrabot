#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BOT_LABEL="com.tastrabot.bot"
SYNC_LABEL="com.tastrabot.portfolio-sync"
LEGACY_SYNC_LABEL="com.tastrabot.ibkr-sync"
AGENTS_DIR="$HOME/Library/LaunchAgents"
LOG_DIR="$HOME/Library/Logs/tastrabot"

mkdir -p "$AGENTS_DIR" "$LOG_DIR"

install_agent() {
  local label="$1"
  local template="$2"
  local plist_path="$AGENTS_DIR/$label.plist"
  sed \
    -e "s|__ROOT_DIR__|$ROOT_DIR|g" \
    -e "s|__LOG_DIR__|$LOG_DIR|g" \
    "$template" > "$plist_path"
  plutil -lint "$plist_path"
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$plist_path"
  launchctl enable "gui/$(id -u)/$label"
}

# Remove the old IBKR-only sync agent replaced by the combined portfolio sync.
launchctl bootout "gui/$(id -u)/$LEGACY_SYNC_LABEL" 2>/dev/null || true
rm -f "$AGENTS_DIR/$LEGACY_SYNC_LABEL.plist"

install_agent \
  "$BOT_LABEL" \
  "$ROOT_DIR/scripts/launchd/$BOT_LABEL.plist.template"
launchctl kickstart -k "gui/$(id -u)/$BOT_LABEL"

install_agent \
  "$SYNC_LABEL" \
  "$ROOT_DIR/scripts/launchd/$SYNC_LABEL.plist.template"

echo "Installed and started $BOT_LABEL"
echo "Installed $SYNC_LABEL (runs daily at 23:30 local time, after US close)"
echo "Logs: $LOG_DIR/bot.out.log, $LOG_DIR/bot.err.log, $LOG_DIR/portfolio-sync.*.log"
