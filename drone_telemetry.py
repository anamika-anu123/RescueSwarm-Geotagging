"""
drone_telemetry.py
-------------------
Receives GPS + flight data (telemetry) for each drone.

It follows the SAME idea as drone_stream.py:
    - One object per drone, each with its OWN background thread.
    - The thread keeps the newest values in memory (protected by a Lock).
    - The rest of the program just asks "what is the latest?" -> instant.

Because every drone has its own object and its own connection, one drone's
data can NEVER get mixed into another drone's data.

Two sources are available (chosen by TELEMETRY_MODE in config.py):
    "mavlink"   -> real data, read with the pymavlink library
    "simulated" -> FAKE moving positions, only for testing without drones

What other files use from here:
    TelemetryManager.get_snapshot("DRONE 1")  -> a TelemetrySnapshot
A snapshot is a frozen "photo" of one drone's data at one moment. Because it
cannot change after it is made, it is safe to hand to other threads.
"""

import math
import threading
import time
from dataclasses import dataclass
from typing import Optional

import config

# pymavlink is only needed for real data. If it is missing we still let the
# program start (so video keeps working) and print a clear message.
try:
    from pymavlink import mavutil
except ImportError:  # pragma: no cover
    mavutil = None


# ---------------------------------------------------------------------------
# One snapshot of a drone's data
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TelemetrySnapshot:
    drone: str                          # e.g. "DRONE 1"
    taken_at: float                     # time.time() when this snapshot was made
    source: str                         # "mavlink" or "simulated"
    link_ok: bool                       # are we receiving messages right now?
    gps_ok: bool                        # is the GPS position valid AND fresh?
    lat: Optional[float] = None         # degrees
    lon: Optional[float] = None         # degrees
    alt_msl: Optional[float] = None     # metres above sea level (GPS altitude)
    alt_rel: Optional[float] = None     # metres above the take-off point
    heading: Optional[float] = None     # degrees, 0-360
    groundspeed: Optional[float] = None # metres per second
    battery_pct: Optional[int] = None   # percent
    battery_v: Optional[float] = None   # volts
    fix_type: Optional[int] = None      # 0-1 no fix, 2 = 2D, 3 = 3D, 4+ = better
    satellites: Optional[int] = None
    flight_mode: Optional[str] = None   # e.g. "GUIDED", "AUTO"
    armed: Optional[bool] = None
    position_age: Optional[float] = None  # seconds since the last position


# ---------------------------------------------------------------------------
# Shared code for both sources: thread + stored values + make_snapshot
# ---------------------------------------------------------------------------
class _TelemetrySource:
    source_name = "unknown"

    def __init__(self, name):
        self.name = name
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = None
        self._data = {}            # newest values, e.g. {"lat": 10.1, ...}
        self._last_msg_time = 0.0  # when we last got ANY valid message
        self._last_pos_time = 0.0  # when we last got a POSITION

    # --- control ---
    def start(self):
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, name=f"{self.name}-telemetry", daemon=True
        )
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)

    def _run(self):  # overridden by the two sources below
        raise NotImplementedError

    # --- used by the background thread ---
    def _update(self, position=False, **values):
        now = time.time()
        with self._lock:
            self._data.update(values)
            self._last_msg_time = now
            if position:
                self._last_pos_time = now

    # --- used by everyone else ---
    def get_snapshot(self):
        now = time.time()
        with self._lock:
            d = dict(self._data)
            last_msg = self._last_msg_time
            last_pos = self._last_pos_time

        link_ok = last_msg > 0 and (now - last_msg) <= config.TELEMETRY_LINK_TIMEOUT_SECONDS
        position_age = (now - last_pos) if last_pos > 0 else None

        lat, lon, fix = d.get("lat"), d.get("lon"), d.get("fix_type")
        # GPS is trusted only if: we have a position, it is recent, it is not
        # the (0, 0) "no position" value, and (if the drone reports it) the
        # GPS has at least a 3D fix.
        gps_ok = (
            lat is not None
            and lon is not None
            and position_age is not None
            and position_age <= config.GPS_STALE_SECONDS
            and not (lat == 0 and lon == 0)
            and (fix is None or fix >= 3)
        )

        return TelemetrySnapshot(
            drone=self.name,
            taken_at=now,
            source=self.source_name,
            link_ok=link_ok,
            gps_ok=gps_ok,
            lat=lat,
            lon=lon,
            alt_msl=d.get("alt_msl"),
            alt_rel=d.get("alt_rel"),
            heading=d.get("heading"),
            groundspeed=d.get("groundspeed"),
            battery_pct=d.get("battery_pct"),
            battery_v=d.get("battery_v"),
            fix_type=fix,
            satellites=d.get("satellites"),
            flight_mode=d.get("flight_mode"),
            armed=d.get("armed"),
            position_age=position_age,
        )


# ---------------------------------------------------------------------------
# Source 1: real MAVLink data
# ---------------------------------------------------------------------------
class MavlinkTelemetry(_TelemetrySource):
    source_name = "mavlink"

    def __init__(self, name, connection, system_id=None):
        super().__init__(name)
        self._connection = connection
        self._system_id = system_id

    def _run(self):
        """Connect, read messages, and reconnect if anything goes wrong."""
        while not self._stop_event.is_set():
            conn = None
            try:
                print(f"[{self.name}] Telemetry: opening {self._connection} ...")
                conn = mavutil.mavlink_connection(self._connection)
                self._read_loop(conn)
            except Exception as error:
                print(f"[{self.name}] Telemetry error: {error}. Retrying...")
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
            self._stop_event.wait(config.TELEMETRY_RECONNECT_SECONDS)

    def _read_loop(self, conn):
        streams_requested = False

        while not self._stop_event.is_set():
            msg = conn.recv_match(blocking=True, timeout=1.0)
            if msg is None:
                continue  # nothing arrived this second; check stop flag, retry

            msg_type = msg.get_type()
            if msg_type == "BAD_DATA":
                continue

            # --- Keep this drone's data separate from everything else ---
            source_system = msg.get_srcSystem()
            if source_system == 255:           # 255 = a ground station, not a drone
                continue
            if self._system_id is not None and source_system != self._system_id:
                continue                       # a different drone: ignore it

            if msg_type == "HEARTBEAT":
                if msg.type == mavutil.mavlink.MAV_TYPE_GCS:
                    continue
                armed = bool(msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
                self._update(flight_mode=self._mode_name(msg), armed=armed)

                # Ask the flight controller to send data regularly (once).
                if config.TELEMETRY_REQUEST_STREAMS and not streams_requested:
                    streams_requested = True
                    try:
                        conn.mav.request_data_stream_send(
                            msg.get_srcSystem(),
                            msg.get_srcComponent(),
                            mavutil.mavlink.MAV_DATA_STREAM_ALL,
                            config.TELEMETRY_RATE_HZ,
                            1,  # 1 = start sending
                        )
                    except Exception as error:
                        print(f"[{self.name}] Could not request data streams: {error}")

            elif msg_type == "GLOBAL_POSITION_INT":
                # lat/lon arrive as degrees x 10,000,000; altitudes in millimetres.
                heading = None if msg.hdg == 65535 else msg.hdg / 100.0
                self._update(
                    position=True,
                    lat=msg.lat / 1e7,
                    lon=msg.lon / 1e7,
                    alt_msl=msg.alt / 1000.0,
                    alt_rel=msg.relative_alt / 1000.0,
                    heading=heading,
                )

            elif msg_type == "GPS_RAW_INT":
                sats = None if msg.satellites_visible == 255 else msg.satellites_visible
                self._update(fix_type=msg.fix_type, satellites=sats)

            elif msg_type == "VFR_HUD":
                self._update(groundspeed=float(msg.groundspeed))

            elif msg_type == "SYS_STATUS":
                pct = None if msg.battery_remaining < 0 else int(msg.battery_remaining)
                volts = None if msg.voltage_battery in (65535, 0) else msg.voltage_battery / 1000.0
                self._update(battery_pct=pct, battery_v=volts)

    @staticmethod
    def _mode_name(heartbeat):
        """Turn the drone's mode number into a name like GUIDED (if known)."""
        try:
            names = mavutil.mode_mapping_bynumber(heartbeat.type)
            if names and heartbeat.custom_mode in names:
                return names[heartbeat.custom_mode]
        except Exception:
            pass
        return f"MODE {heartbeat.custom_mode}"


# ---------------------------------------------------------------------------
# Source 2: FAKE data for testing only
# ---------------------------------------------------------------------------
class SimulatedTelemetry(_TelemetrySource):
    """Moves a pretend drone in a slow circle. Each drone gets its own circle."""
    source_name = "simulated"

    def __init__(self, name, index):
        super().__init__(name)
        self._index = index

    def _run(self):
        start = time.time()
        battery = 100.0
        while not self._stop_event.is_set():
            t = time.time() - start
            angle = t * 0.1 + self._index * 2.1
            battery = max(5.0, 100.0 - t * 0.05)
            self._update(
                position=True,
                lat=config.SIM_BASE_LAT + self._index * 0.0006 + 0.0003 * math.sin(angle),
                lon=config.SIM_BASE_LON + self._index * 0.0006 + 0.0003 * math.cos(angle),
                alt_msl=50.0 + self._index * 5 + 2.0 * math.sin(t * 0.2),
                alt_rel=30.0 + self._index * 5 + 2.0 * math.sin(t * 0.2),
                heading=(math.degrees(angle) + 90) % 360,
                groundspeed=5.0,
                battery_pct=int(battery),
                battery_v=22.2,
                fix_type=3,
                satellites=12,
                flight_mode="SIMULATED",
                armed=True,
            )
            self._stop_event.wait(0.2)


# ---------------------------------------------------------------------------
# The manager: one source per drone (same role as video_manager.py)
# ---------------------------------------------------------------------------
class TelemetryManager:
    def __init__(self):
        self.mode = str(config.TELEMETRY_MODE).lower()
        self.sources = {}
        names = list(config.DRONE_STREAMS.keys())

        if self.mode == "simulated":
            print("[Telemetry] *** SIMULATED MODE: FAKE GPS data, not real drones ***")
            for index, name in enumerate(names):
                self.sources[name] = SimulatedTelemetry(name, index)

        elif self.mode == "mavlink":
            if mavutil is None:
                print("[Telemetry] pymavlink is not installed, so there is no GPS data.")
                print("            Install it with:  pip install pymavlink")
                return

            used_connections = {}
            for name in names:
                settings = config.TELEMETRY_STREAMS.get(name)
                if not settings:
                    print(f"[Telemetry] No TELEMETRY_STREAMS entry for {name} in config.py")
                    continue
                connection = settings["connection"]

                # Two drones on the same connection could be mixed up -> refuse.
                if connection in used_connections:
                    print(f"[Telemetry] ERROR: {name} and {used_connections[connection]} "
                          f"use the same connection '{connection}'. Give each drone "
                          f"its own connection. {name} will have NO GPS.")
                    continue
                used_connections[connection] = name

                self.sources[name] = MavlinkTelemetry(
                    name, connection, settings.get("system_id")
                )
        else:
            print(f"[Telemetry] Unknown TELEMETRY_MODE '{config.TELEMETRY_MODE}'. "
                  f"Use 'mavlink' or 'simulated'.")

    def start_all(self):
        for source in self.sources.values():
            source.start()

    def stop_all(self):
        for source in self.sources.values():
            source.stop()

    def get_snapshot(self, name):
        """Latest data for ONE drone. Always returns a snapshot (never None)."""
        source = self.sources.get(name)
        if source is None:
            return TelemetrySnapshot(
                drone=name, taken_at=time.time(), source=self.mode,
                link_ok=False, gps_ok=False,
            )
        return source.get_snapshot()

    def get_all(self):
        return {name: self.get_snapshot(name) for name in config.DRONE_STREAMS}