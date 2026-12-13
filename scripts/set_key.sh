#!/usr/bin/env bash
# Store YOUR personal MAP API key on the board only (hidden input; never in the repo, shell history or chat).
#   BOARD=10.221.33.93 ./scripts/set_key.sh
# Writes MAP_API_KEY into /root/gpioagent/gpioagent.env (chmod 600) and rebuilds the profile so its
# foreground.apiKey uses it. If GPIO Agent is the live profile, run ./scripts/activate.sh again afterwards.
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
read -rsp "MAP personal API key (input hidden): " KEY; echo
[ -n "$KEY" ] || { echo "empty key"; exit 1; }
printf '%s' "$KEY" | ssh $SSH_OPTS "root@$BOARD" 'python3 -c "
import os, sys
key = sys.stdin.read().strip()
env = \"/root/gpioagent/gpioagent.env\"
lines = [l for l in open(env).read().splitlines() if not l.startswith(\"MAP_API_KEY=\")] if os.path.exists(env) else []
os.umask(0o077)
open(env, \"w\").write(\"\\n\".join([\"MAP_API_KEY=\" + key] + lines) + \"\\n\")
print(\"key stored (not printed)\")
" && python3 /root/gpioagent/build_profile.py && systemctl restart gpioagent && sleep 2 && curl -s http://127.0.0.1:8793/health; echo'
