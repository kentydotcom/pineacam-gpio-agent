#!/usr/bin/env bash
# Exercise the GPIO Agent tools on the board from your computer (no Harness needed).
#   BOARD=10.221.33.93 ./scripts/test_tool.sh            # GPIO + live camera rule test
#   BOARD=10.221.33.93 ./scripts/test_tool.sh gpio       # GPIO only (blinks the on-board white light)
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
ssh $SSH_OPTS "root@$BOARD" "ONLY=${1:-all} bash -s" <<'SH'
P() { echo "> POST $1 $2"; curl -s -X POST "http://127.0.0.1:8793$1" -H 'Content-Type: application/json' -d "$2"; echo; }
curl -s http://127.0.0.1:8793/health; echo
P /gpio_set '{"target":"light","action":"on"}'; sleep 1
P /gpio_set '{"target":"灯","action":"off"}'
P /gpio_set '{"target":"led","action":"blink","times":4}'; sleep 2
P /gpio_set '{"target":"relay","action":"toggle"}'; P /gpio_set '{"target":"relay","action":"off"}'
[ "$ONLY" = gpio ] && exit 0
P /look '{"object":"person"}'
P /watch_arm '{"object":"someone","when":"appears","target":"light","action":"on","hold_s":10}'
P /status '{}'
echo "Rule armed - walk into / out of view for ~20 s ..."; sleep 20
P /status '{}'
P /watch_cancel '{}'
SH
