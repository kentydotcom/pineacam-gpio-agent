#!/usr/bin/env python3
"""PineaCam GPIO Agent - CPM Harness HTTP custom tools (stdlib only, 127.0.0.1:8793).

POST /gpio_set     {"target":"light|led|relay|B24", "action":"on|off|toggle|blink", "duration_s":0, "times":3}
POST /watch_arm    {"object":"person", "when":"appears|disappears|present|absent", "target":"light",
                    "action":"on|off|toggle|blink", "hold_s":10, "once":false, "detector":"auto|yolo|vlm"}
POST /watch_cancel {"rule_id": 1}   (omit or "all" -> cancel every rule)
POST /status       {}                -> outputs, armed rules, recent events
POST /look         {"object":"cup"}  -> is it in view right now?
GET  /health, GET /events
Debug: every POST accepts "debug_image_path" (look) / the env GPIOAGENT_FAKE_FRAME to replace the camera.
Harness POSTs the model-generated arguments as JSON; the plain-text response is read back to MiniCPM-o.
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load_env(path):
    try:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except OSError:
        pass


load_env(os.environ.get("GPIOAGENT_ENV", os.path.join(HERE, "gpioagent.env")))
import gpio_hw  # noqa: E402
import map_client  # noqa: E402

PORT = int(os.environ.get("GPIOAGENT_PORT", "8793"))
RUN = os.environ.get("GPIOAGENT_RUN_DIR", "/tmp/gpioagent")
VLM_MODEL = os.environ.get("GPIOAGENT_VLM_MODEL", "MiniCPM-V-4.7-1B")
INTERVAL = float(os.environ.get("GPIOAGENT_WATCH_INTERVAL", "1.0"))
VLM_INTERVAL = float(os.environ.get("GPIOAGENT_VLM_INTERVAL", "2.5"))
CAM_LOCK = "/tmp/pineacam-camera.lock"
FAKE = os.environ.get("GPIOAGENT_FAKE_FRAME", "")       # test hook: path of a JPEG (or a file containing a path)
COCO = set("""person bicycle car motorcycle airplane bus train truck boat traffic light fire hydrant stop sign parking meter
bench bird cat dog horse sheep cow elephant bear zebra giraffe backpack umbrella handbag tie suitcase frisbee skis snowboard
sports ball kite baseball bat baseball glove skateboard surfboard tennis racket bottle wine glass cup fork knife spoon bowl
banana apple sandwich orange broccoli carrot hot dog pizza donut cake chair couch potted plant bed dining table toilet tv laptop
mouse remote keyboard cell phone microwave oven toaster sink refrigerator book clock vase scissors teddy bear hair drier
toothbrush""".replace("\n", " ").split(" "))
MULTI = ["traffic light", "fire hydrant", "stop sign", "parking meter", "sports ball", "baseball bat", "baseball glove",
         "tennis racket", "wine glass", "hot dog", "potted plant", "dining table", "cell phone", "teddy bear", "hair drier"]
OBJ_SYN = {"someone": "person", "somebody": "person", "anyone": "person", "anybody": "person", "people": "person",
           "a person": "person", "man": "person", "woman": "person", "human": "person", "face": "person", "visitor": "person",
           "kid": "person", "child": "person", "人": "person", "有人": "person", "phone": "cell phone", "mobile": "cell phone",
           "smartphone": "cell phone", "手机": "cell phone", "mug": "cup", "杯子": "cup", "杯": "cup", "水杯": "cup",
           "瓶子": "bottle", "水瓶": "bottle", "猫": "cat", "狗": "dog", "书": "book", "椅子": "chair", "电脑": "laptop",
           "笔记本": "laptop", "键盘": "keyboard", "鼠标": "mouse", "苹果": "apple", "香蕉": "banana", "剪刀": "scissors",
           "television": "tv", "monitor": "tv", "sofa": "couch", "plant": "potted plant", "bag": "backpack"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def harness_running():
    return subprocess.run(["pgrep", "-x", "o5-harness-rs"], stdout=subprocess.DEVNULL).returncode == 0


def feeder_running():
    """A snapshot camera feeder (ours or a sibling project's) still owns the camera. Harness 1.1.7 exits within
    ~3 s when the o5 session fails (404) but leaves its camera feeder running, so check the feeder itself."""
    return subprocess.run(["pgrep", "-f", "feeder_camera_snap.py"], stdout=subprocess.DEVNULL).returncode == 0


def camera_owned_by_feeder():
    return harness_running() or feeder_running()


def live_snap_dir():
    """Snapshot dir of the camera feeder in the live Harness config. Our feeder uses /tmp/gpioagent; sibling
    PineaCam projects built on the same snapshot-feeder pattern use /tmp/<project> for /root/<project>/feeder."""
    try:
        p = json.load(open("/root/o5_config.json"))["device"].get("cameraFeederPath", "")
        parts = p.split("/")
        if p.startswith("/root/") and len(parts) > 3 and "snap" in parts[-1]:
            return "/tmp/" + parts[2]
    except Exception:
        pass
    return RUN


def norm_object(obj):
    o = (obj or "person").strip().lower()
    o = re.sub(r"^(a|an|the|any|some)\s+", "", o)
    if o not in COCO and o not in OBJ_SYN and o.endswith("s") and o[:-1] in COCO:
        o = o[:-1]
    if o in OBJ_SYN:
        return OBJ_SYN[o]
    if o in COCO or o in MULTI:
        return o
    for k, v in OBJ_SYN.items():
        if k in o:
            return v
    return o


# ---------------------------------------------------------------- camera
_snap_lock = threading.Lock()
_last_frame = {"jpeg": None, "at": 0.0, "src": None}


def grab_jpeg(max_age=0.3):
    with _snap_lock:
        if _last_frame["jpeg"] and time.time() - _last_frame["at"] < max_age:
            return _last_frame["jpeg"], _last_frame["src"]
        os.makedirs(RUN, exist_ok=True)
        snap_dir = live_snap_dir() if camera_owned_by_feeder() else RUN
        req, out = os.path.join(snap_dir, "snap.req"), os.path.join(snap_dir, "snap.jpg")
        fake = FAKE or (open(os.path.join(RUN, "fake_frame")).read().strip() if os.path.exists(os.path.join(RUN, "fake_frame")) else "")
        if fake:
            data, src = open(fake, "rb").read(), "fake:" + os.path.basename(fake)
        elif camera_owned_by_feeder():
            t0 = time.time()
            open(req, "w").write(str(t0))
            data = None
            while time.time() - t0 < 4:
                if not os.path.exists(req) and os.path.exists(out) and os.path.getmtime(out) >= t0 - 0.05:
                    data = open(out, "rb").read()
                    break
                time.sleep(0.05)
            if data is None:
                try:
                    os.remove(req)
                except OSError:
                    pass
                raise RuntimeError("camera snapshot timed out (Harness feeder dir %s): activate the GPIO Agent profile with scripts/activate.sh" % snap_dir)
            src = "harness_feeder"
        else:
            lf = open(CAM_LOCK, "a")
            t0 = time.time()
            while True:
                try:
                    fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.time() - t0 > 15:
                        lf.close()
                        raise RuntimeError("camera is busy (another program holds %s)" % CAM_LOCK)
                    time.sleep(0.3)
            try:
                r = subprocess.run([sys.executable, os.path.join(HERE, "snap_once.py"), out], capture_output=True, text=True, timeout=30)
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)
                lf.close()
            if r.returncode != 0:
                raise RuntimeError("standalone capture failed: " + (r.stderr or r.stdout)[-300:])
            data, src = open(out, "rb").read(), "standalone"
        _last_frame.update(jpeg=data, at=time.time(), src=src)
        return data, src


# ---------------------------------------------------------------- detectors
class Yolo:
    def __init__(self):
        self.p = None
        self.lock = threading.Lock()

    def detect(self, jpeg):
        with self.lock:
            if self.p is None or self.p.poll() is not None:
                log("starting YOLO11n NPU worker")
                self.p = subprocess.Popen([sys.executable, os.path.join(HERE, "detector_yolo.py")], stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, text=True, bufsize=1)
                hello = self.p.stdout.readline()
                if not hello:
                    self.p = None
                    raise RuntimeError("yolo worker failed to start")
            path = os.path.join(RUN, "detect.jpg")
            open(path, "wb").write(jpeg)
            self.p.stdin.write(path + "\n")
            self.p.stdin.flush()
            res = json.loads(self.p.stdout.readline() or "null")
            if not isinstance(res, list):
                raise RuntimeError("yolo error: %s" % res)
            return res

    def stop(self):
        with self.lock:
            if self.p and self.p.poll() is None:
                self.p.terminate()
            self.p = None


YOLO = Yolo()


def vlm_present(jpeg, obj):
    ans = map_client.chat_image(jpeg, "Look at this camera photo. Is there a %s clearly visible? Answer with one word: yes or no." % obj,
                                VLM_MODEL, max_tokens=8)
    a = (ans or "").strip().lower()
    return a.startswith("yes") or a.startswith("是") or a.startswith("有"), a[:40]


def detect(jpeg, obj, detector="auto"):
    """-> (present: bool, detail: str, detector_used)"""
    use_yolo = detector == "yolo" or (detector == "auto" and obj in COCO | set(MULTI))
    if use_yolo:
        try:
            dets = YOLO.detect(jpeg)
            hits = [d for d in dets if d["label"] == obj]
            seen = ", ".join(sorted({d["label"] for d in dets})) or "nothing"
            return bool(hits), "yolo sees: %s" % seen, "yolo"
        except Exception as e:
            log("yolo failed, using MiniCPM-V:", e)
    present, a = vlm_present(jpeg, obj)
    return present, "MiniCPM-V says: %s" % a, "vlm"


# ---------------------------------------------------------------- rules
RULES = {}
RLOCK = threading.Lock()
_next_id = [1]
_timers = {}
LAST_SEEN = {"detail": None, "at": 0}


def summary(r):
    act = {"on": "turn ON", "off": "turn OFF", "toggle": "toggle", "blink": "blink"}.get(r["action"], r["action"])
    hold = " for %ss" % int(r["hold_s"]) if r["hold_s"] and r["action"] in ("on", "blink") else ""
    return "when %s %s -> %s %s%s" % (r["object"], r["when"], act, r["target"], hold)


def publish():
    with RLOCK:
        rs = [{"id": r["id"], "summary": summary(r)} for r in RULES.values()]
    gpio_hw.set_extra(rules=rs)


def fire(r, detail):
    name = r["target"]
    if r["action"] == "blink":
        gpio_hw.set_output(name, "blink", times=r.get("times", 6))
    else:
        gpio_hw.set_output(name, r["action"])
    text = "#%d %s %s -> %s %s" % (r["id"], r["object"], r["when"], name, r["action"].upper())
    log("RULE FIRED", text, "|", detail)
    gpio_hw.set_extra(event={"at": time.time(), "text": text, "detail": detail})
    if r["hold_s"] and r["action"] == "on":
        old = _timers.pop(name, None)
        if old:
            old.cancel()
        t = threading.Timer(r["hold_s"], lambda: (gpio_hw.set_output(name, "off"),
                                                   gpio_hw.set_extra(event={"at": time.time(), "text": "%s OFF (timer)" % name})))
        t.daemon = True
        _timers[name] = t
        t.start()


def watcher():
    while True:
        with RLOCK:
            rules = list(RULES.values())
        if not rules:
            if YOLO.p is not None:
                YOLO.stop()
            time.sleep(0.5)
            continue
        t0 = time.time()
        try:
            jpeg, src = grab_jpeg(max_age=0)
        except Exception as e:
            log("watch: no frame:", e)
            time.sleep(2)
            continue
        cache = {}
        for r in rules:
            if r["detector_used"] == "vlm" and time.time() - r["last_check"] < VLM_INTERVAL:
                continue
            key = (r["object"], r["detector"])
            try:
                if key not in cache:
                    cache[key] = detect(jpeg, r["object"], r["detector"])
                present, detail, used = cache[key]
            except Exception as e:
                log("watch: detect failed:", e)
                continue
            r["last_check"], r["detector_used"] = time.time(), used
            LAST_SEEN.update(detail="%s (%s)" % (detail, src), at=time.time())
            r["hist"] = (r["hist"] + [present])[-r["confirm"]:]
            stable = r["hist"][-1] if len(r["hist"]) == r["confirm"] and len(set(r["hist"])) == 1 else None
            if stable is None:
                continue
            prev = r["state"]
            r["state"] = stable
            want = r["when"] in ("appears", "present")
            if r["when"] in ("appears", "disappears"):
                trig = prev is not None and prev != stable and stable == want
            else:
                trig = stable == want and time.time() - r["last_fire"] > r["cooldown_s"]
            if trig and time.time() - r["last_fire"] > 1.0:
                r["last_fire"] = time.time()
                r["fired"] += 1
                fire(r, detail)
                if r["once"]:
                    with RLOCK:
                        RULES.pop(r["id"], None)
                    publish()
        time.sleep(max(0.05, INTERVAL - (time.time() - t0)))


def watch_arm(a):
    obj = norm_object(a.get("object") or a.get("target_object"))
    when = (a.get("when") or "appears").lower()
    when = {"enters": "appears", "walks in": "appears", "comes in": "appears", "seen": "present", "visible": "present",
            "leaves": "disappears", "gone": "disappears", "出现": "appears", "离开": "disappears", "看到": "present"}.get(when, when)
    if when not in ("appears", "disappears", "present", "absent"):
        when = "appears"
    target, _ = gpio_hw.resolve(a.get("target") or "light")
    action = (a.get("action") or "on").lower()
    if action not in ("on", "off", "toggle", "blink"):
        action = "on"
    det = (a.get("detector") or "auto").lower()
    use_yolo = det == "yolo" or (det == "auto" and obj in COCO | set(MULTI))
    hold = float(a.get("hold_s") or 0)
    r = {"object": obj, "when": when, "target": target, "action": action, "hold_s": max(0.0, min(hold, 3600)),
         "once": bool(a.get("once", False)), "detector": det, "detector_used": "yolo" if use_yolo else "vlm",
         "confirm": 2 if use_yolo else 1, "cooldown_s": float(a.get("cooldown_s") or 8), "hist": [], "state": None,
         "last_check": 0.0, "last_fire": 0.0, "fired": 0, "times": int(a.get("times") or 6), "armed_at": time.time()}
    with RLOCK:
        r["id"] = _next_id[0]
        _next_id[0] += 1
        RULES[r["id"]] = r
    publish()
    eng = "on-board YOLO11n (NPU)" if use_yolo else "MiniCPM-V (%s)" % VLM_MODEL
    note = (" It fires on the change, so if a %s is already in view it waits until it leaves and comes back." % obj
            if when in ("appears", "disappears") else "")
    return ("Armed rule #%d: %s. Watching the camera with %s.%s Confirm this to the user in one short sentence."
            % (r["id"], summary(r), eng, note))


def watch_cancel(a):
    rid = a.get("rule_id")
    with RLOCK:
        if rid in (None, "", "all", 0, "0"):
            n = len(RULES)
            RULES.clear()
            msg = "Cancelled all %d watch rule(s)." % n
        else:
            try:
                rid = int(rid)
            except (TypeError, ValueError):
                return "Unknown rule id %r." % rid
            msg = "Cancelled rule #%d." % rid if RULES.pop(rid, None) else "No rule #%d is armed." % rid
    publish()
    return msg


def status_text():
    outs = gpio_hw.outputs()
    lines = ["Outputs: " + (", ".join("%s(%s)=%s" % (k, v["pin"], "ON" if v["on"] else "OFF") for k, v in outs.items()) or "all off (nothing switched yet)")]
    with RLOCK:
        rs = list(RULES.values())
    lines.append("Armed rules: " + ("; ".join("#%d %s (fired %d times, %s currently %s)" % (
        r["id"], summary(r), r["fired"], r["object"], {True: "in view", False: "not in view", None: "unknown"}[r["state"]]) for r in rs) or "none"))
    ev = gpio_hw.events()[-3:]
    if ev:
        lines.append("Recent events: " + "; ".join("%s at %s" % (e["text"], time.strftime("%H:%M:%S", time.localtime(e["at"]))) for e in ev))
    if LAST_SEEN["detail"]:
        lines.append("Last camera check: %s, %ds ago" % (LAST_SEEN["detail"], time.time() - LAST_SEEN["at"]))
    return "\n".join(lines)


def gpio_set(a):
    act = a.get("action") or "on"
    name, pin, on = gpio_hw.set_output(a.get("target") or "light", act, times=a.get("times") or 3)
    dur = float(a.get("duration_s") or 0)
    msg = "%s (pin %s) is now %s." % (name, pin, "BLINKING" if str(act).lower() in ("blink", "flash", "闪烁") else ("ON" if on else "OFF"))
    if dur > 0 and on:
        old = _timers.pop(name, None)
        if old:
            old.cancel()
        t = threading.Timer(min(dur, 3600), lambda: gpio_hw.set_output(name, "off"))
        t.daemon = True
        _timers[name] = t
        t.start()
        msg += " It will switch off in %d seconds." % dur
    gpio_hw.set_extra(event={"at": time.time(), "text": "%s %s (voice)" % (name, "ON" if on else "OFF")})
    return msg + " Tell the user in a few words."


def look(a):
    obj = norm_object(a.get("object"))
    if a.get("debug_image_path"):
        jpeg, src = open(a["debug_image_path"], "rb").read(), "file"
    else:
        jpeg, src = grab_jpeg()
    t0 = time.time()
    present, detail, used = detect(jpeg, obj, (a.get("detector") or "auto").lower())
    log("look %s -> %s (%s, %.1fs, %s)" % (obj, present, used, time.time() - t0, src))
    return "%s: %s in view right now (%s)." % (obj, "YES" if present else "NO", detail)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, text, ctype="text/plain; charset=utf-8"):
        body = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        log("http", fmt % args)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, json.dumps({"ok": True, "port": PORT, "credential": map_client.credential_mode(),
                                        "harness_running": harness_running(), "vlm_model": VLM_MODEL,
                                        "aliases": gpio_hw.ALIASES, "rules": len(RULES), "outputs": gpio_hw.outputs()}))
        elif self.path == "/events":
            self._send(200, json.dumps(gpio_hw.events(), ensure_ascii=False))
        else:
            self._send(404, "not found")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            a = json.loads(self.rfile.read(n) or b"{}") if n else {}
            routes = {"/gpio_set": gpio_set, "/watch_arm": watch_arm, "/watch_cancel": watch_cancel,
                      "/status": lambda _: status_text(), "/look": look}
            fn = routes.get(self.path)
            if fn is None:
                return self._send(404, "not found")
            self._send(200, fn(a))
        except Exception as e:
            log("error", self.path, repr(e))
            self._send(200, "Tool error: %s. Tell the user briefly what went wrong." % e)


if __name__ == "__main__":
    import signal
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    os.makedirs(RUN, exist_ok=True)
    gpio_hw.save_state()
    threading.Thread(target=watcher, daemon=True).start()
    log("gpioagent on 127.0.0.1:%d credential=%s aliases=%s" % (PORT, map_client.credential_mode(), gpio_hw.ALIASES))
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        YOLO.stop()
        gpio_hw.all_off()
        gpio_hw.release_user_led()
