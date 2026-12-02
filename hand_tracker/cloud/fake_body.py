"""FAKE BODY: pretends to be the ESP32. Polls /command and prints what the
board would do. Test the whole chain before grading day.
Run:  python cloud/fake_body.py
"""
import os
import time

import requests

BACKEND = os.environ.get("BACKEND_URL", "http://127.0.0.1:5000")
last = None
fails = 0

while True:
    try:
        c = requests.get(f"{BACKEND}/command", timeout=0.4).json()
        fails = 0
        line = (f"SERVO {c['angle']:3d}deg |{'#' * (c['angle'] // 6):<30}| "
                f"LEDS {'*' * c['leds']}{'.' * (5 - c['leds'])}  [{c['mode']}]")
    except (requests.RequestException, ValueError, KeyError):
        fails += 1
        line = ("BOARD: cloud unreachable -> servo holds, LEDs off  [cloud down]"
                if fails >= 10 else None)
    if line and line != last:
        print(line, flush=True)
        last = line
    time.sleep(0.1)
