#!/usr/bin/env python3
"""Standalone capture, used only when CPM Harness is NOT running: python3 snap_once.py out.jpg [w h]
Follows docs/04: PID in /maixapp/modelbest/run/busy while the camera is open, camera close()d before
any model request. The caller (gpioagent_server.py) holds /tmp/pineacam-camera.lock around this.
"""
import os
import sys
import time

BUSY = "/maixapp/modelbest/run/busy"
out_path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/gpioagent/snap.jpg"
W, H = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (640, 480)
wrote_busy = False
if not os.path.exists(BUSY):
    try:
        with open(BUSY, "w") as f:
            f.write(str(os.getpid()))
        wrote_busy = True
    except OSError:
        pass
try:
    from maix import camera, image
    cam = camera.Camera(W, H, image.Format.FMT_RGB888)
    try:
        img, n, t0 = None, 0, time.time()
        while time.time() - t0 < 3 and n < 10:      # let auto-exposure settle
            f = cam.read()
            if f is not None:
                img, n = f, n + 1
        if img is None:
            sys.exit("no frame")
        data = img.to_jpeg(90).to_bytes()
    finally:
        cam.close()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, out_path)
    print(out_path, len(data))
finally:
    if wrote_busy:
        try:
            if open(BUSY).read().strip() == str(os.getpid()):
                os.remove(BUSY)
        except OSError:
            pass
