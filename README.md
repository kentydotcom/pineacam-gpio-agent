<!--KL-SHOWCASE-->
# 🌲 PineaCam GPIO Agent · 松果开关 (Pine Switch)

![MaixCAM2](https://img.shields.io/badge/board-Sipeed%20MaixCAM2%20(AX630C)-2ea44f) ![Model](https://img.shields.io/badge/voice-MiniCPM--o%205-6f42c1) ![Vision](https://img.shields.io/badge/vision-YOLO11n%20%2B%20MiniCPM--V--4.7--1B-0969da) ![Hackathon](https://img.shields.io/badge/OpenBMB%20PineaCam%20hackathon-13%20Dec%202026-orange) ![License](https://img.shields.io/badge/code-MIT-blue) ![No keys](https://img.shields.io/badge/API%20keys%20in%20repo-none-brightgreen)

> **Talk to the camera, and it switches real things on and off.**

A physical-world voice agent for the OpenBMB **PineaCam (松果CAM)** hackathon:
you say *"turn on the light when someone walks in"*, *"flash the LED if you see a cup"* or *"switch the relay off now"*, and
MiniCPM-o 5 (running in CPM Harness on the board) calls our custom HTTP tools. They switch GPIO pins on the MaixCAM2 PMOD
header straight away, or arm a **camera watch rule** that checks snapshots (on-board YOLO11n on the NPU, or MiniCPM-V for
anything that is not a COCO class) and fires the GPIO action when the object appears or leaves.
Works with **no wiring**: the default target is the board's own white illumination LED, and a status overlay on the 2.4"
touchscreen shows LIGHT / LED / RELAY state, armed rules and every rule that fires.

**Kent G Lau** (solo) · OpenBMB / ModelBest PineaCam hackathon, 13 Dec 2026 · [MIT License](LICENSE)

**Landing page:** [site/](site/) (static page, Fly.io app `pineacam-gpio-agent-kl`; live at <https://pineacam-gpio-agent-kl.fly.dev>, see [Landing page](#landing-page-flyio)) · **Demo script:** [DEMO_SCRIPT.md](DEMO_SCRIPT.md) · **Video fallback:** [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md)

## 中文简介

**松果开关**：对着 PineaCam 说话，它就去开关真实的东西。例如"开灯"、"有人进来就把灯打开十秒"、"看到杯子就闪一下指示灯"。
语音由 MiniCPM-o 5（CPM Harness）理解并调用我们的 HTTP 工具（板上 8793 端口），工具直接控制 MaixCAM2 的 GPIO，
或设置"摄像头监视规则"：板载 YOLO11n（NPU）本地检测，COCO 之外的物体交给 MiniCPM-V-4.7-1B。
**无需接线**也能演示：默认目标是板载白色补光灯和用户指示灯，2.4 寸屏幕会显示 LIGHT / LED / RELAY 状态、已设置的规则和刚触发的规则。
**诚实说明**：今天 `minicpm-o5-realtime` 对我们的密钥返回 404，语音整链未能实机跑通；工具层、GPIO、YOLO 与 MiniCPM-V 检查已在真机上验证（见下文状态表）。

## At a glance

| | |
|---|---|
| **Problem** | Smart-home switches need an app, a hub or a cloud account. A camera that sees *and* hears has no direct way to act on the room. |
| **Solution** | One AI camera board: voice in, vision in, GPIO out. A language model turns a sentence into a tool call; the board does the rest locally. |
| **Voice model** | MiniCPM-o 5 (`minicpm-o5-realtime`) through CPM Harness |
| **Vision** | YOLO11n on the AX630C NPU (no cloud call per frame), MiniCPM-V-4.7-1B for non-COCO objects |
| **Outputs** | B25 white light · A6 user LED · B29 relay or external LED · any free PMOD pin |
| **Keys in repo** | None |

## Features

- 🗣️ **Voice to hardware.** "开灯", "flash the LED three times", "switch the relay off now" become `gpio_set` calls.
- 👀 **Camera watch rules.** "When someone walks in, turn the light on for ten seconds" arms a rule that fires on *appears / disappears / present / absent*.
- ⚡ **Local first.** YOLO11n runs on the NPU; MiniCPM-V is called only for objects outside the 80 COCO classes.
- 🖥️ **See the state.** Touchscreen overlay shows LIGHT / LED / RELAY, armed rules and the last fired event, even with nothing wired.
- 🔌 **No wiring needed.** Targets `light` (B25) and `led` (A6) are on the board. `relay` (B29) is an optional external module.
- 🛡️ **Safe pins.** Key pins, UART4 and the serial console are refused. Everything is 3.3 V logic.
- 🔑 **Keys stay on the board.** Git-ignored env file, never in the repo.

![System architecture](docs/img/architecture.svg)

## Architecture

```mermaid
flowchart LR
  subgraph Board["PineaCam · Sipeed MaixCAM2 (AX630C)"]
    MIC["Mic + speaker"] --> H["CPM / O5 Harness 1.1.7"]
    CAM["Camera (one process at a time)"] --> FEED["feeder_camera_snap.py"]
    FEED --> H
    H -->|"HTTP tool call"| S["gpioagent_server.py :8793"]
    S --> W["Watch loop ~1 s"]
    W --> Y["YOLO11n NPU worker"]
    S --> G["gpio_hw.py sysfs"]
    S -->|"state.json"| D["feeder_display_overlay.py"]
    D --> LCD["2.4 in touchscreen"]
    G --> OUT["B25 light · A6 LED · B29 relay"]
  end
  subgraph Cloud["ModelBest MAP · api.modelbest.cn"]
    O5["minicpm-o5-realtime · WSS /v1/realtime"]
    V["MiniCPM-V-4.7-1B · /v1/chat/completions"]
  end
  H <-->|"WSS voice + tool calls"| O5
  W -->|"non-COCO objects only"| V
```

## What a voice command does

```mermaid
sequenceDiagram
  actor Kent
  participant H as CPM Harness (board)
  participant O5 as MiniCPM-o 5 (MAP cloud)
  participant S as gpioagent_server :8793
  participant Y as YOLO11n (NPU)
  participant P as GPIO / LEDs
  Kent->>H: "turn on the light when someone walks in, for ten seconds"
  H->>O5: audio stream (WSS)
  O5-->>H: tool call gpio_watch_arm {object: person, when: appears, target: light, action: on, hold_s: 10}
  H->>S: POST /watch_arm
  S-->>H: "rule 1 armed"
  H-->>Kent: spoken confirmation
  loop every ~1 s
    S->>Y: snapshot
    Y-->>S: detections
  end
  Note over S,Y: person seen in 2 frames in a row = appears
  S->>P: B25 on
  S->>S: update state.json (overlay)
  S->>P: B25 off after 10 s
```

## Watch-rule lifecycle

```mermaid
stateDiagram-v2
  [*] --> Armed: gpio_watch_arm
  Armed --> Checking: every ~1 s
  Checking --> Armed: no change
  Checking --> Fired: object appears or disappears (2 matching frames)
  Fired --> Holding: action on, hold_s set
  Fired --> Armed: persistent rule
  Holding --> Armed: hold_s elapsed, action reverted
  Fired --> [*]: once = true
  Armed --> [*]: gpio_watch_cancel
```

```mermaid
flowchart TD
  A["Rule due"] --> B{"Object in the 80 COCO classes?"}
  B -->|"yes (default)"| C["YOLO11n on the NPU, no cloud call"]
  B -->|"no, or detector = vlm"| D["MiniCPM-V-4.7-1B via MAP"]
  C --> E{"State changed since last check?"}
  D --> E
  E -->|"yes"| F["gpio action + overlay + event log"]
  E -->|"no"| G["wait for next check"]
```

## Deployment topology

```mermaid
flowchart LR
  L["Laptop (same Wi-Fi)"] -->|"ssh: scripts/deploy.sh, activate.sh"| B["PineaCam /root/gpioagent"]
  B -->|"systemd gpioagent.service :8793"| S["tool server"]
  B -->|"WSS + HTTPS"| M["api.modelbest.cn (MAP)"]
  S --> P["PMOD header B25 / A6 / B29"]
  P --> R["Relay module or LED + resistor"]
  GH["GitHub (this repo)"] -.->|"git clone"| L
  FLY["Fly.io static landing page (site/)"] -.->|"links to"| GH
```

## Hardware at a glance

![Targets and wiring](docs/img/wiring.svg)

![Status overlay illustration](docs/img/status-overlay.svg)

*The overlay above is an illustration drawn from the renderer's layout, not a photo.*

| Part | Detail |
|---|---|
| Board | PineaCam = **Sipeed MaixCAM2**, Axera **AX630C**, Ubuntu 22.04, MaixPy 4.12.6, 447 MB RAM |
| Audio | 2 mics + speaker (used by CPM Harness) |
| Vision | Camera, 2.4" touchscreen |
| Network | Wi-Fi 6 |
| GPIO | PMOD header, 20 IO, **3.3 V only**. Pins used: **B25**, **A6**, **B29** |

## Models used

| Model | Where | What for |
|---|---|---|
| **MiniCPM-o 5** (`minicpm-o5-realtime`, MAP `WSS /v1/realtime`) | CPM Harness foreground | Real-time listening / seeing / talking, function calls to our tools |
| MiniCPM-o 4.5 (`MiniCPM-o-4.5-Realtime`) | optional fallback | `activate.sh --model o4.5`, only if a binding lacks o5 access. Not an officially supported Harness foreground: in our 13 Dec 2026 test Harness 1.1.7 connected and passed the queue, then the server closed the session with `backend_error`, so the voice demo needs o5 access |
| **MiniCPM-V-4.7-1B** (MAP `/v1/chat/completions`) | tool server | "Is there a *X* in view?" for objects outside the 80 COCO classes, and `detector: vlm` |
| **YOLO11n** (`/root/models/yolo11n.mud`, preinstalled) | on-board NPU (AX630C) | Fast local person / cup / bottle / phone … detection for watch rules (no cloud call per frame) |

Models run through the ModelBest MAP API (not on the board), except YOLO11n which is MaixPy's preinstalled local detector,
following docs/04 ("local detection first, then MiniCPM-V").

## Hardware

- **Sipeed MaixCAM2** PineaCam kit (AX630C, camera, 2.4" touchscreen, 2 mics, speaker, Wi-Fi 6, PMOD 20 IO), Ubuntu 22.04 + MaixPy 4.12.6, CPM Harness 1.1.7.
- Optional: one LED + 220–1 kΩ resistor, or a 3.3 V-logic relay module, on the PMOD header.

### Targets and wiring

| Target (say…) | Pin | Hardware |
|---|---|---|
| `light` (灯 / lamp / flash) | **B25** | On-board white illumination LED — nothing to wire |
| `led` (指示灯) | **A6** | On-board small user LED (kernel `sys-heartbeat` LED; trigger set to `none` while used, restored when the service stops) |
| `relay` (继电器 / switch / fan) | **B29** (env `GPIOAGENT_PIN_RELAY`) | External relay module or LED on the PMOD header |
| any free PMOD pin, e.g. `B24` | as named | Pin names are printed on the board silkscreen / Sipeed pinmap |

Wiring (PMOD pins are **3.3 V only, never 5 V in**; a GPIO pin can only supply a few mA):
- **External LED:** `B29` → 330 Ω–1 kΩ resistor → LED anode (long leg); LED cathode → **GND** on the PMOD header.
- **Relay module (3.3 V-logic input, with its own transistor/optocoupler):** module `IN` → `B29`, `VCC` → PMOD **3.3 V** (or Vsys if the module needs 5 V *and* accepts 3.3 V logic), `GND` → **GND**. Many cheap modules are *active-low*: set `GPIOAGENT_ACTIVE_LOW=relay` in `/root/gpioagent/gpioagent.env`. Never drive a motor, coil or mains load straight from a pin; mains wiring only through a properly rated, enclosed module.
- Pins deliberately refused: A2 (blocked key pin), A21/A22 (UART4, MaixPy comm protocol), A28/A29 (serial console).

## How it works

```text
 voice "turn on the light when someone walks in"
   │
 CPM Harness (MiniCPM-o 5, omni mode) ──HTTP tool call──► gpioagent_server.py :8793 (stdlib, systemd)
   │  camera feeder (feeder_camera_snap.py) ─ snapshot on request ─►  watch loop (~1 s)
   │  display feeder (feeder_display_overlay.py) ◄─ state.json ──┐     ├─ YOLO11n NPU worker (lazy)
   │                                                            │     └─ MiniCPM-V-4.7-1B (MAP)
   └─ speaks the tool result                                    └── gpio_hw.py → /sys/class/gpio, /sys/class/leds
```

Tools given to the voice agent (`board/harness_tools.json`):

| Tool | Does |
|---|---|
| `gpio_set` | on / off / toggle / blink a target now (optional auto-off `duration_s`) |
| `gpio_watch_arm` | rule: when `object` **appears / disappears / present / absent** → `action` on `target` (optional `hold_s` auto-off, `once`) |
| `gpio_watch_cancel` | cancel one rule or all |
| `gpio_status` | outputs, armed rules, recent events, last camera check |
| `gpio_look` | "do you see a cup right now?" |

`appears` / `disappears` fire on the change (YOLO needs 2 matching frames in a row), so if you are already in view when you
arm "light on when someone walks in", step out and walk back in. While Harness runs, frames come from our camera feeder (only
one program may open the camera, docs/04); without Harness the server takes `/tmp/pineacam-camera.lock` and grabs one frame
(`snap_once.py`, with the `run/busy` marker).

## Run it

Everything runs from your computer on the same Wi-Fi as the board (IP in **设置 → 设备信息**). Default login `root` / `sipeed`;
`ssh-copy-id root@<IP>` first. If you use a key file, also set `SSH_OPTS="-i ~/.ssh/<key>"`.

1. **Bind the board** at https://platform.modelbest.cn/ (Settings → bind 松果CAM, scan the QR in any preinstalled app), or keep a personal MAP API key ready.
2. **Deploy** the tool server (does not touch the live Harness config):
   ```bash
   BOARD=<board-ip> ./scripts/deploy.sh
   BOARD=<board-ip> ./scripts/test_tool.sh gpio     # the white light and user LED blink
   ```
3. *(Optional)* **Personal key** (hidden input, stored only on the board): `BOARD=<board-ip> ./scripts/set_key.sh`
4. **Exit O5 Harness on the board**, then make GPIO Agent the active profile (backs up the current `/root/o5_config.json`):
   ```bash
   BOARD=<board-ip> ./scripts/activate.sh                 # MiniCPM-o 5
   BOARD=<board-ip> ./scripts/activate.sh --model o4.5    # fallback if your binding has no o5 access
   BOARD=<board-ip> ./scripts/activate.sh --no-overlay    # if the screen stays black: official display feeder, no status badge
   BOARD=<board-ip> ./scripts/activate.sh --status
   ```
5. Open **O5 Harness → 开始** and talk: *"开灯" · "turn on the light when someone walks in, for ten seconds" · "flash the LED if you see a cup" · "what rules are on?" · "cancel all rules" · "switch the relay off now"*.
6. Put the previous profile back: exit Harness, then `BOARD=<board-ip> ./scripts/activate.sh --restore`.

Command-line tests without Harness: `BOARD=<board-ip> ./scripts/test_tool.sh` (GPIO + live camera rule), or by hand on the board:
```bash
curl -s -XPOST localhost:8793/gpio_set   -d '{"target":"light","action":"blink","times":5}'
curl -s -XPOST localhost:8793/watch_arm  -d '{"object":"person","when":"appears","target":"light","action":"on","hold_s":10}'
curl -s -XPOST localhost:8793/status     -d '{}'
echo /path/to/test.jpg > /tmp/gpioagent/fake_frame   # test hook: watch rules read this file instead of the camera; rm to stop
```

Logs: `journalctl -u gpioagent -f` and Harness `/maixapp/modelbest/current/apps/map_omni_cam2/o5_harness_rs.log`.
If a capture fails with `vi init failed` the camera is stuck: reboot the board.

## Configuration (`/root/gpioagent/gpioagent.env`, created from `board/gpioagent.env.example`, chmod 600, git-ignored)

`MAP_API_KEY` (optional personal key), `GPIOAGENT_ALLOW_DEVICE_BINDING`, `GPIOAGENT_PIN_LIGHT` (B25), `GPIOAGENT_PIN_RELAY` (B29),
`GPIOAGENT_ACTIVE_LOW`, `GPIOAGENT_VLM_MODEL`, `GPIOAGENT_WATCH_INTERVAL`, `GPIOAGENT_YOLO_CONF`, `GPIOAGENT_PORT` (8793).
Realtime model for the profile: `activate.sh --model o5|o4.5|<model id>`.

Example env file on the board (placeholder only, never commit the real one):

```bash
# /root/gpioagent/gpioagent.env  (chmod 600, git-ignored)
MAP_API_KEY=<your-personal-MAP-key>   # from https://platform.modelbest.cn/ -> API Keys, or use scripts/set_key.sh
GPIOAGENT_PIN_LIGHT=B25
GPIOAGENT_PIN_RELAY=B29
GPIOAGENT_ACTIVE_LOW=                 # e.g. relay for active-low relay modules
```

## Repository layout

```text
board/gpioagent_server.py      HTTP tools + watch-rule loop (stdlib)        board/gpio_hw.py        sysfs GPIO / LED control
board/detector_yolo.py         YOLO11n NPU worker (started only when needed) board/map_client.py     MiniCPM-V via MAP
board/feeder_camera_snap.py    Harness camera feeder + snapshot hook         board/snap_once.py      standalone one-frame capture
board/feeder_display_overlay.py Harness display feeder + status overlay      board/build_profile.py  builds o5_config.gpioagent.json
board/harness_tools.json       persona + tool declarations                   board/gpioagent.service systemd unit (port 8793)
scripts/deploy.sh · activate.sh · set_key.sh · test_tool.sh                 DEMO_SCRIPT.md          60–90 s video shot list
```

**No API keys are in this repository.** Keys live only on the board (`/root/gpioagent/gpioagent.env`, the generated profile and `/root/o5_config.json`), all git-ignored.

Test images: `tests/person_bus.jpg` (Ultralytics sample image, AGPL-3.0, used only for detector testing) and `tests/empty_scene_label.jpg`.

License: MIT.

## Current status (13 Dec 2026, honest)

| Part | Status |
|---|---|
| Tool server on the real PineaCam (MaixCAM2): `gpio_set`, `gpio_watch_arm/cancel`, `gpio_status`, `gpio_look`, YOLO11n / MiniCPM-V checks, on-board LEDs | **Verified on the device** over HTTP (`scripts/test_tool.sh`, dry runs) |
| Camera watch rules from live snapshots | Verified at tool level on the device (subject to the single-camera limit below) |
| Status overlay on the touchscreen | Renderer verified (`feeder_display_overlay.py --render`); it is only drawn while Harness is running |
| Live **voice** flow (speak → MiniCPM-o 5 → tool call → spoken answer) | **Blocked today:** `minicpm-o5-realtime` returns `404 model_not_found` for this key / binding. The organisers have been notified. Once o5 access is enabled, no code change is needed: activate the profile and start O5 Harness |
| Fallback `activate.sh --model o4.5` | Tried on 13 Dec 2026: Harness 1.1.7 connected and passed the queue, then the server closed the session with `backend_error`. Not usable as a voice fallback today |

Until o5 works, the demo can be filmed at tool level on the real device: see [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md) and the
"runnable today" column in [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

## Limitations

- The voice conversation depends on MiniCPM-o 5 access (see status above).
- Only one program can open the camera. If a capture fails with `vi init failed`, reboot the board.
- `appears` / `disappears` rules fire on a change between checks, and detection depends on light and framing; YOLO11n only knows the 80 COCO classes, other objects go through MiniCPM-V (slower, one cloud call per check).
- PMOD pins are 3.3 V only; never drive motors, coils or mains loads straight from a pin.
- Watch-rule images are sent to the MAP API only when MiniCPM-V is used for a check.

## Third-party test image and licence note

`tests/person_bus.jpg` is the Ultralytics sample image "bus" and is **AGPL-3.0**, not MIT. It is included only for offline detector
testing and is **not needed to run** the project. Because AGPL-3.0 is a copyleft licence, anyone redistributing the repository should
keep this attribution (or remove the file) and must not present that image as MIT-licensed. The project's own code is MIT
(see [LICENSE](LICENSE)). `tests/empty_scene_label.jpg` is a generated label image with no people.

## Team / author

Kent Lau (solo) - OpenBMB / ModelBest PineaCam (松果CAM) hackathon, 13 Dec 2026.

## Submission

Submission = real-device demo video (see [DEMO_SCRIPT.md](DEMO_SCRIPT.md)) + this repository, whose README states the models,
hardware and how to run, with no keys. Form-ready text is prepared separately in the submission package.

## Demo script, o5 access and the curl fallback

- **Demo script:** [DEMO_SCRIPT.md](DEMO_SCRIPT.md), a 60–90 s shot list with a "runnable today" column. Fallback filming notes: [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md).
- **o5 access status (13 Dec 2026):** `minicpm-o5-realtime` returned **404 model_not_found** for our key and binding today; the organisers have been notified. The o4.5 fallback connects (HTTP 101) but the server closes the session with `backend_error`.
- **Curl-driven fallback:** every voice tool is a plain HTTP endpoint on the board, so the demo can be driven without the live voice session. Same code path as Harness tool calls:

```bash
curl -s -XPOST localhost:8793/gpio_set  -d '{"target":"light","action":"blink","times":5}'
curl -s -XPOST localhost:8793/watch_arm -d '{"object":"person","when":"appears","target":"light","action":"on","hold_s":10}'
curl -s -XPOST localhost:8793/status    -d '{}'
```

```mermaid
flowchart LR
  V["Voice (needs o5 access)"] --> H["CPM Harness"] --> T["HTTP tool :8793"]
  C["curl / scripts/test_tool.sh (works today)"] --> T
  T --> G["GPIO + watch rules + overlay"]
```

## Landing page (Fly.io)

[site/](site/) holds a single static landing page (hero, what it does, architecture, how it works, models and hardware, video placeholder), served by nginx on the smallest Fly machine with auto-stop.

**Live:** <https://pineacam-gpio-agent-kl.fly.dev>

```bash
cd site && fly deploy        # app: pineacam-gpio-agent-kl  ->  https://pineacam-gpio-agent-kl.fly.dev
```

## Credits

- **OpenBMB / ModelBest**: MiniCPM-o 5, MiniCPM-V-4.7-1B, CPM Harness and the MAP API. **Sipeed**: MaixCAM2 and MaixPy.
- **Ultralytics**: YOLO11 (the on-board `yolo11n.mud` is the preinstalled MaixPy build). The test image `tests/person_bus.jpg` is the Ultralytics sample "bus" image, licensed **AGPL-3.0**, not MIT; it is only for offline detector tests.
- PineaCam hackathon docs: https://github.com/TheNight-Watch/pineacam-docs
- Code: Kent G Lau, MIT. Diagrams in `docs/img/` are original SVG illustrations.
