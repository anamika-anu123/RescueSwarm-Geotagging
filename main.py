"""
main.py
--------
The entry point of the RescueSwarm GCS.

What this file does:
    1. Starts the 3 video streams (video_manager)  - as before.
    2. Starts the GPS/telemetry receivers          (drone_telemetry)   - NEW
    3. Starts person detection + auto screenshots  (detection_manager) - NEW
    4. Every loop: builds the 2x2 window
         - each drone tile: video + its OWN GPS/telemetry text + detection boxes
         - bottom-right tile: a telemetry table for all 3 drones
    5. Quits cleanly when Q is pressed.

Run with:  python main.py
"""

import time

import cv2
import numpy as np

import config
import telemetry
from detection_manager import DetectionManager
from detector import PersonDetector, draw_detections
from drone_telemetry import TelemetryManager
from geotagger import Geotagger
from video_manager import VideoManager

# Detection boxes older than this (seconds) are not drawn any more.
BOX_MAX_AGE_SECONDS = 1.5


def make_no_signal_tile():
    """Creates a plain black tile with red 'NO SIGNAL' text on it."""
    tile = np.zeros((config.TILE_HEIGHT, config.TILE_WIDTH, 3), dtype=np.uint8)
    cv2.putText(
        tile, "NO SIGNAL",
        (config.TILE_WIDTH // 2 - 110, config.TILE_HEIGHT // 2 - 20),
        cv2.FONT_HERSHEY_SIMPLEX, 1.2,
        (0, 0, 255),                            # red (OpenCV uses BGR, not RGB)
        3,
    )
    return tile


def label_tile(tile, text):
    """Stamps a small black label box + text in the top-left of a tile."""
    text_width = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)[0][0]
    cv2.rectangle(tile, (0, 0), (text_width + 16, 30), (0, 0, 0), -1)  # black box
    cv2.putText(
        tile, text, (8, 21),
        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2,  # white text
    )
    return tile


def build_display(frames, drone_names, telemetry_manager, detection_manager):
    """Builds the complete window image (title bar + 2x2 grid)."""

    # ----- the 3 drone tiles -----
    tiles = []
    snapshots = {}
    for name in drone_names:
        frame = frames.get(name)

        if frame is None:
            tile = make_no_signal_tile()
        else:
            tile = cv2.resize(frame, (config.TILE_WIDTH, config.TILE_HEIGHT))

            # Draw boxes around people, if the detector found some very recently.
            result = detection_manager.get_latest(name)
            if result is not None and time.time() - result.timestamp < BOX_MAX_AGE_SECONDS:
                draw_detections(tile, result.detections, result.frame_w, result.frame_h)

        tile = label_tile(tile, name)

        # THIS drone's GPS + telemetry, taken from THIS drone's own receiver.
        snapshot = telemetry_manager.get_snapshot(name)
        snapshots[name] = snapshot
        tile = telemetry.draw_overlay(tile, snapshot)

        tiles.append(tile)

    # ----- the 4th tile: telemetry table for all drones -----
    saved_counts = {name: detection_manager.get_saved_count(name) for name in drone_names}
    info_tile = telemetry.get_telemetry_tile(snapshots, saved_counts)
    info_tile = label_tile(info_tile, "MAP / TELEMETRY")

    # ----- glue everything into a 2x2 grid -----
    top_row = np.hstack((tiles[0], tiles[1]))        # DRONE 1 | DRONE 2
    bottom_row = np.hstack((tiles[2], info_tile))    # DRONE 3 | TELEMETRY
    grid = np.vstack((top_row, bottom_row))

    # ----- title bar -----
   
   # ----- return grid without title bar -----
    return grid

def main():
    # Fixed order so DRONE 1 / DRONE 2 / DRONE 3 always land in the same place.
    drone_names = list(config.DRONE_STREAMS.keys())

    # Create everything.
    video_manager = VideoManager()
    telemetry_manager = TelemetryManager()
    detector = PersonDetector()
    geotagger = Geotagger()
    detection_manager = DetectionManager(
        video_manager, telemetry_manager, detector, geotagger
    )

    # Start everything (each part runs in its own background thread(s)).
    video_manager.start_all()
    telemetry_manager.start_all()
    detection_manager.start_all()

    window_name = config.WINDOW_TITLE
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

    print("Running. Press Q in the video window to quit.")

    try:
        while True:
            frames = video_manager.get_frames()
            display = build_display(frames, drone_names, telemetry_manager, detection_manager)
            cv2.imshow(window_name, display)

            key = cv2.waitKey(1) & 0xFF
            if key == ord('q') or key == ord('Q'):
                print("Q pressed. Shutting down...")
                break

            if cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
                print("Window closed. Shutting down...")
                break

    finally:
        # Always runs, even after an error, so nothing is left running.
        detection_manager.stop_all()
        telemetry_manager.stop_all()
        video_manager.stop_all()
        cv2.destroyAllWindows()
        print("Shutdown complete. All streams stopped and resources released.")


if __name__ == "__main__":
    main()