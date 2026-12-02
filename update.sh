#!/usr/bin/env bash
# Auto-update: pull from GitHub and, if there is new code, restart the bot.
# The bot must run as the systemd service (Restart=always brings it back up).
set -e
cd "$(dirname "$(readlink -f "$0")")"
old=$(git rev-parse HEAD)
git pull -q --ff-only
new=$(git rev-parse HEAD)
[ "$old" = "$new" ] && exit 0
if git diff --name-only "$old" "$new" | grep -q '^requirements.txt$'; then
  .venv/bin/pip install -q -r requirements.txt
fi
pkill -f "$PWD/.venv/bin/python bot.py" || true
echo "$(date '+%F %T') updated ${old:0:7} -> ${new:0:7}"
