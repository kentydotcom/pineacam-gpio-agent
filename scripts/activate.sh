#!/usr/bin/env bash
# Make GPIO Agent the board's active CPM Harness profile, or put the previous one back.
#   BOARD=10.221.33.93 ./scripts/activate.sh               # back up live /root/o5_config.json, swap in GPIO Agent
#   BOARD=10.221.33.93 ./scripts/activate.sh --model o4.5  # same, with the MiniCPM-o-4.5-Realtime fallback
#   BOARD=10.221.33.93 ./scripts/activate.sh --no-overlay  # use the official display feeder (no status badge)
#   BOARD=10.221.33.93 ./scripts/activate.sh --restore     # restore the config that was live before activation
#   BOARD=10.221.33.93 ./scripts/activate.sh --status      # which profile is live now
# Exit O5 Harness on the board first (docs/03: Harness writes its settings back on exit), then start it again.
set -eo pipefail
[ -n "$BOARD" ] || { echo "set BOARD=<board ip>"; exit 1; }
MODE=activate; MODEL=o5; OVERLAY=1
while [ $# -gt 0 ]; do case "$1" in --restore) MODE=restore;; --status) MODE=status;; --model) MODEL="$2"; shift;; --no-overlay) OVERLAY=0;; *) echo "unknown arg $1"; exit 1;; esac; shift; done
ssh $SSH_OPTS "root@$BOARD" "MODE=$MODE MODEL=$MODEL OVERLAY=$OVERLAY python3 -" <<'PY'
import json, os, shutil, subprocess, sys, time
MODE, MODEL = os.environ["MODE"], os.environ["MODEL"]
LIVE, D = "/root/o5_config.json", "/root/gpioagent"
PROFILE, MARK = D + "/o5_config.gpioagent.json", D + "/last_backup"

ENV_FILES = ["/root/medlabel/medlabel.env", "/root/gpioagent/gpioagent.env",
             "/root/seeingeye/seeingeye.env", "/root/tutor/tutor.env"]


def board_key():
    """Personal MAP key stored on the board by any project's set_key.sh (never in the repo)."""
    for env in ENV_FILES:
        try:
            for line in open(env, encoding="utf-8"):
                if line.startswith("MAP_API_KEY="):
                    k = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if k:
                        return k
        except OSError:
            pass
    return ""


def carry_key(path=LIVE):
    """If the live config has an empty foreground.apiKey, fill it from the board-side env files."""
    try:
        c = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return
    fg = c.setdefault("foreground", {})
    if fg.get("apiKey"):
        return
    k = board_key()
    if not k:
        return
    fg["apiKey"] = k
    tmp = path + ".tmp"
    old = os.umask(0o077)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=2)
    os.umask(old)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    print("carried the personal MAP key from the board env files into foreground.apiKey")

def live_is_ours():
    try:
        return "/root/gpioagent/" in json.load(open(LIVE))["device"].get("cameraFeederPath", "")
    except Exception:
        return False
if MODE == "status":
    c = json.load(open(LIVE)) if os.path.exists(LIVE) else {}
    print("live profile:", "GPIO Agent" if live_is_ours() else (c.get("device", {}).get("cameraFeederPath") or "default/other"))
    print("model:", c.get("foreground", {}).get("endpoint"), "| custom tools:", [t["name"] for t in c.get("tools", {}).get("custom", {}).get("http", [])])
    print("last backup:", open(MARK).read().strip() if os.path.exists(MARK) else "none")
    sys.exit(0)
if subprocess.run(["pgrep", "-x", "o5-harness-rs"], stdout=subprocess.DEVNULL).returncode == 0:
    sys.exit("O5 Harness is running - exit it on the board's home screen first (docs/03), then re-run.")
os.makedirs(D + "/backups", exist_ok=True)
if MODE == "restore":
    if not os.path.exists(MARK):
        sys.exit("no backup recorded in " + MARK)
    bak = open(MARK).read().strip()
    if bak == "NONE":
        os.remove(LIVE); print("removed GPIO Agent config; Harness falls back to config.example.json")
    else:
        shutil.copy2(bak, LIVE); os.chmod(LIVE, 0o600); print("restored", bak, "->", LIVE)
        carry_key()
    os.remove(MARK)
    sys.exit(0)
subprocess.run([sys.executable, D + "/build_profile.py", "--model", MODEL] + ([] if os.environ.get("OVERLAY") == "1" else ["--no-overlay"]), check=True)
if not live_is_ours():
    if os.path.exists(LIVE):
        bak = D + "/backups/o5_config.%s.json" % time.strftime("%Y%m%d-%H%M%S")
        shutil.copy2(LIVE, bak); os.chmod(bak, 0o600)
    else:
        bak = "NONE"
    open(MARK, "w").write(bak + "\n")
    print("backup of previous live config:", bak)
else:
    print("GPIO Agent already live; keeping original backup", open(MARK).read().strip() if os.path.exists(MARK) else "")
shutil.copy2(PROFILE, LIVE); os.chmod(LIVE, 0o600)
print("GPIO Agent profile is live (model %s). Start O5 Harness on the board. Undo: activate.sh --restore" % MODEL)
PY
ssh $SSH_OPTS "root@$BOARD" 'systemctl is-active gpioagent >/dev/null || systemctl restart gpioagent; curl -s http://127.0.0.1:8793/health >/dev/null && echo "tool server OK on :8793"'
