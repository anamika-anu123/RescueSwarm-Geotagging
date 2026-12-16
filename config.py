"""
config.py
---------
All "settings" for the RescueSwarm GCS live here.

Why a separate config file?
    If the RTSP URLs, IPs, or ports ever change, you edit ONLY this file.
    Nothing in drone_stream.py, video_manager.py, or main.py needs to change.

To change a camera's address later:
    Just edit the string in DRONE_STREAMS below.
"""

# ---------------------------------------------------------------------------
# RTSP stream addresses for each drone camera.
# Format: "name": "rtsp url"
# ---------------------------------------------------------------------------
DRONE_STREAMS = {
    "DRONE 1": "rtsp://192.168.144.25:8554/ch01.264",
    "DRONE 2": "rtsp://192.168.144.26:8554/ch01.264",
    "DRONE 3": "rtsp://192.168.144.27:8554/ch01.264",
}

# ---------------------------------------------------------------------------
# Size (width, height) that EACH individual video tile will be resized to
# before being placed into the 2x2 grid. All four tiles (3 video + 1
# placeholder) use this same size so the grid lines up evenly.
# ---------------------------------------------------------------------------
TILE_WIDTH = 640
TILE_HEIGHT = 360

# ---------------------------------------------------------------------------
# How long (in seconds) a DroneStream will wait between reconnect attempts
# after losing its RTSP connection.
# ---------------------------------------------------------------------------
RECONNECT_DELAY_SECONDS = 2.0

# ---------------------------------------------------------------------------
# If no new frame has been received within this many seconds, the stream is
# considered "stale" and the GCS will show NO SIGNAL for that drone even if
# an old frame is technically still stored in memory.
# ---------------------------------------------------------------------------
STALE_FRAME_TIMEOUT_SECONDS = 3.0

# ---------------------------------------------------------------------------
# Title text shown at the top of the GCS window.
# ---------------------------------------------------------------------------
WINDOW_TITLE = "RESCUESWARM GCS"

# ---------------------------------------------------------------------------
# GStreamer settings (used by drone_stream.py)
# ---------------------------------------------------------------------------

# Full path to gst-launch-1.0.exe. This is where the normal GStreamer
# Windows installer puts it. If you installed GStreamer somewhere else,
# change this path.
GST_LAUNCH_PATH = r"C:\Program Files\gstreamer\1.0\msvc_x86_64\bin\gst-launch-1.0.exe"

# Size GStreamer will scale each camera frame to BEFORE sending it to Python.
# Using the same size as the tiles means main.py has almost nothing to resize.
# (SIYI cameras are 16:9, and 640x360 is 16:9, so the picture is not stretched.)
STREAM_WIDTH = TILE_WIDTH
STREAM_HEIGHT = TILE_HEIGHT

# If the RTSP connection goes silent for this many seconds, GStreamer gives
# up and exits, so drone_stream.py can reconnect. Without this, a frozen
# stream could hang for ~20 seconds before anything happens.
GST_TCP_TIMEOUT_SECONDS = 5

# NOTE ON THE RTSP PATH: SIYI cameras often use "/main.264" instead of
# "/ch01.264". If a camera is connected but you still see NO SIGNAL, try
# changing the end of the URL in DRONE_STREAMS above (test it in VLC first).

# Save GStreamer's error messages to gst_<DRONE>.log and print the reason
# whenever a stream is lost. Set to False once everything works.
GST_SHOW_ERRORS = True

# Video codec the camera sends. SIYI cameras can use H.264 or H.265.
#   "auto" = let GStreamer detect it (recommended)
#   "h264" or "h265" = force one if "auto" gives problems
GST_CODEC = "auto"


# ===========================================================================
# TELEMETRY (GPS + flight data for each drone)         -> drone_telemetry.py
# ===========================================================================

# Where the GPS/telemetry comes from:
#   "mavlink"   = real data from the drones (MAVLink messages)   <- real use
#   "simulated" = FAKE moving positions, ONLY for testing the display and
#                 screenshots on your laptop without drones. Everything shown
#                 or saved from it is clearly marked SIMULATED.
TELEMETRY_MODE = "mavlink"

# One MAVLink connection per drone. The keys MUST match DRONE_STREAMS above
# ("DRONE 1", "DRONE 2", "DRONE 3") so each drone's data stays with its own
# video. Each drone needs its OWN connection (its own port).
#
# "connection" examples (these are PLACEHOLDERS - change to match YOUR setup):
#   "udpin:0.0.0.0:14551"   listen on UDP port 14551 of this laptop
#   "COM5:57600"            a serial / telemetry-radio port (COM port, baud rate)
#   "tcp:192.168.144.12:5760"  connect to a TCP MAVLink server
# "system_id": the drone's MAVLink system ID. Leave None to accept any drone on
#   that connection. Set a number (1, 2, 3...) to ignore every other drone.
TELEMETRY_STREAMS = {
    "DRONE 1": {"connection": "udpin:0.0.0.0:14551", "system_id": None},
    "DRONE 2": {"connection": "udpin:0.0.0.0:14552", "system_id": None},
    "DRONE 3": {"connection": "udpin:0.0.0.0:14553", "system_id": None},
}

# Ask the drone's flight controller to send position/battery data at a steady
# rate. This only changes how often DATA is sent. It does not control the drone.
TELEMETRY_REQUEST_STREAMS = True
TELEMETRY_RATE_HZ = 4

TELEMETRY_RECONNECT_SECONDS = 3      # wait before retrying a failed connection
TELEMETRY_LINK_TIMEOUT_SECONDS = 3   # no messages for this long -> link is down
GPS_STALE_SECONDS = 3.0              # position older than this is NOT trusted

# Starting point for the FAKE positions used when TELEMETRY_MODE = "simulated".
SIM_BASE_LAT = 10.0000
SIM_BASE_LON = 76.0000


# ===========================================================================
# PERSON DETECTION (YOLO)                              -> detector.py
# ===========================================================================

# "yolo" = use the YOLO model placed in YOLO_MODEL_FOLDER   <- real use
# "test" = FAKE person that appears and disappears, ONLY for testing the
#          screenshot + geotag system when no YOLO model is available
# "off"  = no detection
DETECTION_MODE = "yolo"

# Folder (next to main.py) where your YOLO model file (.pt) goes.
YOLO_MODEL_FOLDER = "yolo_model"
# Name of the model file inside that folder. None = use the first .pt file.
YOLO_MODEL_FILE = None
# Class numbers that mean "person". None = find classes named "person".
YOLO_PERSON_CLASS_IDS = None

DETECTION_CONFIDENCE = 0.5           # ignore detections below 50% confidence
DETECTION_INTERVAL_SECONDS = 0.3     # run detection about every 0.3 s per drone

# --- Stopping duplicate screenshots of the same person ---------------------
# The person must be seen in this many detection runs in a row (avoids
# one-frame false alarms).
DETECTION_CONFIRM_FRAMES = 2
# After saving a screenshot, wait at least this long before saving another.
DETECTION_COOLDOWN_SECONDS = 5
# A person counts as a NEW appearance only after nobody was visible for this long.
DETECTION_REARM_GAP_SECONDS = 1.5
# If the same person stays visible, save one more screenshot after this long.
DETECTION_REPEAT_SECONDS = 30


# ===========================================================================
# SCREENSHOTS / GEOTAGGING                              -> geotagger.py
# ===========================================================================

# Screenshots go to <this folder>/Drone_1, Drone_2, Drone_3 (next to main.py).
SCREENSHOT_FOLDER = "screenshots"
# Also print drone name, time and GPS as text on the saved picture itself
# (useful because some apps remove the hidden geotag from photos).
SCREENSHOT_BURN_IN_INFO = True