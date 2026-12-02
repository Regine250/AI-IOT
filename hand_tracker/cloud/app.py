"""CLOUD: one truth. Takes observations from the brain, applies YOUR rules,
hands the board a command.  Run:  python cloud/app.py

  GET  /              Web Dashboard (Live visual status of Servo, LEDs & Brain)
  POST /observation   brain -> cloud   {"present": bool, "x": 0..1|null, "fingers": 0..5}
  GET  /command       board -> cloud   {"angle": 0..180, "leds": 0..5, "mode": "...", "seq": n}
  GET  /cmd           esp32 -> cloud   plain text "<angle> <leds> <mode>"
  GET  /status        you   -> cloud   full JSON state
"""
import threading
import time

from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)

# ---- your rules ----
ANGLE_MIN, ANGLE_MAX = 0, 180   # SG90: half a circle, nothing outside
INVERT = False                  # flip if the servo points the wrong way once mounted
DEADBAND_DEG = 3                # ignore changes smaller than this: no shivering
BRAIN_TIMEOUT_S = 1.0           # no observation for this long = brain offline
MAX_LEDS = 5

lock = threading.Lock()
state = {
    "angle": 90,          # held when the hand disappears
    "leds": 0,
    "present": False,
    "x": None,
    "fingers": 0,
    "last_obs": 0.0,      # brain heartbeat
    "seq": 0,             # bumps whenever the command changes
    "rejected": 0,
}


def x_to_angle(x):
    a = ANGLE_MIN + x * (ANGLE_MAX - ANGLE_MIN)
    if INVERT:
        a = ANGLE_MAX - (a - ANGLE_MIN)
    return int(round(min(max(a, ANGLE_MIN), ANGLE_MAX)))


def valid(obs):
    if not isinstance(obs, dict) or not isinstance(obs.get("present"), bool):
        return False
    f = obs.get("fingers")
    if not isinstance(f, int) or isinstance(f, bool) or not 0 <= f <= MAX_LEDS:
        return False
    x = obs.get("x")
    if obs["present"]:
        return isinstance(x, (int, float)) and not isinstance(x, bool) and 0.0 <= x <= 1.0
    return x is None


@app.post("/observation")
def observation():
    obs = request.get_json(silent=True)
    with lock:
        if not valid(obs):
            state["rejected"] += 1
            return jsonify(error="bad observation"), 400
        before = (state["angle"], state["leds"])
        state["present"] = obs["present"]
        state["fingers"] = obs["fingers"]
        state["x"] = obs["x"]
        state["last_obs"] = time.time()
        if obs["present"]:
            target = x_to_angle(obs["x"])
            if abs(target - state["angle"]) >= DEADBAND_DEG:
                state["angle"] = target
            state["leds"] = obs["fingers"]
        else:
            state["leds"] = 0            # hand gone: lights off, servo holds
        if (state["angle"], state["leds"]) != before:
            state["seq"] += 1
    return jsonify(ok=True)


def current_command():
    with lock:
        if time.time() - state["last_obs"] > BRAIN_TIMEOUT_S:
            mode, leds = "brain offline", 0
        elif not state["present"]:
            mode, leds = "no hand", 0
        else:
            mode, leds = "tracking", state["leds"]
        return state["angle"], leds, mode, state["seq"]


@app.get("/command")
def command():
    angle, leds, mode, seq = current_command()
    return jsonify(angle=angle, leds=leds, mode=mode, seq=seq)


@app.get("/cmd")
def cmd_text():
    # Plain text for the ESP32: "<angle> <leds> <mode>", e.g. "90 3 tracking"
    angle, leds, mode, _ = current_command()
    return f"{angle} {leds} {mode}", 200, {"Content-Type": "text/plain"}


@app.get("/status")
def status():
    with lock:
        s = dict(state)
    s["brain_age_s"] = round(time.time() - s["last_obs"], 2)
    return jsonify(s)


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Hand Tracker | Cloud Dashboard</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg: #0b0f19;
      --card-bg: rgba(22, 30, 49, 0.75);
      --card-border: rgba(255, 255, 255, 0.08);
      --accent: #38bdf8;
      --accent-glow: rgba(56, 189, 248, 0.35);
      --green: #22c55e;
      --green-glow: rgba(34, 197, 94, 0.4);
      --amber: #f59e0b;
      --red: #ef4444;
      --text: #f8fafc;
      --text-muted: #94a3b8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Outfit', sans-serif;
      background: radial-gradient(circle at 50% 0%, #172554 0%, var(--bg) 75%);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 2rem 1rem;
    }
    .container {
      width: 100%;
      max-width: 880px;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 2rem;
      border-bottom: 1px solid var(--card-border);
      padding-bottom: 1.25rem;
    }
    h1 {
      font-size: 1.75rem;
      font-weight: 700;
      background: linear-gradient(135deg, #fff 30%, var(--accent) 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }
    .badge {
      font-family: 'JetBrains Mono', monospace;
      font-size: 0.85rem;
      padding: 0.35rem 0.85rem;
      border-radius: 9999px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      transition: all 0.3s ease;
    }
    .badge-tracking { background: rgba(34, 197, 94, 0.15); color: var(--green); border: 1px solid var(--green); box-shadow: 0 0 12px var(--green-glow); }
    .badge-nohand { background: rgba(245, 158, 11, 0.15); color: var(--amber); border: 1px solid var(--amber); }
    .badge-offline { background: rgba(239, 68, 68, 0.15); color: var(--red); border: 1px solid var(--red); }
    
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 1.25rem;
      margin-bottom: 1.5rem;
    }
    .card {
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: 1rem;
      padding: 1.5rem;
      backdrop-filter: blur(12px);
      box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
      position: relative;
      overflow: hidden;
    }
    .card-title {
      font-size: 0.9rem;
      color: var(--text-muted);
      text-transform: uppercase;
      letter-spacing: 0.08em;
      font-weight: 600;
      margin-bottom: 1rem;
      display: flex;
      justify-content: space-between;
    }
    .stat-val {
      font-size: 3rem;
      font-weight: 700;
      font-family: 'JetBrains Mono', monospace;
      color: var(--text);
      line-height: 1;
    }
    .stat-unit {
      font-size: 1.2rem;
      color: var(--text-muted);
      font-weight: 400;
    }
    
    /* Gauge bar */
    .gauge-track {
      height: 12px;
      background: rgba(255, 255, 255, 0.1);
      border-radius: 6px;
      margin-top: 1.25rem;
      position: relative;
      overflow: hidden;
    }
    .gauge-fill {
      height: 100%;
      background: linear-gradient(90deg, #38bdf8, #818cf8);
      border-radius: 6px;
      width: 50%;
      transition: width 0.15s ease;
      box-shadow: 0 0 10px var(--accent-glow);
    }
    
    /* LEDs display */
    .leds-row {
      display: flex;
      justify-content: space-between;
      gap: 0.5rem;
      margin-top: 1rem;
    }
    .led-pill {
      flex: 1;
      height: 48px;
      border-radius: 8px;
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid rgba(255, 255, 255, 0.1);
      display: flex;
      align-items: center;
      justify-content: center;
      font-family: 'JetBrains Mono', monospace;
      font-weight: 600;
      color: var(--text-muted);
      transition: all 0.2s ease;
    }
    .led-pill.active {
      background: #22c55e;
      color: #000;
      box-shadow: 0 0 16px var(--green-glow);
      border-color: #4ade80;
    }
    
    /* Info Table & ESP helper */
    .info-card {
      margin-top: 1.25rem;
      font-family: 'JetBrains Mono', monospace;
      font-size: 0.85rem;
    }
    .info-row {
      display: flex;
      justify-content: space-between;
      padding: 0.5rem 0;
      border-bottom: 1px solid rgba(255, 255, 255, 0.05);
    }
    .code-box {
      background: rgba(0, 0, 0, 0.4);
      padding: 0.75rem 1rem;
      border-radius: 8px;
      border: 1px solid rgba(255, 255, 255, 0.1);
      margin-top: 0.75rem;
      word-break: break-all;
      color: #38bdf8;
    }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>Hand Tracker System</h1>
        <p style="color: var(--text-muted); font-size: 0.9rem; margin-top: 4px;">Real-Time Cloud State & Microcontroller Gateway</p>
      </div>
      <div id="statusBadge" class="badge badge-offline">Connecting...</div>
    </header>

    <div class="grid">
      <!-- SERVO CARD -->
      <div class="card">
        <div class="card-title">
          <span>Servo Angle</span>
          <span style="font-family: 'JetBrains Mono'">GPIO 13</span>
        </div>
        <div class="stat-val"><span id="angleVal">90</span><span class="stat-unit">°</span></div>
        <div class="gauge-track">
          <div id="gaugeFill" class="gauge-fill"></div>
        </div>
        <div style="display: flex; justify-content: space-between; margin-top: 6px; font-size: 0.75rem; color: var(--text-muted); font-family: 'JetBrains Mono';">
          <span>0° (Left)</span>
          <span>90°</span>
          <span>180° (Right)</span>
        </div>
      </div>

      <!-- LEDS CARD -->
      <div class="card">
        <div class="card-title">
          <span>Fingers & LEDs</span>
          <span style="font-family: 'JetBrains Mono'">5 LEDs (32, 33, 25, 26, 27)</span>
        </div>
        <div class="stat-val"><span id="ledsVal">0</span><span class="stat-unit">/ 5</span></div>
        <div class="leds-row">
          <div class="led-pill" id="led1">1</div>
          <div class="led-pill" id="led2">2</div>
          <div class="led-pill" id="led3">3</div>
          <div class="led-pill" id="led4">4</div>
          <div class="led-pill" id="led5">5</div>
        </div>
      </div>
    </div>

    <div class="card info-card">
      <div class="card-title">System & Microcontroller Diagnostics</div>
      <div class="info-row">
        <span style="color: var(--text-muted);">Hand Detected (Vision):</span>
        <span id="presentVal" style="color: #fff;">No</span>
      </div>
      <div class="info-row">
        <span style="color: var(--text-muted);">Palm Normalized X:</span>
        <span id="xVal" style="color: #fff;">-</span>
      </div>
      <div class="info-row">
        <span style="color: var(--text-muted);">Brain Heartbeat Age:</span>
        <span id="ageVal" style="color: #fff;">-</span>
      </div>
      <div class="info-row">
        <span style="color: var(--text-muted);">ESP32 Plaintext Output (/cmd):</span>
        <span id="cmdVal" style="color: #38bdf8;">-</span>
      </div>
      <div style="margin-top: 1rem;">
        <span style="color: var(--text-muted);">Arduino .ino CMD_URL Endpoint:</span>
        <div class="code-box" id="endpointBox">http://.../cmd</div>
      </div>
    </div>
  </div>

  <script>
    const angleVal = document.getElementById('angleVal');
    const gaugeFill = document.getElementById('gaugeFill');
    const ledsVal = document.getElementById('ledsVal');
    const statusBadge = document.getElementById('statusBadge');
    const presentVal = document.getElementById('presentVal');
    const xVal = document.getElementById('xVal');
    const ageVal = document.getElementById('ageVal');
    const cmdVal = document.getElementById('cmdVal');
    const endpointBox = document.getElementById('endpointBox');

    endpointBox.innerText = `${window.location.origin}/cmd`;

    async function pollStatus() {
      try {
        const res = await fetch('/status');
        if (!res.ok) throw new Error('status error');
        const data = await res.json();

        // Angle
        angleVal.innerText = data.angle;
        gaugeFill.style.width = `${(data.angle / 180) * 100}%`;

        // LEDs
        const count = data.leds;
        ledsVal.innerText = count;
        for (let i = 1; i <= 5; i++) {
          const el = document.getElementById(`led${i}`);
          if (i <= count) {
            el.classList.add('active');
          } else {
            el.classList.remove('active');
          }
        }

        // Diagnostics
        presentVal.innerText = data.present ? 'Yes (Tracking)' : 'No';
        xVal.innerText = data.x !== null ? data.x.toFixed(3) : 'null';
        ageVal.innerText = `${data.brain_age_s}s ago`;

        // Mode badge
        let mode = 'tracking';
        if (data.brain_age_s > 1.0) {
          mode = 'brain offline';
          statusBadge.className = 'badge badge-offline';
          statusBadge.innerText = 'BRAIN OFFLINE';
        } else if (!data.present) {
          mode = 'no hand';
          statusBadge.className = 'badge badge-nohand';
          statusBadge.innerText = 'NO HAND DETECTED';
        } else {
          statusBadge.className = 'badge badge-tracking';
          statusBadge.innerText = 'ACTIVE TRACKING';
        }

        cmdVal.innerText = `${data.angle} ${data.leds} ${mode}`;
      } catch (err) {
        statusBadge.className = 'badge badge-offline';
        statusBadge.innerText = 'SERVER OFFLINE';
      }
    }

    setInterval(pollStatus, 100);
    pollStatus();
  </script>
</body>
</html>
"""


@app.get("/")
def dashboard():
    return render_template_string(DASHBOARD_HTML)


if __name__ == "__main__":
    # 0.0.0.0 so the ESP32 on the same WiFi can reach it
    app.run(host="0.0.0.0", port=5000, threaded=True)
