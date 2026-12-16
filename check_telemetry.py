"""
check_telemetry.py
-------------------
A small test tool: prints each drone's live GPS/telemetry in the terminal,
once per second, WITHOUT opening the video window.

Use it to check that GPS is arriving and that each drone shows its OWN data.
Run:   python check_telemetry.py        (press Ctrl+C to stop)
"""

import time

from drone_telemetry import TelemetryManager


def main():
    manager = TelemetryManager()
    manager.start_all()
    try:
        while True:
            print("-" * 60)
            for name, snap in manager.get_all().items():
                if snap.gps_ok:
                    alt = f"{snap.alt_msl:.1f} m" if snap.alt_msl is not None else "--"
                    print(f"{name}: GPS OK  lat {snap.lat:.7f}  lon {snap.lon:.7f}  alt {alt}")
                elif snap.link_ok:
                    print(f"{name}: link OK, but GPS UNAVAILABLE (no fix / no position yet)")
                else:
                    print(f"{name}: NO TELEMETRY LINK")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        manager.stop_all()


if __name__ == "__main__":
    main()