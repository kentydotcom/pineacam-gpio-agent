# Demo video shot list (60–90 s, real device)

Setup: board on a stand facing a doorway or the edge of the desk, screen visible to a second phone camera filming both the board
and the scene. Optional LED/relay on B29. GPIO Agent profile active (`activate.sh`), O5 Harness started. Step **out of view** before shot 3.

| # | Time | Shot | Say / do | On screen / in the room |
|---|---|---|---|---|
| 1 | 0–8 s | Close-up of the PineaCam, title card | "PineaCam GPIO Agent: tell the camera what to do with the real world." | Harness running, overlay `LIGHT OFF` badge top-right |
| 2 | 8–20 s | Board + your face | "开灯。" … "Now flash the small LED three times." | White light turns on (`LIGHT ON` green); user LED blinks; agent confirms by voice |
| 3 | 20–40 s | Wide shot, you beside the camera, out of its view | "Turn the light off. When someone walks in, turn the light on for ten seconds." | Agent confirms; yellow `WATCH #1: when person appears -> turn ON light for 10s` at the bottom |
| 4 | 40–55 s | Walk into view | (walk in, wave) | Red banner `#1 person appears -> light ON`, light on; goes off after 10 s |
| 5 | 55–70 s | Put a cup on the desk | Before: "Flash the LED if you see a cup." Then place the cup. | Rule #2 armed; cup appears → LED blinks (relay clicks if wired) |
| 6 | 70–85 s | Close-up | "What rules are on?" … "Cancel all rules and switch the relay off." | Agent lists rules, cancels, overlay rules disappear |
| 7 | 85–90 s | End card | "MiniCPM-o 5 + YOLO11n on the NPU + MiniCPM-V, on a MaixCAM2." | Repo URL |

Tips: keep `outputVolume` ~50 to avoid echo; speak one rule per sentence; if you were in view when arming "walks in", step out and back
in (it triggers on the change). Backup: run `./scripts/test_tool.sh gpio` off-camera beforehand to check the light works.
