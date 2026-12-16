"""
telemetry.py
-------------
DRAWING for telemetry (the data itself is received in drone_telemetry.py).

    draw_overlay(tile, snapshot)
        Prints one drone's GPS and flight data on the bottom of ITS OWN
        video tile.

    get_telemetry_tile(snapshots, saved_counts)
        Builds the bottom-right panel: a table with all 3 drones.

    get_placeholder_tile()
        The original gray placeholder. Kept so nothing that used it breaks;
        main.py now uses get_telemetry_tile() instead.
"""

import numpy as np
import cv2

import config


def get_placeholder_tile():
    """
    Returns a single BGR image (NumPy array) sized TILE_WIDTH x TILE_HEIGHT,
    to be placed in the bottom-right cell of the 2x2 GCS grid.

    Replace the contents of this function later with real map/telemetry
    rendering. The rest of main.py does not need to change as long as this
    function keeps returning an image of the same size.
    """
    tile = np.full(
        (config.TILE_HEIGHT, config.TILE_WIDTH, 3),
        (40, 40, 40),  # dark gray background (BGR)
        dtype=np.uint8,
    )

    text = "MAP / TELEMETRY"
    subtext = "(placeholder - not yet implemented)"

    font = cv2.FONT_HERSHEY_SIMPLEX

    # Center the main text roughly in the middle of the tile.
    text_size = cv2.getTextSize(text, font, 1.0, 2)[0]
    text_x = (config.TILE_WIDTH - text_size[0]) // 2
    text_y = config.TILE_HEIGHT // 2
    cv2.putText(tile, text, (text_x, text_y), font, 1.0, (200, 200, 200), 2)

    sub_size = cv2.getTextSize(subtext, font, 0.5, 1)[0]
    sub_x = (config.TILE_WIDTH - sub_size[0]) // 2
    sub_y = text_y + 30
    cv2.putText(tile, subtext, (sub_x, sub_y), font, 0.5, (150, 150, 150), 1)

    return tile


# ===========================================================================
# Real telemetry drawing
# ===========================================================================
_WHITE = (255, 255, 255)
_GREEN = (0, 220, 0)
_RED = (0, 0, 255)
_ORANGE = (0, 165, 255)
_YELLOW = (0, 255, 255)
_FONT = cv2.FONT_HERSHEY_SIMPLEX


def _detail_line(snap):
    """'SPD 5.0 m/s  HDG 120  BAT 78%  SAT 12  GUIDED' (only parts we have)."""
    parts = []
    if snap.groundspeed is not None:
        parts.append(f"SPD {snap.groundspeed:.1f}m/s")
    if snap.heading is not None:
        parts.append(f"HDG {snap.heading:.0f}")
    if snap.battery_pct is not None:
        parts.append(f"BAT {snap.battery_pct}%")
    elif snap.battery_v is not None:
        parts.append(f"BAT {snap.battery_v:.1f}V")
    if snap.satellites is not None:
        parts.append(f"SAT {snap.satellites}")
    if snap.flight_mode:
        parts.append(snap.flight_mode)
    return "  ".join(parts)


def draw_overlay(tile, snap):
    """Draw ONE drone's telemetry on the bottom of ITS tile (changes the tile)."""
    h, w = tile.shape[:2]
    bar_height = 62
    top = h - bar_height

    # darken the strip so the text is readable on any video
    tile[top:h, :] = (tile[top:h, :] * 0.35).astype(np.uint8)

    if snap.gps_ok:
        alt = f"{snap.alt_msl:.1f}m" if snap.alt_msl is not None else "--"
        if snap.alt_rel is not None:
            alt += f" (REL {snap.alt_rel:.1f}m)"
        cv2.putText(tile, f"LAT {snap.lat:.6f}   LON {snap.lon:.6f}",
                    (8, top + 18), _FONT, 0.52, _WHITE, 1)
        cv2.putText(tile, f"ALT {alt}", (8, top + 38), _FONT, 0.52, _WHITE, 1)
    else:
        reason = "no telemetry link" if not snap.link_ok else "waiting for GPS fix"
        cv2.putText(tile, "GPS UNAVAILABLE", (8, top + 18), _FONT, 0.55, _RED, 2)
        cv2.putText(tile, reason, (8, top + 38), _FONT, 0.5, _ORANGE, 1)

    details = _detail_line(snap)
    if details:
        cv2.putText(tile, details, (8, top + 56), _FONT, 0.45, (200, 200, 200), 1)

    if snap.source == "simulated":
        cv2.putText(tile, "SIMULATED", (w - 110, 20), _FONT, 0.55, _YELLOW, 2)
    return tile


def get_telemetry_tile(snapshots, saved_counts):
    """
    The bottom-right panel: one block per drone.
    snapshots:    {"DRONE 1": TelemetrySnapshot, ...}
    saved_counts: {"DRONE 1": number of person screenshots saved, ...}
    """
    tile = np.full((config.TILE_HEIGHT, config.TILE_WIDTH, 3), (35, 35, 35), dtype=np.uint8)
    cv2.putText(tile, "DRONE TELEMETRY", (config.TILE_WIDTH // 2 - 95, 52),
                _FONT, 0.7, _WHITE, 2)

    y = 90
    for name, snap in snapshots.items():
        if snap.gps_ok:
            status, color = "GPS OK", _GREEN
        elif snap.link_ok:
            status, color = "NO GPS FIX", _ORANGE
        else:
            status, color = "NO LINK", _RED

        cv2.putText(tile, name, (16, y), _FONT, 0.6, _WHITE, 2)
        cv2.putText(tile, status, (150, y), _FONT, 0.6, color, 2)
        cv2.putText(tile, f"Persons saved: {saved_counts.get(name, 0)}",
                    (330, y), _FONT, 0.5, (200, 200, 200), 1)

        if snap.gps_ok:
            alt = f"{snap.alt_msl:.1f}m" if snap.alt_msl is not None else "--"
            line2 = f"LAT {snap.lat:.6f}  LON {snap.lon:.6f}  ALT {alt}"
        else:
            line2 = "LAT --  LON --  ALT --"
        cv2.putText(tile, line2, (16, y + 22), _FONT, 0.5, _WHITE, 1)
        cv2.putText(tile, _detail_line(snap) or "no data", (16, y + 42),
                    _FONT, 0.45, (170, 170, 170), 1)
        y += 78

    if any(s.source == "simulated" for s in snapshots.values()):
        cv2.putText(tile, "SIMULATED DATA (TEST MODE)", (16, config.TILE_HEIGHT - 12),
                    _FONT, 0.55, _YELLOW, 2)
    return tile