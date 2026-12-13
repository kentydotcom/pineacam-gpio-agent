# Demo video shot list - PineaCam GPIO Agent · 松果开关 (60-90 s, filmed on the real device)

The hackathon docs do not set a video length; 60-90 s keeps it short enough for judging. Film with a phone that sees both the
board (screen + white light) and the scene. Optional: LED + resistor on B29 (B29 → resistor → LED → GND).

**Runnable today?** "Now" = can be filmed today at tool level, without MiniCPM-o 5 (drive the tools with `curl` /
`scripts/test_tool.sh`, see [VIDEO_FALLBACK.md](VIDEO_FALLBACK.md)). "o5" = needs the live voice session, which is blocked while
`minicpm-o5-realtime` returns `404 model_not_found`.

| # | Time | Shot | Say / do | On screen / in the room | Today |
|---|---|---|---|---|---|
| 1 | 0-8 s | Close-up of the PineaCam, title card "PineaCam GPIO Agent: tell the camera what to control" | voice-over | board on stand, white light off | Now |
| 2 | 8-20 s | Board + laptop terminal | "开灯。" / "Flash the small LED three times." | White light ON; user LED blinks 3x. Now: `curl .../gpio_set` with targets `light` and `led` from the laptop, show the command on screen | Now (curl) / o5 (voice) |
| 3 | 20-40 s | Wide shot, presenter out of the camera's view | "Turn the light off. When someone walks in, turn the light on for ten seconds." | Rule armed (`watch_arm` person appears → light on, hold 10 s) | Now (curl) / o5 (voice) |
| 4 | 40-55 s | Presenter walks into view | (walk in, wave) | YOLO11n sees the person → light ON, off after 10 s | Now (rule runs on the device without Harness) |
| 5 | 55-70 s | Put a cup on the desk | "Flash the LED if you see a cup." then place the cup | Rule 2 armed; cup appears → LED blinks (external LED on B29 if wired) | Now (curl) / o5 (voice) |
| 6 | 70-85 s | Close-up of screen / terminal | "What rules are on?" … "Cancel all rules." | `status` lists rules; `watch_cancel` clears them | Now (curl) / o5 (voice) |
| 7 | 85-90 s | End card | "MiniCPM-o 5 (CPM Harness) + YOLO11n on the AX630C NPU + MiniCPM-V-4.7-1B, on a MaixCAM2." | Repo URL | Now |

Tips: keep volume ~50 to avoid echo; one rule per sentence; if you were in view when arming "walks in", step out and back in.
If a capture fails with `vi init failed`, reboot the board.
