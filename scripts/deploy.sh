#!/usr/bin/env bash
# Run on your computer (same Wi-Fi as the board):  BOARD=10.221.33.93 ./scripts/deploy.sh
# Copies board/ to /root/gpioagent, installs + starts the gpioagent systemd service (port 8793) and builds the
# Harness profile. It does NOT change the live /root/o5_config.json (use scripts/activate.sh for that).
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
SSH="ssh $SSH_OPTS root@$BOARD"
cd "$(dirname "$0")/.."
$SSH 'mkdir -p /root/gpioagent && chmod 700 /root/gpioagent'
scp -q $SSH_OPTS board/*.py board/harness_tools.json board/gpioagent.service board/gpioagent.env.example "root@$BOARD:/root/gpioagent/"
$SSH 'cd /root/gpioagent && { [ -f gpioagent.env ] || { cp gpioagent.env.example gpioagent.env; chmod 600 gpioagent.env; }; }
cp gpioagent.service /etc/systemd/system/gpioagent.service && systemctl daemon-reload && systemctl enable -q gpioagent.service && systemctl restart gpioagent.service
python3 /root/gpioagent/build_profile.py ${GPIOAGENT_MODEL:+--model $GPIOAGENT_MODEL}
sleep 2; curl -s http://127.0.0.1:8793/health; echo'
echo "Deployed. To make GPIO Agent the active voice agent: exit O5 Harness on the board, then BOARD=$BOARD ./scripts/activate.sh"
