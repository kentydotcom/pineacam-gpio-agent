#!/usr/bin/env python3
"""Display feeder for CPM Harness with a GPIO status overlay (PineaCam GPIO Agent).

Same stdin protocol as the official feeder_display.py ([u32 LE len][RGB888 640x480]), set through
device.displayFeederPath. Before showing each frame it draws a badge with the live light/LED/relay state,
the armed watch rules and the last fired event, read from /tmp/gpioagent/state.json. That way the demo
shows the "light" even with nothing wired to the PMOD header.
  test without a screen:  python3 feeder_display_overlay.py --render /tmp/gpioagent/overlay_test.jpg
"""
import json
import os
import signal
import struct
import sys
import time

from maix import image

W, H = 640, 480
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(args) >= 2:
    W, H = int(args[0]), int(args[1])
STATE = os.path.join(os.environ.get("GPIOAGENT_RUN_DIR", "/tmp/gpioagent"), "state.json")
_running = True
_cache = {"mtime": 0, "state": {}, "checked": 0}


def _stop(*_):
    global _running
    _running = False


signal.signal(signal.SIGTERM, _stop)
signal.signal(signal.SIGINT, _stop)


def state():
    now = time.time()
    if now - _cache["checked"] > 0.2:
        _cache["checked"] = now
        try:
            m = os.path.getmtime(STATE)
            if m != _cache["mtime"]:
                _cache["state"] = json.load(open(STATE))
                _cache["mtime"] = m
        except (OSError, ValueError):
            pass
    return _cache["state"]


C = image.Color.from_rgb
GREEN, GREY, YELLOW, WHITE, BLACK, RED = C(40, 200, 80), C(70, 70, 70), C(255, 200, 0), C(255, 255, 255), C(0, 0, 0), C(220, 50, 50)


def draw(img, st):
    outs = st.get("outputs", {})
    x = W - 170
    y = 8
    for name in ("light", "led", "relay"):
        o = outs.get(name)
        if o is None and name != "light":
            continue
        on = bool(o and o.get("on"))
        img.draw_rect(x, y, 162, 34, GREEN if on else GREY, -1)
        if on and name == "light":
            img.draw_circle(x + 18, y + 17, 11, YELLOW, -1)
        else:
            img.draw_circle(x + 18, y + 17, 11, BLACK, 2)
        img.draw_string(x + 36, y + 8, "%s %s" % (name.upper(), "ON" if on else "OFF"), WHITE, scale=1.4)
        y += 40
    for o_name, o in outs.items():
        if o_name in ("light", "led", "relay"):
            continue
        on = bool(o.get("on"))
        img.draw_rect(x, y, 162, 28, GREEN if on else GREY, -1)
        img.draw_string(x + 8, y + 6, "%s %s" % (o_name, "ON" if on else "OFF"), WHITE, scale=1.2)
        y += 32
    rules = st.get("rules", [])
    if rules:
        img.draw_rect(8, H - 34 - 26 * (len(rules[:3]) - 1), 420, 26 * len(rules[:3]) + 6, BLACK, -1)
        for i, r in enumerate(rules[:3]):
            img.draw_string(14, H - 30 - 26 * (len(rules[:3]) - 1 - i), "WATCH #%s: %s" % (r.get("id"), r.get("summary", ""))[:46], YELLOW, scale=1.2)
    ev = (st.get("events") or [None])[-1]
    if ev and time.time() - ev.get("at", 0) < 4:
        img.draw_rect(8, 8, W - 190, 40, RED, -1)
        img.draw_string(16, 18, ev.get("text", "")[:34], WHITE, scale=1.5)
    return img


def main():
    from maix import display
    disp = display.Display(width=W, height=H)
    frame_len = W * H * 3
    raw = sys.stdin.buffer
    try:
        while _running:
            hdr = raw.read(4)
            if not hdr or len(hdr) < 4:
                break
            (ln,) = struct.unpack("<I", hdr)
            if ln != frame_len:
                remain = ln
                while remain > 0:
                    chunk = raw.read(min(remain, 1 << 20))
                    if not chunk:
                        return
                    remain -= len(chunk)
                continue
            data = raw.read(ln)
            if len(data) < ln:
                break
            try:
                img = image.from_bytes(W, H, image.Format.FMT_RGB888, data, copy=True)
                try:
                    draw(img, state())
                except Exception as e:  # never lose the picture because of the overlay
                    print("[overlay] draw failed: %r" % e, file=sys.stderr, flush=True)
                disp.show(img)
            except BrokenPipeError:
                break
            except Exception as e:
                print("[overlay] show failed: %r" % e, file=sys.stderr, flush=True)
    finally:
        try:
            disp.close()
        except Exception:
            pass


if __name__ == "__main__":
    if "--render" in sys.argv:
        out = sys.argv[sys.argv.index("--render") + 1]
        img = image.Image(W, H, image.Format.FMT_RGB888)
        img.draw_rect(0, 0, W, H, C(30, 60, 90), -1)
        draw(img, state()).save(out)
        print("rendered", out)
    else:
        main()
