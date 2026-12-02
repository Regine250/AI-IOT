"""BRAIN: webcam -> MediaPipe Hands -> (hand x, finger count) -> POST to cloud.

The brain only OBSERVES. It never decides servo angles or LED states;
that is the cloud's job. Run:  python brain/hand_tracker.py
"""
import math
import os
import sys
import time
import urllib.request
from collections import Counter, deque

import cv2
import mediapipe as mp
import requests

BACKEND = os.environ.get("BACKEND_URL", "http://127.0.0.1:5000")
CAM_INDEX = int(os.environ.get("CAM_INDEX", 0))

# ---- your tuning ----
ALPHA = 0.25        # EMA smoothing of x. Lower = smoother but laggier.
FINGER_WINDOW = 5   # finger count = majority vote of last N frames (kills flicker)
SEND_HZ = 15        # observations per second sent to the cloud (also a heartbeat)
DETECT_CONF = 0.7

PALM = [0, 5, 9, 13, 17]       # wrist + finger bases: stable while fingers move
TIPS, PIPS = [8, 12, 16, 20], [6, 10, 14, 18]

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)
]


def dist(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def count_fingers(lm):
    # Four fingers: tip above its middle joint (image y grows downward).
    n = sum(1 for t, p in zip(TIPS, PIPS) if lm[t].y < lm[p].y)
    # Thumb: extended if its tip is farther from the pinky base than its own joint.
    # Works for left and right hands without knowing which one it is.
    if dist(lm[4], lm[17]) > dist(lm[3], lm[17]):
        n += 1
    return n


def draw_hand_landmarks(frame, landmarks):
    h, w = frame.shape[:2]
    # Draw landmark connections
    for start_idx, end_idx in HAND_CONNECTIONS:
        pt1 = (int(landmarks[start_idx].x * w), int(landmarks[start_idx].y * h))
        pt2 = (int(landmarks[end_idx].x * w), int(landmarks[end_idx].y * h))
        cv2.line(frame, pt1, pt2, (0, 255, 0), 2)
    # Draw landmark joints
    for pt in landmarks:
        cx, cy = int(pt.x * w), int(pt.y * h)
        cv2.circle(frame, (cx, cy), 4, (0, 0, 255), -1)


class HandDetector:
    """Wrapper that supports both legacy mp.solutions.hands and modern MediaPipe Tasks API."""

    def __init__(self):
        self.legacy = hasattr(mp, "solutions") and hasattr(mp.solutions, "hands")
        if self.legacy:
            self.detector = mp.solutions.hands.Hands(
                max_num_hands=1,
                min_detection_confidence=DETECT_CONF,
                min_tracking_confidence=0.5
            )
        else:
            from mediapipe.tasks.python import vision, BaseOptions
            model_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hand_landmarker.task")
            if not os.path.exists(model_path):
                print("Downloading MediaPipe hand tracking model...")
                url = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
                urllib.request.urlretrieve(url, model_path)
            options = vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=model_path),
                num_hands=1,
                min_hand_detection_confidence=DETECT_CONF
            )
            self.detector = vision.HandLandmarker.create_from_options(options)

    def process(self, frame_bgr):
        if self.legacy:
            res = self.detector.process(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
            if res.multi_hand_landmarks:
                return res.multi_hand_landmarks[0].landmark
            return None
        else:
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
            res = self.detector.detect(mp_img)
            if res.hand_landmarks:
                return res.hand_landmarks[0]
            return None

    def close(self):
        if self.legacy and hasattr(self.detector, "close"):
            self.detector.close()


def main():
    cap = cv2.VideoCapture(CAM_INDEX)
    if not cap.isOpened():
        raise SystemExit(f"Cannot open camera {CAM_INDEX}")

    session = requests.Session()
    x_smooth = None
    votes = deque(maxlen=FINGER_WINDOW)
    last_send = 0.0
    cloud_status = "not sent yet"

    detector = HandDetector()

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("camera read failed")
                break
            frame = cv2.flip(frame, 1)  # mirror: your right is the screen's right
            lm = detector.process(frame)

            present = lm is not None
            fingers = 0
            if present:
                x = sum(lm[i].x for i in PALM) / len(PALM)
                x = min(max(x, 0.0), 1.0)
                x_smooth = x if x_smooth is None else ALPHA * x + (1 - ALPHA) * x_smooth
                votes.append(count_fingers(lm))
                fingers = Counter(votes).most_common(1)[0][0]
                draw_hand_landmarks(frame, lm)
                h, w = frame.shape[:2]
                cv2.line(frame, (int(x_smooth * w), 0), (int(x_smooth * w), h), (0, 255, 255), 2)
            else:
                votes.clear()

            now = time.time()
            if now - last_send >= 1.0 / SEND_HZ:
                payload = {
                    "present": present,
                    "x": round(x_smooth, 3) if (present and x_smooth is not None) else None,
                    "fingers": fingers,
                }
                try:
                    r = session.post(f"{BACKEND}/observation", json=payload, timeout=0.3)
                    cloud_status = "cloud ok" if r.ok else f"cloud said {r.status_code}"
                except requests.RequestException:
                    cloud_status = "CLOUD DOWN"
                last_send = now

            label = (f"x={x_smooth:.2f} fingers={fingers}" if present and x_smooth is not None
                     else "no hand")
            cv2.putText(frame, f"{label} | {cloud_status}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.imshow("Hand tracker brain (q to quit)", frame)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
    finally:
        detector.close()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
