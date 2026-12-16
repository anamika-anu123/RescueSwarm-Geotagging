"""
geotagger.py
-------------
Saves a screenshot when a person is detected and "geotags" it.

A geotag = the drone's GPS position + time, stored INSIDE the JPEG file as
standard EXIF data. Windows (right-click the picture -> Properties -> Details),
phones, Google Earth, QGIS and most photo tools can read it.

For every detection this file does 5 things:
    1. Saves the picture to   screenshots/Drone_N/person_001.jpg
    2. Writes the GPS + timestamp into the picture (EXIF geotag)
    3. Also prints the drone name, time and GPS on the picture (optional)
    4. Adds a row to            screenshots/detections_log.csv
    5. Prints the detection report in the terminal

If the drone has NO valid GPS, the screenshot is STILL saved, and the report
says "GPS UNAVAILABLE". Coordinates are never invented.

The EXIF writer at the bottom is built in (no extra package needed).
"""

import csv
import datetime
import os
import re
import struct
import threading

import cv2

import config

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_HEADER = [
    "time_utc", "drone", "screenshot", "confidence_percent",
    "latitude", "longitude", "altitude_msl_m", "altitude_rel_m",
    "gps_status", "telemetry_source",
]


def drone_folder_name(drone_name):
    """'DRONE 1' -> 'Drone_1'"""
    return drone_name.title().replace(" ", "_")


class Geotagger:
    def __init__(self):
        self._lock = threading.Lock()          # one screenshot saved at a time
        self._base = os.path.join(PROJECT_DIR, config.SCREENSHOT_FOLDER)
        self._log_path = os.path.join(self._base, "detections_log.csv")
        self._counters = {}

        # Create screenshots/Drone_1, Drone_2, Drone_3 and continue numbering
        # from any pictures already there (so old pictures are never overwritten).
        for name in config.DRONE_STREAMS:
            folder = os.path.join(self._base, drone_folder_name(name))
            os.makedirs(folder, exist_ok=True)
            highest = 0
            for filename in os.listdir(folder):
                match = re.fullmatch(r"person_(\d+)\.jpg", filename)
                if match:
                    highest = max(highest, int(match.group(1)))
            self._counters[name] = highest

    # ------------------------------------------------------------------
    def save_detection(self, drone_name, frame, detections, snapshot):
        """
        drone_name : "DRONE 1" ...
        frame      : the video frame the person was found in
        detections : list of Detection (at least one)
        snapshot   : this drone's TelemetrySnapshot taken when the frame arrived
        Returns the saved file path.
        """
        best = max(detections, key=lambda d: d.confidence)
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        now_local = datetime.datetime.now()
        gps_ok = snapshot.gps_ok

        with self._lock:
            self._counters[drone_name] += 1
            number = self._counters[drone_name]

            folder = drone_folder_name(drone_name)
            filename = f"person_{number:03d}.jpg"
            full_path = os.path.join(self._base, folder, filename)
            shown_path = f"{config.SCREENSHOT_FOLDER}/{folder}/{filename}"

            # 1 + 3: the picture (boxes and optional text drawn on a COPY)
            image = frame.copy()
            for det in detections:
                x1, y1, x2, y2 = det.box
                cv2.rectangle(image, (x1, y1), (x2, y2), (0, 255, 0), 2)
            if config.SCREENSHOT_BURN_IN_INFO:
                self._burn_in_text(image, drone_name, now_local, snapshot)

            ok, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 95])
            if not ok:
                print(f"[Geotagger] ERROR: could not encode picture for {drone_name}")
                return None
            jpeg_bytes = buffer.tobytes()

            # 2: write the geotag (EXIF) into the picture
            geotag_written = False
            try:
                description = self._description(drone_name, best, snapshot, now_utc)
                exif = build_exif(description, now_local, snapshot if gps_ok else None, now_utc)
                jpeg_bytes = insert_exif(jpeg_bytes, exif)
                geotag_written = gps_ok
            except Exception as error:
                print(f"[Geotagger] Could not write EXIF data: {error}")

            with open(full_path, "wb") as picture_file:
                picture_file.write(jpeg_bytes)

            # 4: the CSV log
            self._append_log(drone_name, shown_path, best, snapshot, now_utc)

        # 5: the terminal report
        self._print_report(drone_name, best, snapshot, shown_path, geotag_written)
        return full_path

    # ------------------------------------------------------------------
    @staticmethod
    def _description(drone_name, best, snapshot, now_utc):
        text = f"{drone_name} | Person {best.confidence * 100:.1f}% | "
        if snapshot.gps_ok:
            text += f"GPS {snapshot.lat:.7f},{snapshot.lon:.7f}"
            if snapshot.alt_msl is not None:
                text += f" alt {snapshot.alt_msl:.1f} m"
        else:
            text += "GPS UNAVAILABLE"
        if snapshot.source == "simulated":
            text += " | SIMULATED TEST DATA"
        return text + " | " + now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")

    @staticmethod
    def _burn_in_text(image, drone_name, now_local, snapshot):
        h, w = image.shape[:2]
        bar_top = h - 24
        image[bar_top:h, :] = (image[bar_top:h, :] * 0.3).astype(image.dtype)  # dark strip
        if snapshot.gps_ok:
            alt = f"{snapshot.alt_msl:.1f}m" if snapshot.alt_msl is not None else "--"
            text = (f"{drone_name}  {now_local.strftime('%Y-%m-%d %H:%M:%S')}  "
                    f"{snapshot.lat:.6f}, {snapshot.lon:.6f}  alt {alt}")
            color = (255, 255, 255)
        else:
            text = f"{drone_name}  {now_local.strftime('%Y-%m-%d %H:%M:%S')}  GPS UNAVAILABLE"
            color = (0, 0, 255)
        if snapshot.source == "simulated":
            text += "  [SIMULATED]"
        cv2.putText(image, text, (6, h - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.42, color, 1)

    def _append_log(self, drone_name, shown_path, best, snapshot, now_utc):
        is_new = not os.path.isfile(self._log_path)
        with open(self._log_path, "a", newline="") as log_file:
            writer = csv.writer(log_file)
            if is_new:
                writer.writerow(LOG_HEADER)
            gps = snapshot.gps_ok
            writer.writerow([
                now_utc.strftime("%Y-%m-%d %H:%M:%S"),
                drone_name,
                shown_path,
                f"{best.confidence * 100:.1f}",
                f"{snapshot.lat:.7f}" if gps else "",
                f"{snapshot.lon:.7f}" if gps else "",
                f"{snapshot.alt_msl:.1f}" if gps and snapshot.alt_msl is not None else "",
                f"{snapshot.alt_rel:.1f}" if gps and snapshot.alt_rel is not None else "",
                "OK" if gps else "GPS UNAVAILABLE",
                snapshot.source,
            ])

    @staticmethod
    def _print_report(drone_name, best, snapshot, shown_path, geotag_written):
        line = "=" * 36
        print(line)
        print("       PERSON DETECTED")
        print(line)
        print(f"Drone ID       : {drone_name.title()}")
        print(f"Object         : {best.label}")
        print(f"Confidence     : {best.confidence * 100:.1f}%")
        print()
        if snapshot.gps_ok:
            alt = f"{snapshot.alt_msl:.1f} m" if snapshot.alt_msl is not None else "unknown"
            print(f"Latitude       : {snapshot.lat:.7f}")
            print(f"Longitude      : {snapshot.lon:.7f}")
            print(f"Altitude       : {alt}")
        else:
            print("Latitude       : GPS UNAVAILABLE")
            print("Longitude      : GPS UNAVAILABLE")
            print("Altitude       : GPS UNAVAILABLE")
        if snapshot.source == "simulated":
            print("GPS source     : SIMULATED (test data, not a real drone)")
        print()
        print(f"Screenshot     : {shown_path}")
        if geotag_written:
            print("Geotag         : Saved successfully")
        elif snapshot.gps_ok:
            print("Geotag         : FAILED to write (see message above)")
        else:
            print("Geotag         : Not saved - GPS UNAVAILABLE (screenshot still saved)")
        print(line, flush=True)


# ===========================================================================
# Built-in EXIF writer
# ---------------------------------------------------------------------------
# EXIF is a small table stored at the start of a JPEG. Each entry has a tag
# number, a data type and a value. Below we build exactly the entries we need
# (description, date, and the GPS block) and insert them into the JPEG bytes.
# ===========================================================================
_BYTE, _ASCII, _LONG, _RATIONAL = 1, 2, 4, 5
_TYPE_SIZE = {_BYTE: 1, _ASCII: 1, _LONG: 4, _RATIONAL: 8}


def _ascii(text):
    return text.encode("ascii", "replace") + b"\x00"


def _rationals(values):
    """[(numerator, denominator), ...] -> bytes"""
    return b"".join(struct.pack("<II", n, d) for n, d in values)


def _dms(degrees):
    """Decimal degrees (positive) -> degrees, minutes, seconds as rationals."""
    deg = int(degrees)
    minutes_float = (degrees - deg) * 60
    minutes = int(minutes_float)
    seconds = (minutes_float - minutes) * 60
    return [(deg, 1), (minutes, 1), (int(round(seconds * 10000)), 10000)]


def _build_ifd(entries, start_offset):
    """
    entries: list of (tag, type, count, data_bytes), any order.
    start_offset: where this table begins inside the EXIF block.
    Returns the table followed by its extra data area.
    """
    entries = sorted(entries, key=lambda e: e[0])
    table_size = 2 + 12 * len(entries) + 4
    table = struct.pack("<H", len(entries))
    extra = b""
    for tag, kind, count, data in entries:
        if len(data) <= 4:
            value = data.ljust(4, b"\x00")           # small values live in the entry
        else:
            offset = start_offset + table_size + len(extra)
            value = struct.pack("<I", offset)        # big values: entry points to them
            extra += data + (b"\x00" if len(data) % 2 else b"")
        table += struct.pack("<HHI", tag, kind, count) + value
    table += struct.pack("<I", 0)                    # no "next table"
    return table + extra


def build_exif(description, local_time, gps_snapshot, utc_time):
    """
    Build the EXIF block. gps_snapshot=None means 'no GPS' (no GPS entries).
    """
    zeroth = lambda exif_ptr, gps_ptr: (
        [(0x010E, _ASCII, len(_ascii(description)), _ascii(description)),
         (0x0131, _ASCII, len(_ascii("RescueSwarm GCS")), _ascii("RescueSwarm GCS")),
         (0x8769, _LONG, 1, struct.pack("<I", exif_ptr))]
        + ([(0x8825, _LONG, 1, struct.pack("<I", gps_ptr))] if gps_snapshot else [])
    )

    stamp = local_time.strftime("%Y:%m:%d %H:%M:%S")
    exif_entries = [(0x9003, _ASCII, len(_ascii(stamp)), _ascii(stamp))]  # DateTimeOriginal

    gps_entries = []
    if gps_snapshot is not None:
        lat, lon, alt = gps_snapshot.lat, gps_snapshot.lon, gps_snapshot.alt_msl
        date_text = utc_time.strftime("%Y:%m:%d")
        gps_entries = [
            (0x0000, _BYTE, 4, bytes([2, 3, 0, 0])),                              # version
            (0x0001, _ASCII, 2, b"N\x00" if lat >= 0 else b"S\x00"),              # lat ref
            (0x0002, _RATIONAL, 3, _rationals(_dms(abs(lat)))),                   # latitude
            (0x0003, _ASCII, 2, b"E\x00" if lon >= 0 else b"W\x00"),              # lon ref
            (0x0004, _RATIONAL, 3, _rationals(_dms(abs(lon)))),                   # longitude
            (0x0007, _RATIONAL, 3, _rationals([(utc_time.hour, 1),
                                               (utc_time.minute, 1),
                                               (utc_time.second, 1)])),           # UTC time
            (0x001D, _ASCII, len(_ascii(date_text)), _ascii(date_text)),          # UTC date
        ]
        if alt is not None:
            gps_entries += [
                (0x0005, _BYTE, 1, bytes([0 if alt >= 0 else 1])),                # above/below sea level
                (0x0006, _RATIONAL, 1, _rationals([(int(round(abs(alt) * 100)), 100)])),
            ]

    # The three tables sit one after another; first work out where each starts.
    header_size = 8
    ifd0_size = len(_build_ifd(zeroth(0, 0), header_size))
    exif_offset = header_size + ifd0_size
    exif_size = len(_build_ifd(exif_entries, exif_offset))
    gps_offset = exif_offset + exif_size

    tiff = b"II" + struct.pack("<HI", 42, header_size)
    tiff += _build_ifd(zeroth(exif_offset, gps_offset), header_size)
    tiff += _build_ifd(exif_entries, exif_offset)
    if gps_entries:
        tiff += _build_ifd(gps_entries, gps_offset)
    return b"Exif\x00\x00" + tiff


def insert_exif(jpeg_bytes, exif_block):
    """Put the EXIF block right after the JPEG's first two bytes (the start marker)."""
    if jpeg_bytes[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    segment = b"\xff\xe1" + struct.pack(">H", len(exif_block) + 2) + exif_block
    return jpeg_bytes[:2] + segment + jpeg_bytes[2:]