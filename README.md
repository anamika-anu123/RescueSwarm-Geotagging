# RescueSwarm GCS: Video Module

A Python application for the **NIDAR RescueSwarm ground station**. It receives
the live video from **3 SIYI drone cameras** (RTSP streams) at the same time
and shows them in **one window**.

```
+------------------------------------------------+
|                RESCUESWARM GCS                 |
+----------------------+-------------------------+
|                      |                         |
|       DRONE 1        |        DRONE 2          |
|                      |                         |
+----------------------+-------------------------+
|                      |                         |
|       DRONE 3        |    MAP / TELEMETRY      |
|                      |     (placeholder)       |
+----------------------+-------------------------+
```

Press **Q** in the video window to quit.

---

## What it does

- Receives 3 RTSP video streams at once, each in its **own thread**, so one
  slow or broken camera never freezes the others.
- Shows all streams in a single 2x2 window with the labels `DRONE 1`,
  `DRONE 2`, `DRONE 3`.
- If a camera has no signal, that tile shows a red **NO SIGNAL** message and
  the other cameras keep running.
- **Reconnects automatically** when a stream drops.
- Shuts down cleanly when you press **Q** (all threads stopped, all
  GStreamer processes killed).
- Has a separate **telemetry placeholder** so telemetry can be added later
  without rewriting the video system.

**New:** live GPS/telemetry on every drone's video, and automatic
**geotagged screenshots** when the person-detection (YOLO) model sees a person.
See the section *Telemetry, person detection and geotagging* below.

**Not included (on purpose):** swarm or autonomous navigation, hardware
control, calculating the person's own ground position, and network setup.
This module assumes the RTSP streams are already reachable from your laptop.

---

## Project structure

```
your_project_folder/
├── main.py               # starts the app, builds the window and 2x2 layout
├── config.py             # ALL settings (URLs, GPS connections, detection, screenshots)
├── drone_stream.py       # DroneStream: one camera = one thread (video)
├── video_manager.py      # VideoManager: manages all 3 DroneStream objects
├── drone_telemetry.py    # NEW: receives GPS/telemetry, one thread per drone
├── telemetry.py          # draws telemetry on the tiles and the bottom-right panel
├── detector.py           # NEW: adapter for the YOLO person-detection model
├── detection_manager.py  # NEW: runs detection per drone, decides when to save
├── geotagger.py          # NEW: saves the screenshot + geotag + log + terminal report
├── check_telemetry.py    # NEW: small tool to test GPS in the terminal
├── yolo_model/           # NEW: put your YOLO .pt model file here (empty for now)
├── screenshots/          # created automatically: Drone_1, Drone_2, Drone_3
├── requirements.txt      # Python packages to install
└── README.md             # this file
```

All the `.py` files must be in the **same folder**, because they import each
other (`import config`, `import telemetry`, and so on).

---

## Requirements

| What | Why | How to get it |
|---|---|---|
| **Python 3.10+** | runs the code | python.org/downloads (tick **"Add python.exe to PATH"**) |
| **opencv-python** | resizing, drawing text, showing the window | `pip install -r requirements.txt` |
| **numpy** | video frames are NumPy arrays | `pip install -r requirements.txt` |
| **pymavlink** | reads the drones' GPS/telemetry (MAVLink) | `pip install -r requirements.txt` |
| *ultralytics* (later) | runs the YOLO model, only when your model is ready | `pip install ultralytics` |
| **GStreamer** | connects to the camera and decodes the video | gstreamer.freedesktop.org |

### Installing GStreamer (Windows)

1. Download the **MSVC 64-bit runtime installer** (`.msi`) from
   gstreamer.freedesktop.org.
2. Run it and choose the **Complete** installation. This matters: a partial
   install can miss the H.264 decoder plugin (`avdec_h264`), and then no video
   will decode.
3. Check that this file exists (this is the default location):
   ```
   C:\Program Files\gstreamer\1.0\msvc_x86_64\bin\gst-launch-1.0.exe
   ```
   If GStreamer is installed somewhere else, change `GST_LAUNCH_PATH` in
   `config.py`.

---

## Setup (Windows + VS Code)

Do this **once**.

1. Open your project folder in VS Code: **File → Open Folder**.
2. Open a terminal: **Terminal → New Terminal**. Make sure the terminal is
   inside the project folder (use `cd folder_name` if it isn't).
3. Create a virtual environment (a private Python for this project):
   ```powershell
   python -m venv .venv
   ```
4. Activate it:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
   If PowerShell says *"running scripts is disabled"*, run this once and try
   again:
   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   ```
   You should now see `(.venv)` at the start of the terminal line.
5. Install the packages:
   ```powershell
   pip install -r requirements.txt
   ```
6. In VS Code press **Ctrl+Shift+P**, choose **Python: Select Interpreter**, and
   pick the one inside `.venv`.

---

## Running the app

Each time you come back to the project:

```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

A window titled **RESCUESWARM GCS** opens. Each drone tile shows **NO SIGNAL**
until its stream connects. It is fine to start the app before or after the
cameras are powered on, because the app keeps retrying every 2 seconds.

Press **Q** (or close the window) to quit.

---

## Changing the RTSP URLs

Open **`config.py`** and edit this section:

```python
DRONE_STREAMS = {
    "DRONE 1": "rtsp://192.168.144.25:8554/ch01.264",
    "DRONE 2": "rtsp://192.168.144.26:8554/ch01.264",
    "DRONE 3": "rtsp://192.168.144.27:8554/ch01.264",
}
```

Nothing else needs to change. SIYI cameras often use `/main.264` instead of
`/ch01.264` at the end of the address. If the IP is right but you still get NO
SIGNAL, try `/main.264`.

## Other settings in `config.py`

| Setting | Meaning |
|---|---|
| `TILE_WIDTH`, `TILE_HEIGHT` | size of each tile in the 2x2 grid (default 640x360) |
| `RECONNECT_DELAY_SECONDS` | wait time before retrying a lost stream (default 2) |
| `STALE_FRAME_TIMEOUT_SECONDS` | if no new frame arrives for this long, show NO SIGNAL (default 3) |
| `GST_LAUNCH_PATH` | full path to `gst-launch-1.0.exe` |
| `STREAM_WIDTH`, `STREAM_HEIGHT` | size GStreamer scales each frame to (same as the tile size) |
| `GST_TCP_TIMEOUT_SECONDS` | if the connection goes silent this long, GStreamer exits so the app can reconnect (default 5) |
| `GST_CODEC` | video codec: `"auto"` (default), `"h264"` or `"h265"`. SIYI cameras can send either; the wrong one gives "Internal data stream error" |
| `GST_SHOW_ERRORS` | print GStreamer's error reason when a stream is lost (and save it to `gst_<DRONE>.log`) |
| `WINDOW_TITLE` | title shown at the top of the window |

---

## How it works

### The idea

Reading a network video stream can **block** (wait) when the network is slow.
If one loop read all 3 cameras one after another, one slow camera would freeze
everything. So each camera gets its own background worker, and the main window
only ever asks for "your newest frame", which is instant.

```
   Camera 1 ─► DroneStream 1 (thread) ─┐
   Camera 2 ─► DroneStream 2 (thread) ─┼─► VideoManager ─► main.py ─► window
   Camera 3 ─► DroneStream 3 (thread) ─┘                     ▲
                                              telemetry.py ──┘  (placeholder tile)
```

### What each DroneStream does

1. Starts **GStreamer** (`gst-launch-1.0.exe`) as a separate program. GStreamer
   connects to the camera over RTSP (TCP, low delay), decodes the H.264 video,
   scales it to 640x360 and sends **raw pixels** to Python.
2. Python reads exactly one frame's worth of bytes at a time
   (640 x 360 x 3 bytes, since each pixel is 3 bytes: Blue, Green, Red).
3. The newest frame is stored, protected by a **Lock**, so the camera thread
   and the window thread never touch it at the same moment.
4. If the stream breaks, GStreamer is stopped, the thread waits 2 seconds, and
   GStreamer is started again. This is the **automatic reconnection**.
5. `get_frame()` returns the newest frame, or `None` if the frame is missing
   or too old. `None` becomes **NO SIGNAL** on screen.
6. `stop()` stops the thread and kills the GStreamer process.

### Shutdown

Pressing **Q** leaves the main loop. A `finally:` block then calls
`VideoManager.stop_all()`, which stops every thread and every GStreamer
process, and then closes the OpenCV window. This always runs, even if an error
happens, so nothing is left running in the background.

---

## What each file does

| File | Job |
|---|---|
| `main.py` | Entry point. Starts the streams, gets the latest frame of each drone, builds the 2x2 grid with labels and the NO SIGNAL tiles, shows the window, handles the Q key, and shuts down cleanly. |
| `config.py` | Every setting in one place. Change URLs and sizes here and nowhere else. |
| `drone_stream.py` | `DroneStream` class. One camera: runs GStreamer, reads frames in its own thread, reconnects automatically, provides `get_frame()` and `stop()`. |
| `video_manager.py` | `VideoManager` class. Creates the 3 `DroneStream` objects and gives `main.py` three simple methods: `start_all()`, `stop_all()`, `get_frames()`. |
| `telemetry.py` | Draws each drone's GPS/telemetry on its tile and builds the bottom-right telemetry panel. |
| `drone_telemetry.py` | Receives GPS/telemetry with one thread per drone (MAVLink, or fake data for testing). |
| `detector.py` | Connects the YOLO model to the program. Returns the people found in a frame. |
| `detection_manager.py` | Runs detection for each drone and decides when to take a screenshot (cooldown rules). |
| `geotagger.py` | Saves the screenshot, writes the geotag, adds a log row and prints the terminal report. |
| `check_telemetry.py` | Test tool: shows each drone's live GPS in the terminal. |

---

## Telemetry, person detection and geotagging

### What happens

```
Each drone has its OWN:   video thread   GPS thread   detection thread
                               |             |               |
                               v             v               v
                        newest frame   newest GPS   "is there a person?"
                                                          |
                          person confirmed (and cooldown over)
                                                          v
              save screenshot + write this drone's GPS and time into it
```

- **GPS on the video:** every drone tile shows latitude, longitude, altitude,
  speed, heading, battery, satellites and flight mode at the bottom. The
  bottom-right panel shows a table for all three drones.
- **Never mixed up:** each drone has its own GPS receiver and its own
  connection. Drone 2's screenshot can only get Drone 2's GPS.
- **Automatic screenshots:** when the YOLO model sees a person, the program
  saves that drone's frame to `screenshots/Drone_N/person_001.jpg`. There are
  no screenshot buttons or keys.
- **Geotag:** the drone's latitude, longitude, altitude and the UTC time are
  written into the picture (EXIF). On Windows: right-click the picture, then
  **Properties, Details**, and scroll to the GPS section. The same
  information goes into `screenshots/detections_log.csv` and is printed on
  the picture itself.
- **No GPS?** The screenshot is still saved and the terminal prints
  `GPS UNAVAILABLE`. Coordinates are never invented. GPS is only used if it
  is fresh (under 3 seconds old) and has at least a 3D fix.
- **No duplicates:** a person must be seen in 2 detection runs in a row, then
  at least 5 seconds must pass before the next screenshot, and a person only
  counts as new after nobody was visible for 1.5 seconds. If the same person
  stays in view, one more screenshot is saved after 30 seconds. All numbers
  are in `config.py` (`DETECTION_...`).

### Step 1: tell the program where each drone's GPS comes from

Open `config.py` and edit `TELEMETRY_STREAMS`. **The addresses in the file
are placeholders.** The program does not know how GPS reaches your laptop, so
change them to match your setup:

```python
TELEMETRY_STREAMS = {
    "DRONE 1": {"connection": "udpin:0.0.0.0:14551", "system_id": None},
    "DRONE 2": {"connection": "udpin:0.0.0.0:14552", "system_id": None},
    "DRONE 3": {"connection": "udpin:0.0.0.0:14553", "system_id": None},
}
```

- `udpin:0.0.0.0:14551` means "listen on UDP port 14551 of this laptop".
- `COM5:57600` is a serial/telemetry-radio port and its speed.
- Each drone **needs its own connection**. If two drones use the same one,
  the program refuses the second so data can never be mixed.
- `system_id`: set the drone's MAVLink system ID (1, 2, 3...) if you want to
  ignore any other drone's messages on that connection.

To check that GPS arrives, run this (it needs no video):

```powershell
python check_telemetry.py
```

It prints one line per drone every second (`GPS OK`, `GPS UNAVAILABLE`, or
`NO TELEMETRY LINK`). Press Ctrl+C to stop.

### Step 2: add the YOLO model (when it is ready)

1. Put your model file (for example `best.pt`) in the `yolo_model/` folder.
2. Install the library it needs. For an Ultralytics model:
   ```powershell
   pip install ultralytics
   ```
3. Keep `DETECTION_MODE = "yolo"` in `config.py`.

Until then the program prints that detection is disabled, and the video and
GPS still work. If your team's YOLO code uses another library, only
`detector.py` (the two places marked `CHANGE HERE`) needs to change.

### Testing without drones or a model

Both tests use **fake** data, and everything created from it is marked
`SIMULATED`. Turn it off again afterwards.

1. **GPS display:** in `config.py` set `TELEMETRY_MODE = "simulated"`, run
   `python main.py`. Each drone shows different, slowly moving coordinates.
2. **Automatic screenshots:** also set `DETECTION_MODE = "test"`. A fake
   person appears on each drone for 6 seconds, then disappears for 8 seconds.
   After about 15 seconds you should see the report in the terminal and new
   pictures in `screenshots/Drone_1`, `Drone_2`, `Drone_3` (a drone with no
   video gets none).
3. **Check the geotag:** open a picture's Properties, Details tab, and look
   at the GPS latitude and longitude.

When you finish, set `TELEMETRY_MODE = "mavlink"` and
`DETECTION_MODE = "yolo"` again.

### Things to know

- The geotag is the **drone's** position, not the position of the person in
  the picture.
- GPS is accurate to a few metres, and the video arrives a fraction of a
  second late, so a fast-moving drone's tag can be off by a metre or two.
- Detection runs on the 640x360 video frames. Small people seen from high
  up may be missed. You can increase `TILE_WIDTH`/`TILE_HEIGHT` in
  `config.py` (it costs more computer power).
- `TELEMETRY_REQUEST_STREAMS = True` asks the flight controller to send GPS
  and battery data regularly. It only changes how often data is sent. It
  does not control the drone.

---

## Troubleshooting

Every tile shows **NO SIGNAL** and the terminal repeats
`Starting GStreamer ...` then `Stream lost. Reconnecting...`.
That means the app works, but GStreamer can't get video from the camera.
Go through these checks in order.

**1. Is GStreamer found?**
If the terminal says `ERROR: GStreamer not found at ...`, install GStreamer
(Complete install) or fix `GST_LAUNCH_PATH` in `config.py`.

**2. Can your laptop reach the camera?**
```powershell
ping 192.168.144.25
```
- *Request timed out / unreachable* means the laptop and camera are not on the
  same network. Check that the camera is powered on and connected. Run
  `ipconfig` and check that one adapter has an address starting with
  `192.168.144.`. This is a network problem, not a code problem.
- *Reply from ...* means the camera is reachable. Go to step 3.

**3. Run GStreamer by hand to see its real error**
(The app hides GStreamer's messages.)
```powershell
& "C:\Program Files\gstreamer\1.0\msvc_x86_64\bin\gst-launch-1.0.exe" rtspsrc location=rtsp://192.168.144.25:8554/ch01.264 protocols=tcp latency=0 ! rtph264depay ! h264parse ! avdec_h264 ! fakesink
```
Press **Ctrl+C** to stop. Then:
- *Could not connect / timed out* is a network problem (step 2).
- *404 Not Found* means the path is wrong. Try `main.264` instead of
  `ch01.264`, and if that works, update the URLs in `config.py`.
- *no element "avdec_h264"* means GStreamer was installed without the decoder.
  Reinstall it and choose **Complete**.
- No errors means GStreamer works and the app should show video.

**4. Test the URL in VLC**
Open VLC, then **Media → Open Network Stream**, and paste the RTSP URL. If VLC
can't play it, the problem is the camera or network, not this program.

**5. Only some cameras work**
Each camera is independent. If one tile stays on NO SIGNAL, check that camera's
IP, path and power.

**6. Firewall**
Windows Firewall can block the connection. Temporarily turn it off to test.

**7. Window opens but shows the wrong layout or is cut off**
The window is resizable. Change `TILE_WIDTH` and `TILE_HEIGHT` in `config.py`
for a smaller or larger layout.

---

## Quick reference

```powershell
# every time you work on the project
.\.venv\Scripts\Activate.ps1
python main.py            # Q = quit
```