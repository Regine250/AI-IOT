#include <WiFi.h>
#include <HTTPClient.h>
#include <ESP32Servo.h>
#include <Servo.h>

#define USE_OLED  1        // 0 = no OLED

#if USE_OLED
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
Adafruit_SSD1306 display(128, 64, &Wire, -1);
#endif

// ---- change on grading day ----
#define WIFI_SSID   "AIM"
#define WIFI_PASS   "regos123456789"
#define CMD_URL     "http://192.168.194.152:5000/cmd"   // laptop IP

/*
  BODY: ESP32 hand tracker
  Every 100 ms it asks the backend "what now?" and obeys:
    - servo points where the hand is (0-180)
    - LEDs light one per finger (0-5)

  Library needed (Arduino IDE > Library Manager): "ESP32Servo" by Kevin Harrington

  Wiring (all LEDs: GPIO -> 220 ohm resistor -> LED long leg, LED short leg -> GND)
    Servo signal (orange) -> GPIO 13
    Servo power  (red)    -> 5V / VIN pin
    Servo ground (brown)  -> GND       (must share GND with the ESP32)
    LED 1 -> GPIO 25   LED 2 -> GPIO 26   LED 3 -> GPIO 27
    LED 4 -> GPIO 32   LED 5 -> GPIO 33
*/
#include <WiFi.h>
#include <HTTPClient.h>
#include <ESP32Servo.h>

// ====== CHANGE THESE 3 LINES ON GRADING DAY ======
#define WIFI_SSID   "AIM"
#define WIFI_PASS   "regos123456789"
#define CMD_URL     "http://192.168.194.152:5000/cmd"   // laptop IP


const int SERVO_PIN = 13;
const int LED_PINS[5] = {25, 26, 27, 32, 33};
const int POLL_MS = 100;
const int MAX_FAILS = 10;      // ~1 second of failures = treat as lost

Servo servo;
int lastAngle = -1;
int failCount = 0;

void showLeds(int count) {
  for (int i = 0; i < 5; i++) digitalWrite(LED_PINS[i], i < count ? HIGH : LOW);
}

void connectWifi() {
  Serial.print("Connecting to WiFi");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  int blink = 0;
  while (WiFi.status() != WL_CONNECTED) {
    showLeds(blink++ % 2 ? 1 : 0);          // LED 1 blinks while connecting
    delay(300);
    Serial.print(".");
  }
  showLeds(0);
  Serial.print("\nConnected, board IP: ");
  Serial.println(WiFi.localIP());
}

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < 5; i++) pinMode(LED_PINS[i], OUTPUT);
  showLeds(0);

  servo.setPeriodHertz(50);                  // SG90 = 50 Hz
  servo.attach(SERVO_PIN, 500, 2400);        // pulse range in microseconds
  servo.write(90);                           // start in the middle

  connectWifi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {       // lost WiFi: safe state, then reconnect
    showLeds(0);
    connectWifi();
  }

  HTTPClient http;
  http.begin(SERVER_URL);
  http.setTimeout(800);
  int code = http.GET();

  if (code == 200) {
    String body = http.getString();          // e.g. "120,3,1"
    int angle, leds, present;
    if (sscanf(body.c_str(), "%d,%d,%d", &angle, &leds, &present) == 3) {
      angle = constrain(angle, 0, 180);      // SG90 turns half a circle, never more
      leds  = constrain(leds, 0, 5);
      if (angle != lastAngle) {              // only move when it changed (no shiver)
        servo.write(angle);
        lastAngle = angle;
      }
      showLeds(leds);
      failCount = 0;
      Serial.printf("angle=%d leds=%d hand=%d\n", angle, leds, present);
    }
  } else {
    failCount++;
    Serial.printf("GET failed (code %d)\n", code);
    if (failCount >= MAX_FAILS) showLeds(0); // backend lost: LEDs off, servo stays put
  }
  http.end();
  delay(POLL_MS);
}