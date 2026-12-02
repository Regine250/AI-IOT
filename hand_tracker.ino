#include <WiFi.h>
#include <HTTPClient.h>
#include <ESP32Servo.h>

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

// ---- pins ----
#define SERVO_PIN   13
#define LED1_PIN    32   // LED pins sit next to each other on the board
#define LED2_PIN    33   // in this order: 32, 33, 25, 26, 27
#define LED3_PIN    25
#define LED4_PIN    26
#define LED5_PIN    27
// OLED: SDA 21, SCL 22

#define POLL_MS     100    // ask the cloud 10 times a second
#define MAX_FAILS   10     // about 1 second of failures = cloud down

int ledPins[5] = {LED1_PIN, LED2_PIN, LED3_PIN, LED4_PIN, LED5_PIN};

Servo servo;
int currentAngle = 90;
int currentLeds = 0;
int fails = 0;
unsigned long lastPoll = 0;
char mode[32] = "boot";
bool oledOk = false;

void setLeds(int n) {
  for (int i = 0; i < 5; i++) {
    digitalWrite(ledPins[i], (i < n) ? HIGH : LOW);
  }
  currentLeds = n;
}

void showOled() {
#if USE_OLED
  if (!oledOk) {
    return;
  }
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);

  display.setTextSize(1);
  display.setCursor(0, 0);
  display.println(mode);

  display.setTextSize(2);
  display.setCursor(0, 20);
  display.print(currentAngle);
  display.print(" deg");

  display.setCursor(0, 44);
  display.print("LEDs ");
  display.print(currentLeds);

  display.display();
#endif
}

void connectWiFi() {
  strcpy(mode, "wifi...");
  showOled();

  WiFi.disconnect();
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
    delay(250);
    Serial.print(".");
  }

  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("WIFI OK, IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("WIFI FAILED, retrying...");
  }
}

void setup() {
  Serial.begin(115200);

  for (int i = 0; i < 5; i++) {
    pinMode(ledPins[i], OUTPUT);
  }
  setLeds(0);

  servo.setPeriodHertz(50);
  servo.attach(SERVO_PIN, 500, 2400);   // SG90 pulse range
  servo.write(currentAngle);

#if USE_OLED
  oledOk = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  if (!oledOk) {
    Serial.println("OLED NOT FOUND");
  }
#endif

  WiFi.mode(WIFI_STA);
  connectWiFi();

  Serial.println("HAND TRACKER READY");
}

void loop() {

  // 1. No WiFi: LEDs off, servo holds, reconnect
  if (WiFi.status() != WL_CONNECTED) {
    strcpy(mode, "no wifi");
    setLeds(0);
    showOled();
    connectWiFi();
    return;
  }

  // 2. Not time to poll yet
  if (millis() - lastPoll < POLL_MS) {
    return;
  }
  lastPoll = millis();

  // 3. Ask the cloud: answer looks like "90 3 tracking"
  HTTPClient http;
  http.setTimeout(400);
  http.begin(CMD_URL);
  int code = http.GET();

  if (code == 200) {
    char body[64];
    http.getString().toCharArray(body, sizeof(body));

    int angle, leds;
    char newMode[32];

    if (sscanf(body, "%d %d %31[^\n]", &angle, &leds, newMode) == 3) {
      fails = 0;
      angle = constrain(angle, 0, 180);
      leds = constrain(leds, 0, 5);
      strcpy(mode, newMode);

      if (angle != currentAngle) {      // write only on change: no jitter
        servo.write(angle);
        currentAngle = angle;
      }
      if (leds != currentLeds) {
        setLeds(leds);
      }

      Serial.print("ANGLE: ");
      Serial.print(currentAngle);
      Serial.print("  LEDS: ");
      Serial.print(currentLeds);
      Serial.print("  MODE: ");
      Serial.println(mode);
    } else {
      fails++;
      Serial.println("BAD ANSWER FROM CLOUD");
    }
  } else {
    fails++;
    Serial.print("GET FAILED: ");
    Serial.println(code);
  }
  http.end();

  // 4. Cloud down: LEDs off, servo holds
  if (fails >= MAX_FAILS) {
    strcpy(mode, "cloud down");
    if (currentLeds != 0) {
      setLeds(0);
    }
  }

  showOled();
}
