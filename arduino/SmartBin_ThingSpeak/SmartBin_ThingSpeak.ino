// SmartBin: measure fill and upload to ThingSpeak every 20 s
// Fields: 1 distance (cm), 2 fill (%), 3 valid, 4 good samples, 5 at 90% or more,
//         6 Wi-Fi signal (dBm), 7 lid left open
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include "setting.h"

const int TRIG_PIN = A3;        // GPIO 5
const int ECHO_PIN = A2;        // GPIO 6, through the resistor divider
const int REED_PIN = A4;   // replace with your GPIO number
const float EMPTY_CM = 26.5;
const float FULL_CM  = 4.0;
const unsigned long UPLOAD_MS = 20000;      // ThingSpeak accepts one message every 15 s
const unsigned long LID_ALERT_MS = 60000;   // must match LID_ALERT_AFTER in config.py
unsigned long lastUpload = 0;
unsigned long lastOpen = 0;
unsigned long openSince = 0;                // 0 while the lid is closed

float readDistance() {
  digitalWrite(TRIG_PIN, LOW);  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH); delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  unsigned long us = pulseIn(ECHO_PIN, HIGH, 30000);
  return us == 0 ? -1 : us * 0.0343 / 2.0;
}

bool connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return true;
  Serial.print("Connecting to Wi-Fi");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? " connected" : " failed");
  if (WiFi.status() != WL_CONNECTED) return false;
  configTime(0, 0, "pool.ntp.org");   // HTTPS needs the correct time
  struct tm t;
  getLocalTime(&t, 10000);
  return true;
}

void postToCloud(const String& body) {
  WiFiClientSecure tls;
  tls.useBuiltinCACertBundle();   // verifies the server certificate
  HTTPClient http;
  if (!http.begin(tls, "https://api.thingspeak.com/update")) return;
  http.setTimeout(8000);
  http.addHeader("Content-Type", "application/x-www-form-urlencoded");
  int status = http.POST(body);
  long entry = status == 200 ? http.getString().toInt() : 0;
  if (entry > 0) Serial.printf("Upload OK, entry %ld\n", entry);
  else Serial.printf("Upload failed, status %d\n", status);
  http.end();
}

void measureAndUpload() {
  float v[5];
  int n = 0;
  for (int i = 0; i < 5; i++) {
    float d = readDistance();
    if (d >= 2 && d <= 400) {
      int j = n++;
      while (j > 0 && v[j - 1] > d) { v[j] = v[j - 1]; j--; }
      v[j] = d;
    }
    delay(60);
  }
  if (digitalRead(REED_PIN) == HIGH) return;   // lid opened while measuring

  bool valid = n >= 3;
  float median = 0, fill = 0;
  if (valid) {
    median = (n % 2) ? v[n / 2] : (v[n / 2 - 1] + v[n / 2]) / 2;
    fill = constrain((EMPTY_CM - median) / (EMPTY_CM - FULL_CM) * 100, 0.0f, 100.0f);
    Serial.printf("Distance: %.1f cm   Fill: %.0f %%\n", median, fill);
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

  postToCloud(body);
}

void sendLidOpen() {
  if (!connectWiFi()) return;
  Serial.println("Lid open for more than 60 s - alert sent");
  postToCloud("api_key=" + String(WRITE_KEY) + "&field6=" + String(WiFi.RSSI()) + "&field7=1");
}

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(REED_PIN, INPUT_PULLUP);
  delay(2000);
  WiFi.mode(WIFI_STA);
  connectWiFi();
}

void loop() {
  if (digitalRead(REED_PIN) == HIGH) {   // lid open
    lastOpen = millis();
    if (openSince == 0) openSince = lastOpen;
    Serial.println("Lid open - skipped");
    if (lastOpen - openSince >= LID_ALERT_MS && lastOpen - lastUpload >= UPLOAD_MS) {
      sendLidOpen();
      lastUpload = millis();
    }
    delay(500);
    return;
  }
  openSince = 0;
  if (lastOpen != 0 && millis() - lastOpen < 3000) {   // let rubbish settle
    delay(50);
    return;
  }
  if (lastUpload == 0 || millis() - lastUpload >= UPLOAD_MS) {
    measureAndUpload();
    lastUpload = millis();
  }
  delay(50);
}
