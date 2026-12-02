# Project 4 — Hand tracker

The servo points at your hand, left edge of the picture = 0°, right edge = 180°.
The five LEDs show how many fingers you hold up.

```
 BRAIN (laptop)                 CLOUD (laptop, Flask)               BODY (ESP32)
 webcam -> MediaPipe Hands  --POST /observation-->  rules  <--GET /command--  servo + 5 LEDs + OLED
 x of palm, finger count        one truth: angle, leds, mode         every 100 ms
```

## Run it at home (fake body)

```
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt                      # Python 3.9–3.12
python cloud/app.py          # terminal 1
python brain/hand_tracker.py # terminal 2 (webcam window, q to quit)
python cloud/fake_body.py    # terminal 3: prints what the board would do
```
Move your hand left→right: the `SERVO` bar sweeps. Hold up fingers: `LEDS` fill.
`http://127.0.0.1:5000/status` shows the full state.

## Grading day

1. Put laptop and ESP32 on the same WiFi. If the lab WiFi blocks device-to-device
   traffic, use your phone's hotspot for both.
2. Find the laptop IP (`ipconfig` / `ifconfig`), put it in `CMD_URL` in
   `body/hand_tracker/hand_tracker.ino`, set `WIFI_SSID` / `WIFI_PASS`.
3. Allow Python through the laptop firewall (port 5000).
4. Test from your phone's browser: `http://<laptop-ip>:5000/cmd` must answer, e.g. `90 0 brain offline`.
5. Wire, upload, run cloud + brain. Serial Monitor at 115200.

Arduino libraries: **ESP32Servo**, **Adafruit SSD1306** + **Adafruit GFX**
(only if `USE_OLED 1`). Board: *ESP32 Dev Module*.

## Wiring

| Part | ESP32 pin | Notes |
|---|---|---|
| Servo signal (orange) | GPIO 13 | |
| Servo + (red) | VIN / 5V | not 3.3V |
| Servo − (brown) | GND | |
| LED 1–5 (+ leg) | GPIO 32, 33, 25, 26, 27 (in that order) | each through a 220 Ω resistor, − leg to GND |
| OLED SDA / SCL | GPIO 21 / 22 | VCC 3.3V, GND; address 0x3C |

All grounds shared.

## Each tier in plain words

- **Brain.** MediaPipe finds 21 points on the hand. I take the average x of the wrist
  and the four finger bases (the palm) — not the fingertip, so raising fingers doesn't
  move the servo. x is smoothed with an EMA (α = 0.25). A finger is "up" if its tip is
  above its middle joint; the thumb is "out" if its tip is farther from the pinky base
  than its own joint. The count is a majority vote over 5 frames. The brain only reports
  what it sees; it decides nothing.
- **Cloud.** My rules: x 0..1 → angle 0..180, clamped. Changes under 3° are ignored
  (deadband: no shivering). Fingers → number of LEDs lit. Hand gone → LEDs off, servo
  holds its last angle. No observation for 1 s → "brain offline". Bad input (x outside
  0..1, fingers not 0..5) is rejected with 400 and never reaches the board.
- **Body.** Asks `GET /cmd` ten times a second. The answer is plain text, `angle leds mode`
  (e.g. `90 3 tracking`), read with `sscanf`.
  Writes the servo only when the angle changes. Clamps everything again (0–180, 0–5).
  OLED shows the mode, the angle and the LED count.

## How it fails (say these first)

- **Two hands / someone behind you:** tracks one hand, maybe the wrong one (`max_num_hands=1`).
- **Hand at the frame edge:** half-visible hand → shaky finger count. Stay inside the frame.
- **Tilted or sideways hand:** the "tip above joint" rule assumes an upright hand; the thumb rule is the weakest.
- **Bad light / backlit window:** detection drops, mode goes to "no hand", LEDs off.
- **Lag:** smoothing + 15 Hz send + 10 Hz poll ≈ 150–250 ms. That's the price of no jitter.
- **Brain crashes:** after 1 s the cloud says "brain offline"; LEDs off, servo holds.
- **Cloud down:** after ~1 s of failed polls the board shows "cloud down", LEDs off, servo holds.
- **WiFi lost:** board shows "no wifi", LEDs off, reconnects on its own.
- **Servo twitches / ESP32 resets when the servo moves:** the servo pulls too much current
  from USB. Use a separate 5V supply for the servo, grounds shared.
- **Servo points the wrong way:** it depends on how it's mounted; set `INVERT = True` in `cloud/app.py`.

## Make it yours

Tune `ALPHA`, `DEADBAND_DEG`, `BRAIN_TIMEOUT_S`, the pins. Copy these files into your
finger-counter folder layout if the lab expects that structure.
