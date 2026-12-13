#!/usr/bin/env python3
"""Camera feeder for CPM Harness with an on-demand snapshot hook (PineaCam GPIO Agent).

CPM Harness owns the camera while it runs (only one program may open it, see docs/04).
Harness lets you supply your own camera feeder via device.cameraFeederPath in /root/o5_config.json.
This feeder speaks the stdout protocol Harness expects:

    stdout: [u32 LE len][len bytes RGB888 w*h*3]   (args: [width height] [--fps N] [--hmirror] [--vflip])

and additionally, when /tmp/gpioagent/snap.req exists, writes the current frame as a JPEG to
/tmp/gpioagent/snap.jpg (atomic rename) and removes the request file. The gpioagent watch rules use
this to look at the scene without fighting Harness for the camera.
"""
import os
import signal
import struct
import sys
import time

# libmaix native logs go to fd 1; move the frame pipe to a spare fd before importing maix.
PIPE = os.dup(1)
os.dup2(os.open("/dev/null", os.O_WRONLY), 1)

from maix import camera, image  # noqa: E402
from maix._maix.camera import AeMode  # noqa: E402

SNAP_DIR = os.environ.get("GPIOAGENT_SNAP_DIR", "/tmp/gpioagent")
REQ = os.path.join(SNAP_DIR, "snap.req")
OUT = os.path.join(SNAP_DIR, "snap.jpg")
QUALITY = int(os.environ.get("GPIOAGENT_SNAP_QUALITY", "85"))

args = sys.argv[1:]
W, H = 512, 384
if len(args) >= 2 and args[0].isdigit():
    W, H = int(args[0]), int(args[1])
    args = args[2:]
FPS = 30
if "--fps" in args:
    FPS = int(args[args.index("--fps") + 1])

cam = camera.Camera(W, H, image.Format.FMT_RGB888)
cam.set_fps(FPS)            # constructor fps is ignored on this board
cam.exp_mode(AeMode.Auto)   # set_fps switches exposure to manual; restore auto
if "--hmirror" in args:
    cam.hmirror(1)
if "--vflip" in args:
    cam.vflip(1)

os.makedirs(SNAP_DIR, exist_ok=True)


def _stop(*_):
    raise KeyboardInterrupt  # always reach cam.close() below; an unclosed camera needs a reboot (docs/04)


signal.signal(signal.SIGTERM, _stop)
signal.signal(signal.SIGHUP, _stop)
out = os.fdopen(PIPE, "wb", buffering=0)
last_check = 0.0
try:
    while True:
        img = cam.read(block=False)
        if img is None:
            time.sleep(0.005)
            continue
        now = time.time()
        if now - last_check > 0.1:
            last_check = now
            if os.path.exists(REQ):
                try:
                    tmp = OUT + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(img.to_jpeg(QUALITY).to_bytes())
                    os.replace(tmp, OUT)
                finally:
                    try:
                        os.remove(REQ)
                    except OSError:
                        pass
        data = img.to_bytes()
        out.write(struct.pack("<I", len(data)))
        out.write(data)
        out.flush()
except (BrokenPipeError, KeyboardInterrupt):
    pass
finally:
    try:
        cam.close()
    except Exception:
        pass
