"""Unified Launcher for Hand Tracker System.

Runs both the Cloud Backend (Flask) and Brain (MediaPipe Vision) in one command,
and displays your laptop's local IP to easily configure the ESP32.
"""
import os
import socket
import sys
import threading
import time

# Ensure project root is in python path
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from cloud.app import app
from brain.hand_tracker import main as run_brain


def get_local_ip():
    """Finds the local IP of the machine on the local Wi-Fi network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Dummy connection to determine route IP
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def start_cloud_server():
    import logging
    # Suppress verbose Flask logs in console so CV output is clean
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.WARNING)
    app.run(host="0.0.0.0", port=5000, threaded=True, use_reloader=False)


if __name__ == "__main__":
    local_ip = get_local_ip()

    print("=" * 60)
    print("       HAND TRACKER - UNIFIED RUNNER")
    print("=" * 60)
    print(f"[*] Local IP Address: {local_ip}")
    print(f"[*] Cloud URL:        http://{local_ip}:5000")
    print(f"[*] ESP32 CMD URL:    http://{local_ip}:5000/cmd")
    print(f"[*] Web Status:       http://{local_ip}:5000/status")
    print("=" * 60)
    print(f"--> In body/hand_tracker/hand_tracker.ino, ensure line 17 is:")
    print(f'    #define CMD_URL "http://{local_ip}:5000/cmd"')
    print("=" * 60)
    print("Starting Cloud Server in background...")

    cloud_thread = threading.Thread(target=start_cloud_server, daemon=True)
    cloud_thread.start()

    time.sleep(1)  # Brief pause for server startup
    print("Starting Brain (Webcam & Hand Tracking)...")
    print("Press 'q' or 'ESC' in the camera window to exit.\n")

    try:
        run_brain()
    except KeyboardInterrupt:
        print("\nShutting down Hand Tracker System...")
    finally:
        print("System stopped.")
