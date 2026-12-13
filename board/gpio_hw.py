"""GPIO / LED control for PineaCam GPIO Agent (stdlib only, Linux sysfs).

Targets (aliases are configurable in gpioagent.env):
  light  -> B25  on-board white illumination LED of the MaixCAM2 (works with NO wiring)
  led    -> A6   on-board user LED (kernel LED "sys-heartbeat"; we switch its trigger to none while used)
  relay  -> B29  PMOD pin for an external relay module / LED (see README wiring)
  any PMOD pin name such as "B24", "A31" also works.
Pin name -> sysfs number: bank A=0, B=32, C=64, D=96, plus the index (B25 -> 57).
Every change is written atomically to /tmp/gpioagent/state.json so the screen overlay can show it.
"""
import json
import os
import threading
import time

BANK = {"A": 0, "B": 32, "C": 64, "D": 96}
# PMOD pins that are free for GPIO. Excluded on purpose: A2 (blocked key pin on the header),
# A21/A22 (UART4, used by MaixPy comm protocol), A28/A29 (UART0 serial console).
SAFE_PINS = {"A0", "A1", "A4", "A8", "A9", "A30", "A31", "B0", "B1", "B2", "B3", "B18", "B19",
             "B20", "B21", "B22", "B24", "B25", "B29", "D2"}
USER_LED = "/sys/class/leds/sys-heartbeat"
STATE_DIR = os.environ.get("GPIOAGENT_RUN_DIR", "/tmp/gpioagent")
STATE_FILE = os.path.join(STATE_DIR, "state.json")

ALIASES = {
    "light": os.environ.get("GPIOAGENT_PIN_LIGHT", "B25"),
    "led": "A6",
    "relay": os.environ.get("GPIOAGENT_PIN_RELAY", "B29"),
}
SYNONYMS = {
    "lamp": "light", "lights": "light", "flash": "light", "flashlight": "light", "torch": "light",
    "illumination": "light", "灯": "light", "照明灯": "light", "补光灯": "light", "电灯": "light", "灯光": "light",
    "user led": "led", "status led": "led", "indicator": "led", "指示灯": "led", "小灯": "led", "led灯": "led",
    "switch": "relay", "fan": "relay", "plug": "relay", "继电器": "relay", "开关": "relay", "风扇": "relay",
    "external led": "relay", "外接灯": "relay",
}
ACTIVE_LOW = {x.strip().lower() for x in os.environ.get("GPIOAGENT_ACTIVE_LOW", "").split(",") if x.strip()}

_lock = threading.RLock()
_state = {}          # alias/pin -> {"pin":..., "on": bool, "at": ts}
_blinkers = {}       # pin -> threading.Event (stop flag)
_extra = {"rules": [], "events": []}


def resolve(target):
    """Return (display_name, pin_name) for a user target string, or raise ValueError."""
    t = (target or "light").strip().lower()
    t = SYNONYMS.get(t, t)
    for word, alias in SYNONYMS.items():
        if t not in ALIASES and word in t:
            t = alias
            break
    if t in ALIASES:
        return t, ALIASES[t].upper()
    p = t.upper().replace("GPIO", "").replace(" ", "")
    if p == "A6":
        return "led", "A6"
    if p in SAFE_PINS:
        for name, pin in ALIASES.items():
            if pin.upper() == p:
                return name, p
        return p, p
    raise ValueError("unknown target %r; use light, led, relay or a free PMOD pin like B24" % target)


def _num(pin):
    return BANK[pin[0]] + int(pin[1:])


def _w(path, val):
    with open(path, "w") as f:
        f.write(val)


def _set_raw(pin, on):
    if pin == "A6":                      # on-board user LED is a kernel LED device
        try:
            _w(USER_LED + "/trigger", "none")
        except OSError:
            pass
        _w(USER_LED + "/brightness", "255" if on else "0")
        return
    n = _num(pin)
    base = "/sys/class/gpio/gpio%d" % n
    if not os.path.isdir(base):
        _w("/sys/class/gpio/export", str(n))
        for _ in range(20):
            if os.path.exists(base + "/direction"):
                break
            time.sleep(0.02)
    level = on
    for name, p in ALIASES.items():
        if p.upper() == pin and name in ACTIVE_LOW:
            level = not on
    if pin.lower() in ACTIVE_LOW:
        level = not on
    try:
        if open(base + "/direction").read().strip() != "out":
            _w(base + "/direction", "high" if level else "low")   # glitch-free switch to output
    except OSError:
        _w(base + "/direction", "out")
    _w(base + "/value", "1" if level else "0")


def save_state():
    os.makedirs(STATE_DIR, exist_ok=True)
    with _lock:
        snap = {"outputs": {k: dict(v) for k, v in _state.items()},
                "rules": list(_extra["rules"]), "events": list(_extra["events"][-6:]), "at": time.time()}
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(snap, f)
    os.replace(tmp, STATE_FILE)


def set_extra(rules=None, event=None):
    with _lock:
        if rules is not None:
            _extra["rules"] = rules
        if event is not None:
            _extra["events"] = (_extra["events"] + [event])[-20:]
    save_state()


def events():
    with _lock:
        return list(_extra["events"])


def _stop_blink(pin):
    ev = _blinkers.pop(pin, None)
    if ev:
        ev.set()


def set_output(target, action, times=3, period=0.4):
    """action: on | off | toggle | blink. Returns (name, pin, new_on)."""
    name, pin = resolve(target)
    action = (action or "on").strip().lower()
    action = {"打开": "on", "开": "on", "开灯": "on", "关": "off", "关闭": "off", "关灯": "off",
              "1": "on", "0": "off", "true": "on", "false": "off", "high": "on", "low": "off",
              "flash": "blink", "闪": "blink", "闪烁": "blink", "switch": "toggle", "切换": "toggle"}.get(action, action)
    with _lock:
        _stop_blink(pin)
        cur = _state.get(name, {}).get("on", False)
        if action == "toggle":
            action = "off" if cur else "on"
        if action in ("on", "off"):
            on = action == "on"
            _set_raw(pin, on)
            _state[name] = {"pin": pin, "on": on, "at": time.time(), "mode": action}
        elif action == "blink":
            stop = threading.Event()
            _blinkers[pin] = stop
            _state[name] = {"pin": pin, "on": True, "at": time.time(), "mode": "blink"}
            threading.Thread(target=_blink, args=(name, pin, max(1, min(int(times or 3), 50)),
                                                  max(0.1, min(float(period or 0.4), 3.0)), stop), daemon=True).start()
        else:
            raise ValueError("action must be on, off, toggle or blink")
    save_state()
    return name, pin, _state[name]["on"]


def _blink(name, pin, times, period, stop):
    for _ in range(times):
        if stop.is_set():
            return
        _set_raw(pin, True)
        with _lock:
            _state[name].update(on=True)
        save_state()
        if stop.wait(period / 2):
            return
        _set_raw(pin, False)
        with _lock:
            _state[name].update(on=False)
        save_state()
        if stop.wait(period / 2):
            return
    with _lock:
        _blinkers.pop(pin, None)
        _state[name].update(on=False, mode="off", at=time.time())
    save_state()


def outputs():
    with _lock:
        return {k: dict(v) for k, v in _state.items()}


def all_off():
    with _lock:
        for name, st in list(_state.items()):
            try:
                _stop_blink(st["pin"])
                _set_raw(st["pin"], False)
                st.update(on=False, mode="off", at=time.time())
            except Exception:
                pass
    save_state()


def release_user_led():
    try:
        _w(USER_LED + "/trigger", "activity")
    except OSError:
        pass
