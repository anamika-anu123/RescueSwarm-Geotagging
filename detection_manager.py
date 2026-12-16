"""
detection_manager.py
---------------------
Watches each drone's video for people and triggers the geotagged screenshot.

Same pattern as the rest of the project: ONE background thread PER DRONE.
That way slow detection on one drone never slows the video window or the
other drones.

What each drone's thread does, again and again:
    1. Take the newest video frame of THIS drone.
    2. Take THIS drone's GPS snapshot at that moment.
    3. Ask the detector: is there a person?
    4. Decide with simple rules whether to save a screenshot (see _step).

Rules that stop hundreds of screenshots of the same person:
    - The person must be seen several times in a row (DETECTION_CONFIRM_FRAMES).
    - After a screenshot, wait DETECTION_COOLDOWN_SECONDS before another one.
    - A person counts as NEW only after nobody was visible for
      DETECTION_REARM_GAP_SECONDS.
    - If the SAME person stays visible, save one more picture only after
      DETECTION_REPEAT_SECONDS.
"""

import threading
import time
from dataclasses import dataclass

import config


@dataclass(frozen=True)
class DetectionResult:
    detections: tuple     # the Detection objects found in the last frame
    frame_w: int
    frame_h: int
    timestamp: float


class _DroneState:
    """What we remember about ONE drone between detection runs."""
    def __init__(self):
        self.last_frame = None
        self.consecutive = 0          # detection runs in a row with a person
        self.present = False          # is a person currently considered visible?
        self.new_appearance = False   # a new person appeared and has no screenshot yet
        self.last_seen = 0.0
        self.last_save = 0.0


class DetectionManager:
    def __init__(self, video_manager, telemetry_manager, detector, geotagger):
        self._video = video_manager
        self._telemetry = telemetry_manager
        self._detector = detector
        self._geotagger = geotagger

        self._stop_event = threading.Event()
        self._threads = []
        self._lock = threading.Lock()
        self._latest = {name: None for name in config.DRONE_STREAMS}
        self._saved = {name: 0 for name in config.DRONE_STREAMS}
        self._states = {name: _DroneState() for name in config.DRONE_STREAMS}

    # ------------------------------------------------------------------
    def start_all(self):
        if not self._detector.ready:
            print("[Detection] Detector is not active, so no automatic screenshots "
                  "will be taken. (Video and GPS display still work.)")
            return
        self._stop_event.clear()
        for name in config.DRONE_STREAMS:
            thread = threading.Thread(
                target=self._worker, args=(name,),
                name=f"{name}-detection", daemon=True,
            )
            thread.start()
            self._threads.append(thread)

    def stop_all(self):
        self._stop_event.set()
        for thread in self._threads:
            thread.join(timeout=5.0)

    def get_latest(self, name):
        """Newest DetectionResult for a drone (or None). Used to draw boxes."""
        with self._lock:
            return self._latest.get(name)

    def get_saved_count(self, name):
        with self._lock:
            return self._saved.get(name, 0)

    # ------------------------------------------------------------------
    def _worker(self, name):
        stream = self._video.streams[name]
        state = self._states[name]

        while not self._stop_event.is_set():
            started = time.time()
            frame = stream.get_frame()

            # No video, or the same frame as last time -> nothing new to check.
            if frame is None:
                with self._lock:
                    self._latest[name] = None
                state.consecutive = 0
                state.present = False
            elif frame is not state.last_frame:
                state.last_frame = frame
                snapshot = self._telemetry.get_snapshot(name)   # GPS at frame time
                detections = self._detector.detect(frame, name)
                self._step(name, state, frame, detections, snapshot, time.time())

            elapsed = time.time() - started
            self._stop_event.wait(max(0.01, config.DETECTION_INTERVAL_SECONDS - elapsed))

    def _step(self, name, state, frame, detections, snapshot, now):
        """The decision logic for one detection run (kept separate so it is testable)."""
        height, width = frame.shape[:2]
        with self._lock:
            self._latest[name] = DetectionResult(tuple(detections), width, height, now)

        if not detections:
            state.consecutive = 0
            if state.present and now - state.last_seen >= config.DETECTION_REARM_GAP_SECONDS:
                state.present = False
            return

        # A person is visible in this frame.
        if not state.present:
            state.present = True
            state.new_appearance = True
        state.consecutive += 1
        state.last_seen = now

        if state.consecutive < config.DETECTION_CONFIRM_FRAMES:
            return

        since_save = now - state.last_save
        cooldown_over = since_save >= config.DETECTION_COOLDOWN_SECONDS
        repeat_due = since_save >= config.DETECTION_REPEAT_SECONDS
        if cooldown_over and (state.new_appearance or repeat_due):
            path = self._geotagger.save_detection(name, frame, detections, snapshot)
            state.last_save = now
            state.new_appearance = False
            if path:
                with self._lock:
                    self._saved[name] += 1