#!/usr/bin/env python3
"""Run ON THE BOARD. Builds the GPIO Agent Harness profile WITHOUT touching the live config:

  python3 /root/gpioagent/build_profile.py [--model o5|o4.5] [--no-overlay]   -> /root/gpioagent/o5_config.gpioagent.json

Follows docs/03: starts from a fresh copy of the official config.example.json (never a partial file), keeps
protocolVersion "5" and omniMode "video", then adds the persona, the 5 HTTP tools, our camera feeder (snapshot
hook) and our display feeder (status overlay). Realtime model: o5 = minicpm-o5-realtime (default, what the
docs require); o4.5 = MiniCPM-o-4.5-Realtime fallback (only if your binding lacks o5 access; not officially
supported as a Harness foreground). Can also be set with GPIOAGENT_REALTIME_MODEL=<model id>.
foreground.apiKey is filled only from MAP_API_KEY in /root/gpioagent/gpioagent.env (empty -> QR binding).
"""
import json
import os
import sys

HARNESS = "/maixapp/modelbest/current/apps/map_omni_cam2"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "o5_config.gpioagent.json")
MODELS = {"o5": "minicpm-o5-realtime", "o4.5": "MiniCPM-o-4.5-Realtime"}


def env_key():
    try:
        for line in open(os.path.join(HERE, "gpioagent.env"), encoding="utf-8"):
            if line.startswith("MAP_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def main():
    model = os.environ.get("GPIOAGENT_REALTIME_MODEL", "")
    if "--model" in sys.argv:
        model = sys.argv[sys.argv.index("--model") + 1]
    model = MODELS.get(model or "o5", model)
    cfg = json.load(open(os.path.join(HARNESS, "config.example.json"), encoding="utf-8"))
    tools = json.load(open(os.path.join(HERE, "harness_tools.json"), encoding="utf-8"))
    fg = cfg["foreground"]
    fg["endpoint"] = "wss://api.modelbest.cn/v1/realtime?model=" + model
    fg["apiKey"] = env_key()
    fg["taskPrompt"] = tools["taskPrompt"]
    fg["mode"] = "omni"                      # o5 also sees the camera
    fg["protocolVersion"] = "5"
    fg["omniMode"] = "video"
    fg["autoStartSession"] = False
    cfg["audio"]["outputVolume"] = int(os.environ.get("GPIOAGENT_VOLUME", "50"))
    cfg["device"]["cameraFeederPath"] = os.path.join(HERE, "feeder_camera_snap.py")
    if os.environ.get("GPIOAGENT_OVERLAY", "1") == "1" and "--no-overlay" not in sys.argv:
        cfg["device"]["displayFeederPath"] = os.path.join(HERE, "feeder_display_overlay.py")
    cfg["tools"]["custom"]["http"] = tools["http"]
    old = os.umask(0o077)
    with open(OUT + ".tmp", "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.umask(old)
    os.replace(OUT + ".tmp", OUT)
    print("built %s: model=%s tools=%d apiKey=%s" % (OUT, model, len(tools["http"]), "personal" if fg["apiKey"] else "QR binding"))


if __name__ == "__main__":
    main()
