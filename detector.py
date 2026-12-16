"""
detector.py
------------
A thin "adapter" between the GCS and your YOLO person-detection model.

Why an adapter?
    The rest of the program only ever calls:
        detector.detect(frame)  ->  a list of Detection objects
    It does not care HOW the people are found. So when your team's YOLO model
    is ready, ONLY this file has to know about it.

Right now there is no YOLO model, so:
    - Put your model file (for example best.pt) in the  yolo_model/  folder.
    - Until then, DETECTION_MODE = "yolo" just prints a message and the
      detector stays OFF. Video and GPS keep working normally.

If your team's existing code uses a different YOLO library than Ultralytics,
change ONLY the two clearly marked places:  _load()  and  _run_model().
"""

import os
import threading
import time
from dataclasses import dataclass

import cv2

import config

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))


@dataclass(frozen=True)
class Detection:
    label: str            # "Person"
    confidence: float     # 0.0 - 1.0
    box: tuple            # (x1, y1, x2, y2) in pixels of the frame it was found in


class PersonDetector:
    def __init__(self):
        self.mode = str(config.DETECTION_MODE).lower()
        self.ready = False            # True when detect() can really work
        self._model = None
        self._person_ids = [0]
        self._lock = threading.Lock()  # 3 drone threads share ONE model -> take turns
        self._last_error_time = 0.0
        self._load()

    # ------------------------------------------------------------------
    # Loading the model
    # ------------------------------------------------------------------
    def _find_model_file(self):
        folder = os.path.join(PROJECT_DIR, config.YOLO_MODEL_FOLDER)
        if not os.path.isdir(folder):
            return None
        if config.YOLO_MODEL_FILE:
            path = os.path.join(folder, config.YOLO_MODEL_FILE)
            return path if os.path.isfile(path) else None
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".pt"))
        return os.path.join(folder, files[0]) if files else None

    def _load(self):
        if self.mode == "off":
            print("[Detector] Detection is OFF (DETECTION_MODE = 'off').")
            return

        if self.mode == "test":
            print("[Detector] *** TEST MODE: FAKE people, NOT real YOLO detections ***")
            self.ready = True
            return

        if self.mode != "yolo":
            print(f"[Detector] Unknown DETECTION_MODE '{config.DETECTION_MODE}'. "
                  f"Use 'yolo', 'test' or 'off'. Detection is disabled.")
            return

        model_path = self._find_model_file()
        if model_path is None:
            print(f"[Detector] No YOLO model found in '{config.YOLO_MODEL_FOLDER}/'. "
                  f"Detection is disabled. Put your .pt file there to enable it.")
            return

        # ===== CHANGE HERE if your team uses a different YOLO library =====
        try:
            from ultralytics import YOLO
        except ImportError:
            print("[Detector] The 'ultralytics' package is not installed. "
                  "Run:  pip install ultralytics   (detection disabled for now)")
            return
        try:
            self._model = YOLO(model_path)
        except Exception as error:
            print(f"[Detector] Could not load the model '{model_path}': {error}")
            return
        # ==================================================================

        self._person_ids = self._find_person_class_ids()
        self.ready = True
        print(f"[Detector] Loaded YOLO model: {os.path.basename(model_path)} "
              f"(person class ids: {self._person_ids})")

    def _find_person_class_ids(self):
        if config.YOLO_PERSON_CLASS_IDS is not None:
            return list(config.YOLO_PERSON_CLASS_IDS)
        try:
            names = self._model.names  # {0: 'person', 1: 'bicycle', ...}
            ids = [i for i, n in names.items()
                   if str(n).lower() in ("person", "people", "human", "pedestrian")]
            if ids:
                return ids
        except Exception:
            pass
        print("[Detector] Could not find a 'person' class in the model. Using class 0. "
              "Set YOLO_PERSON_CLASS_IDS in config.py if this is wrong.")
        return [0]

    # ------------------------------------------------------------------
    # Detecting
    # ------------------------------------------------------------------
    def detect(self, frame, drone_name=""):
        """Return a list of Detection objects for people found in this frame."""
        if not self.ready:
            return []
        if self.mode == "test":
            return self._fake_detections(frame, drone_name)
        try:
            return self._run_model(frame)
        except Exception as error:
            # Never let a detection problem crash the video; report it rarely.
            if time.time() - self._last_error_time > 10:
                self._last_error_time = time.time()
                print(f"[Detector] Detection error: {error}")
            return []

    def _run_model(self, frame):
        # ===== CHANGE HERE if your team uses a different YOLO library =====
        with self._lock:
            results = self._model(frame, conf=config.DETECTION_CONFIDENCE, verbose=False)
        detections = []
        for result in results:
            for box in result.boxes:
                if int(box.cls[0]) not in self._person_ids:
                    continue
                x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                detections.append(Detection("Person", float(box.conf[0]), (x1, y1, x2, y2)))
        return detections
        # ==================================================================

    def _fake_detections(self, frame, drone_name):
        """TEST MODE: a pretend person that is visible 6 s, then gone 8 s."""
        try:
            offset = int(drone_name.split()[-1]) * 3   # each drone a bit different
        except (ValueError, IndexError):
            offset = 0
        if (time.time() + offset) % 14 < 6:
            h, w = frame.shape[:2]
            return [Detection("Person", 0.90,
                              (w // 2 - 40, h // 2 - 80, w // 2 + 40, h // 2 + 80))]
        return []


def draw_detections(tile, detections, frame_w, frame_h):
    """Draw a green box + label for each detection onto a tile (in place)."""
    tile_h, tile_w = tile.shape[:2]
    scale_x = tile_w / frame_w
    scale_y = tile_h / frame_h
    for det in detections:
        x1, y1, x2, y2 = det.box
        p1 = (int(x1 * scale_x), int(y1 * scale_y))
        p2 = (int(x2 * scale_x), int(y2 * scale_y))
        cv2.rectangle(tile, p1, p2, (0, 255, 0), 2)
        text = f"{det.label} {det.confidence * 100:.0f}%"
        cv2.putText(tile, text, (p1[0], max(15, p1[1] - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
    return tile