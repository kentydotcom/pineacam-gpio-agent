#!/usr/bin/env python3
"""On-board NPU object detector worker (YOLO11n, 80 COCO classes) for the watch rules.
Protocol: one JPEG path per stdin line -> one JSON line on stdout: [{"label","score","x","y","w","h"}, ...].
Started lazily by gpioagent_server.py only while a rule needs it; it never opens the camera.
"""
import json
import os
import sys

PIPE = os.dup(1)
os.dup2(os.open("/dev/null", os.O_WRONLY), 1)      # libmaix logs go to fd 1; keep protocol clean
from maix import image, nn  # noqa: E402

MODEL = os.environ.get("GPIOAGENT_YOLO_MODEL", "/root/models/yolo11n.mud")
CONF = float(os.environ.get("GPIOAGENT_YOLO_CONF", "0.45"))
det = nn.YOLO11(model=MODEL, dual_buff=False)
out = os.fdopen(PIPE, "w", buffering=1)
out.write(json.dumps({"ready": True, "labels": len(det.labels)}) + "\n")
for line in sys.stdin:
    path = line.strip()
    try:
        img = image.load(path, image.Format.FMT_RGB888)
        objs = det.detect(img, conf_th=CONF, iou_th=0.45)
        res = [{"label": det.labels[o.class_id], "score": round(float(o.score), 2), "x": o.x, "y": o.y, "w": o.w, "h": o.h}
               for o in objs]
        del img
    except Exception as e:
        res = {"error": repr(e)}
    out.write(json.dumps(res) + "\n")
