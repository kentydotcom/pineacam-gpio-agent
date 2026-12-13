# Filming a real-device demo today, without MiniCPM-o 5

The live voice flow needs `minicpm-o5-realtime`, which currently returns `404 model_not_found` for this key; the organisers have
been notified. Everything below the voice layer runs on the real PineaCam today. The submission asks for a real-device demo
video, so film the **real board** doing the actions; do not use a screen recording of a simulator.

## Setup
1. Deploy the tool server (does not change the Harness config): `BOARD=<board-ip> SSH_OPTS="-i ~/.ssh/pineacam" ./scripts/deploy.sh`
2. Put the laptop next to the board, terminal visible, font large. Phone films board + laptop + scene.
3. Make sure no Harness session or other project's camera feeder holds the camera (watch rules need snapshots). If a capture
   fails with `vi init failed`, reboot the board.

## Shot flow (matches DEMO_SCRIPT.md)
Run each command on the board over SSH (`ssh -i ~/.ssh/pineacam root@<board-ip>`) or show the laptop running the equivalent:

```bash
curl -s -XPOST localhost:8793/gpio_set  -H 'Content-Type: application/json' -d '{"target":"light","action":"on"}'
curl -s -XPOST localhost:8793/gpio_set  -H 'Content-Type: application/json' -d '{"target":"led","action":"blink","times":3}'
curl -s -XPOST localhost:8793/gpio_set  -H 'Content-Type: application/json' -d '{"target":"light","action":"off"}'
curl -s -XPOST localhost:8793/watch_arm -H 'Content-Type: application/json' -d '{"object":"person","when":"appears","target":"light","action":"on","hold_s":10}'
#   step out of view, then walk in: the light turns on by itself (on-board YOLO11n), off after 10 s
curl -s -XPOST localhost:8793/watch_arm -H 'Content-Type: application/json' -d '{"object":"cup","when":"appears","target":"led","action":"blink"}'
curl -s -XPOST localhost:8793/status    -H 'Content-Type: application/json' -d '{}'
curl -s -XPOST localhost:8793/watch_cancel -H 'Content-Type: application/json' -d '{}'
```

Or simply run `BOARD=<board-ip> ./scripts/test_tool.sh` from the laptop and film it.

## Voice and on-screen overlay
- **Speaker:** the tool server does not speak by itself; speech comes from MiniCPM-o 5 in Harness. For the fallback, add a
  voice-over in editing, or read the command aloud as the "user" ("Turn on the light when someone walks in") while the curl runs.
- **Overlay:** the status badge is drawn by the display feeder only while Harness runs, so it will not appear today. Show the
  rendered badge instead: on the board `cd /root/gpioagent && python3 feeder_display_overlay.py --render /tmp/gpioagent/overlay.jpg`,
  copy it to the laptop (`scp`) and cut it in as a 2-3 s insert, captioned "status overlay (rendered)".
- **Caption suggestion:** "Voice control uses MiniCPM-o 5 via CPM Harness; shown here at tool level because o5 access is pending."

## When o5 access is enabled
Re-film shots 2-6 with real speech: `./scripts/activate.sh`, open O5 Harness → 开始, and follow DEMO_SCRIPT.md. Then restore with
`./scripts/activate.sh --restore`.
