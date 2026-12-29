
// ============================================================
// SmartBin Campus
// Wireless OTA + Ultrasonic Fill Monitoring + ThingSpeak
// Board: Maker Feather AIoT S3 (ESP32-S3)
// Upload: USB initially, then Wi-Fi OTA
// ============================================================

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <ArduinoOTA.h>
#include "setting.h"

// ---------------- PIN CONFIGURATION ----------------
const int TRIG_PIN = A3;       // GPIO 5
const int ECHO_PIN = A2;       // GPIO 6, resistor voltage divider
const int REED_PIN = A4;       // Reed switch

// ---------------- BIN CONFIGURATION ----------------
const float EMPTY_CM = 26.5;
const float FULL_CM  = 4.0;

// ---------------- TIMING ----------------
unsigned long lastUpload = 0;
unsigned long lastOpen = 0;
unsigned long openSince = 0;

const unsigned long UPLOAD_INTERVAL = 20000;
const unsigned long LID_ALERT_TIME = 60000;

// ---------------- OTA CONFIGURATION ----------------
const char* OTA_HOSTNAME = "SmartBin-ESP32";
bool otaStarted = false;

// Handle OTA while waiting
void delayWithOTA(unsigned long duration) {
  unsigned long start = millis();

  while (millis() - start < duration) {
    if (otaStarted && WiFi.status() == WL_CONNECTED) {
      ArduinoOTA.handle();
    }
    delay(10);
  }
}

// ---------------- OTA INITIALIZATION ----------------
void setupOTA() {
  if (otaStarted || WiFi.status() != WL_CONNECTED) return;

  ArduinoOTA.setHostname(OTA_HOSTNAME);

  // Optional: set an OTA password
  // ArduinoOTA.setPassword("your-ota-password");

  ArduinoOTA.onStart([]() {
    Serial.println("\nOTA update started...");
  });

  ArduinoOTA.onEnd([]() {
    Serial.println("\nOTA update completed!");
  });

  ArduinoOTA.onProgress([](unsigned int progress,
                           unsigned int total) {
    Serial.printf("OTA Progress: %u%%\r",
                  (progress * 100) / total);
  });

  ArduinoOTA.onError([](ota_error_t error) {
    Serial.printf("\nOTA Error [%u]: ", error);

    if (error == OTA_AUTH_ERROR)
      Serial.println("Authentication failed");
    else if (error == OTA_BEGIN_ERROR)
      Serial.println("Begin failed");
    else if (error == OTA_CONNECT_ERROR)
      Serial.println("Connection failed");
    else if (error == OTA_RECEIVE_ERROR)
      Serial.println("Receive failed");
    else if (error == OTA_END_ERROR)
      Serial.println("End failed");
  });

  ArduinoOTA.begin();
  otaStarted = true;

  Serial.println("OTA ready!");
  Serial.print("OTA Hostname: ");
  Serial.println(OTA_HOSTNAME);

  Serial.print("ESP32 IP Address: ");
  Serial.println(WiFi.localIP());
}

// ---------------- ULTRASONIC SENSOR ----------------
float readDistance() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);

  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);

  digitalWrite(TRIG_PIN, LOW);

  unsigned long us = pulseIn(ECHO_PIN, HIGH, 30000);

  return us == 0 ? -1 : us * 0.0343 / 2.0;
}

// ---------------- WIFI CONNECTION ----------------
bool connectWiFi() {

  if (WiFi.status() == WL_CONNECTED) {
    setupOTA();
    return true;
  }

  Serial.print("Connecting to Wi-Fi");

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  unsigned long start = millis();

  while (WiFi.status() != WL_CONNECTED &&
         millis() - start < 15000) {

    Serial.print(".");
    delay(500);
  }

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println(" failed");
    return false;
  }

  Serial.println(" connected!");

  Serial.print("IP Address: ");
  Serial.println(WiFi.localIP());

  configTime(0, 0, "pool.ntp.org");

  struct tm t;
  getLocalTime(&t, 10000);

  // Start OTA once Wi-Fi is connected
  setupOTA();

  return true;
}

// ---------------- THINGSPEAK UPLOAD ----------------
void measureAndUpload() {

  float v[5];
  int n = 0;

  for (int i = 0; i < 5; i++) {

    if (otaStarted) ArduinoOTA.handle();

    float d = readDistance();

    if (d >= 2 && d <= 400) {

      int j = n++;

      while (j > 0 && v[j - 1] > d) {
        v[j] = v[j - 1];
        j--;
      }

      v[j] = d;
    }

    delayWithOTA(60);
  }

  if (digitalRead(REED_PIN) == HIGH) return;

  bool valid = n >= 3;

  float median = 0;
  float fill = 0;

  if (valid) {

    median = (n % 2)
      ? v[n / 2]
      : (v[n / 2 - 1] + v[n / 2]) / 2;

    fill = constrain(
      (EMPTY_CM - median) /
      (EMPTY_CM - FULL_CM) * 100,
      0.0f,
      100.0f
    );

    Serial.printf(
      "Distance: %.1f cm | Fill: %.0f %%\n",
      median, fill
    );

  } else {
    Serial.println("Invalid reading");
  }

  if (!connectWiFi()) return;

  String body = "api_key=" + String(WRITE_KEY);

  body += "&field3=" + String(valid ? 1 : 0);
  body += "&field4=" + String(n);
  body += "&field6=" + String(WiFi.RSSI());

  if (valid) {
    body += "&field1=" + String(median, 2);
    body += "&field2=" + String(fill, 2);
    body += "&field5=" + String(fill >= 90 ? 1 : 0);
  }

  WiFiClientSecure tls;
  tls.useBuiltinCACertBundle();

  HTTPClient http;

  if (!http.begin(
        tls,
        "https://api.thingspeak.com/update"
      )) return;

  http.setTimeout(8000);

  http.addHeader(
    "Content-Type",
    "application/x-www-form-urlencoded"
  );

  int status = http.POST(body);

  long entry = status == 200
    ? http.getString().toInt()
    : 0;

  if (entry > 0)
    Serial.printf("Upload OK, entry %ld\n", entry);
  else
    Serial.printf("Upload failed, status %d\n", status);

  http.end();

  if (otaStarted) ArduinoOTA.handle();
}

// ---------------- LID OPEN ALERT ----------------
void uploadLidOpen() {

  if (!connectWiFi()) return;

  WiFiClientSecure tls;
  tls.useBuiltinCACertBundle();

  HTTPClient http;

  if (!http.begin(
        tls,
        "https://api.thingspeak.com/update"
      )) return;

  http.setTimeout(8000);

  http.addHeader(
    "Content-Type",
    "application/x-www-form-urlencoded"
  );

  int status = http.POST(
    "api_key=" + String(WRITE_KEY) + "&field7=1"
  );

  long entry = status == 200
    ? http.getString().toInt()
    : 0;

  if (entry > 0)
    Serial.printf("Lid alert sent, entry %ld\n", entry);
  else
    Serial.printf("Lid alert failed, status %d\n", status);

  http.end();

  if (otaStarted) ArduinoOTA.handle();
}

// ---------------- SETUP ----------------
void setup() {

  Serial.begin(115200);

  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(REED_PIN, INPUT_PULLUP);

  delay(2000);

  WiFi.mode(WIFI_STA);

  connectWiFi();

  Serial.println("--------------------------------");
  Serial.println("SmartBin Campus Started");
  Serial.println("Wireless OTA enabled");
  Serial.println("--------------------------------");
}

// ---------------- MAIN LOOP ----------------
void loop() {

  // Always check for wireless firmware updates
  if (otaStarted && WiFi.status() == WL_CONNECTED) {
    ArduinoOTA.handle();
  }

  // LID OPEN
  if (digitalRead(REED_PIN) == HIGH) {

    if (openSince == 0)
      openSince = millis();

    lastOpen = millis();

    unsigned long openMs = millis() - openSince;

    Serial.printf(
      "Lid open for %lu s\n",
      openMs / 1000
    );

    if (openMs >= LID_ALERT_TIME &&
        millis() - lastUpload >= UPLOAD_INTERVAL) {

      uploadLidOpen();

      lastUpload = millis();
    }

    delayWithOTA(500);
    return;
  }

  // LID CLOSED
  openSince = 0;

  // Wait for rubbish to settle
  if (lastOpen != 0 &&
      millis() - lastOpen < 3000) {

    delayWithOTA(50);
    return;
  }

  // Upload sensor readings every 20 seconds
  if (lastUpload == 0 ||
      millis() - lastUpload >= UPLOAD_INTERVAL) {

    measureAndUpload();

    lastUpload = millis();
  }

  delayWithOTA(50);
}
