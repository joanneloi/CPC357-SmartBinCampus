# SmartBin Malaysia

CPC357 IoT Architecture and Smart Applications, Universiti Sains Malaysia, 2026/2027

A waste bin that measures how full it is, and a website that tells the crew which bins to empty, when, and in what order. One bin is real: an ESP32-S3 board with an ultrasonic sensor sends its level to ThingSpeak every 20 seconds. Another 93 simulated bins in 11 Malaysian areas show how the same system works for a city.

![Map of Malaysia with the state of every area](docs/img/map-malaysia.png)

*These screenshots were taken without internet, so the street map is missing. Online, the website shows OpenStreetMap streets behind the bins.*

## What it does

| For | Feature |
|---|---|
| Crew | **Map of Malaysia.** Choose an area, for example George Town, and see every bin as an icon: green is clean, orange is 60% or more, red is 90% or more, grey has no signal. |
| Crew | **Prediction.** Move the slider to see the expected colour of every bin up to 24 hours ahead. Each bin shows when it will be full, with an earliest and a latest time. |
| Crew | **Route.** Picks bins that are full or soon full, finds a short driving order on real roads and opens it in Google Maps or Waze. "Emptied" turns the bin green, and a wrong tap can be undone. |
| Crew | **Questions.** Type "Which bins in George Town are full tonight?" or "Bila Chowrasta Market penuh?" and the map shows the answer. |
| Crew | **Reasons.** Every bin has a priority from 0 to 100 and shows which facts gave it those points: level, time left, public reports, food waste, heavy rain. |
| Everyone with an account | **Alerts.** The website checks all bins every minute, also when nobody has it open. New problems appear under the bell: full bins, sudden dumping, silent sensors, an open lid, a bin marked as emptied that is still full, sensors that disagree with the public, fire. Real bins and fires can also go to Telegram. |
| Public | **QR report.** Scan the code on a bin and report overflow, smell, litter, damage or fire. No account is needed. |
| Manager | **Planning.** Busy hours and days, how often each bin needs a visit, suggested round times, your own times to try, a comparison of collection policies, and an honest test of the prediction. |
| Manager | **Records.** Who emptied which bin and when, trips, distance and CO₂ saved, and a CSV file for Excel. |
| Manager | **Manage.** Add, move and remove bins on the map, add new areas, connect more ESP32 boards, and create accounts. |

The map, route and report pages are in English and Bahasa Malaysia.

## Architecture

![Architecture](docs/img/architecture.png)

| Route on real roads | Records |
|---|---|
| ![Route](docs/img/route.png) | ![Records](docs/img/records.png) |
| **Question and answer** | **Add a bin** |
| ![Question](docs/img/question.png) | ![Manage](docs/img/manage.png) |

The methods are explained in [docs/ALGORITHMS.md](docs/ALGORITHMS.md).

## Set up

### 1. Install

Python 3.11 or newer is needed.

```bash
git clone https://github.com/joanneloi/CPC357-SmartBinCampus.git
cd CPC357-SmartBinCampus
python -m venv .venv
```

Turn the environment on, then install:

```bash
source .venv/bin/activate          # macOS and Linux
.venv\Scripts\activate             # Windows

pip install -r requirements.txt
```

### 2. Start the website

```bash
python run.py
```

Open http://127.0.0.1:8000. On the first visit you create the manager account. There is no default password. Crew accounts are made later under *Manage*.

The first start trains the prediction model, which takes about half a minute. Later starts are quick.

Internet is needed for the street map, road routes and rain. Without it the website still works: routes become straight-line estimates and it says so.

### 3. Connect the real bin

The website works without this part. Do it when you have the board and the sensor.

#### Step 1: Make the ThingSpeak channel

1. Sign in at [thingspeak.com](https://thingspeak.com), choose *New Channel*, and switch on fields 1 to 7. Keep the channel private.
2. Open the *API Keys* tab. The **write** key is for the board. The **read** key and the channel ID are for the website.

| Field | Content | Example |
|---|---|---|
| 1 | Distance to the waste, cm | 14.99 |
| 2 | Fill, % | 51.16 |
| 3 | Reading is valid, 0 or 1 | 1 |
| 4 | Good samples out of 5 | 5 |
| 5 | At 90% or more, 0 or 1 | 0 |
| 6 | Wi-Fi signal, dBm | -58 |
| 7 | Lid open for 60 s or more; sends 1 every 20 s until closed | 1 |

#### Step 2: Connect the parts

Unplug the USB cable first.

| Part | Pin on the board |
|---|---|
| SR04P TRIG | A3 (GPIO 5) |
| SR04P ECHO, through the resistor divider | A2 (GPIO 6) |
| Reed switch on the lid, other leg to GND | A4 |
| SR04P VCC and GND | supply and GND |

The board accepts at most 3.3 V on a pin, so do not connect ECHO without the divider. Fix the sensor above the centre of the bin, facing down. Fix the reed switch on the rim and the magnet on the lid.

![Wiring](docs/img/wiring.png)

#### Step 3: Fill in the Wi-Fi and the write key

Run this in the project folder, then open the new `setting.h` and fill in the Wi-Fi name, the password and the **write** key.

Windows:

```bat
copy arduino\SmartBin_ThingSpeak\setting.example.h arduino\SmartBin_ThingSpeak\setting.h
```

macOS and Linux:

```bash
cp -n arduino/SmartBin_ThingSpeak/setting.example.h arduino/SmartBin_ThingSpeak/setting.h
```

The board needs 2.4 GHz Wi-Fi with a name and a password. Campus Wi-Fi that asks for a user name does not work with this sketch; use a phone hotspot.

#### Step 4: Upload the sketch

1. In the Arduino IDE, open *Boards Manager* and install the newest **esp32** by Espressif Systems.
2. Open `arduino/SmartBin_ThingSpeak/SmartBin_ThingSpeak.ino`.
3. For the first upload, connect the board by USB, choose *Cytron Maker Feather AIoT S3* and its USB port, then press *Upload*.
4. Open the *Serial Monitor* at **115200** and close the lid. About every 20 seconds it shows:

```
Distance: 15.0 cm   Fill: 51 %
Upload OK, entry 123
```

The board now connects to the Wi-Fi in `setting.h` and starts wireless OTA. For later sketch updates, keep the computer and board on the same Wi-Fi network, choose *Tools > Port > Network Ports > SmartBin-ESP32* (or the board's displayed IP address) in the Arduino IDE, then press *Upload*. The USB port remains available if the network does not show the board. The board still needs power; only the data connection and firmware upload are wireless.

#### Step 5: Measure your own bin

1. Close the empty bin and note the distance. This is `EMPTY_CM` (ours is 26.5).
2. Fill it to the highest level you accept and note the distance. This is `FULL_CM` (ours is 4.0).
3. Change both numbers at the top of the sketch and upload it again.

#### Step 6: Connect the website

Run this in the project folder, then open the new `secrets.toml` and fill in the channel ID and the **read** key.

Windows:

```bat
copy .streamlit\secrets.example.toml .streamlit\secrets.toml
```

macOS and Linux:

```bash
cp -n .streamlit/secrets.example.toml .streamlit/secrets.toml
```

Stop the website with Ctrl+C and start it again with `python run.py`.

#### Step 7: Check that it works

- *Physical bin* says "Live: the bin is reporting normally."
- BIN001 shows LIVE on the map. NO DATA means that no reading is arriving.

#### Step 8: See a live prediction

Start with an empty bin. After every "Upload OK", add about 1 cm of waste and close the lid within 10 seconds. After five readings, about 1.5 minutes, *Physical bin* shows when the bin will reach 90%. A pause of more than 40 seconds between two readings starts the prediction again.

#### If the real bin does not work

| What you see | What to do |
|---|---|
| No port in the Arduino IDE | Use a USB cable that carries data, not only power. |
| "Connecting to Wi-Fi ... failed" | Check the name and the password in `setting.h`. Use 2.4 GHz. |
| "Invalid reading" | Check TRIG, ECHO, the divider and the supply of the sensor. |
| Serial Monitor repeatedly says "Lid open for ..." with the lid closed | Move the magnet closer to the reed switch and check A4 and GND. After 60 seconds open, the board sends a `field7=1` alert. |
| "Upload failed" | Check the **write** key. Let only one board send to a channel. |
| Website: "Cannot reach the cloud" | Check the internet, the channel ID and the **read** key in `secrets.toml`. |
| Website: "Device offline" | Check the power and the Wi-Fi of the board. |

**More boards.** Give each board its own ThingSpeak channel and write key. Then open *Manage*, place the bin on the map, choose *Real bin with an ESP32 and a ThingSpeak channel* and enter the channel ID and the read key. No code changes.

**Telegram (optional).** `secrets.example.toml` explains how to make a bot in three steps.

**Never upload `setting.h` or `secrets.toml`.** Both are in `.gitignore`.

### 4. Open it on a phone

```bash
python run.py --phone
```

Open the address it prints on a phone in the same Wi-Fi. Phones share their location only with HTTPS websites, so choose *Centre of the area* or *A point I tap on the map* as the start. Navigation in Google Maps and Waze uses the phone's own location and works normally.

To print QR stickers, open *Manage*, then *Print QR stickers*, from that same address.

### 5. Run the tests

```bash
python -m pytest
```

73 tests cover the physical bin, the prediction, the routes, accounts, alerts, records, questions and the website. They use no internet and do not touch your data.

## Real and simulated data

| | Real | Simulated |
|---|---|---|
| Bins | BIN001, and any you add with a channel | BIN002 to BIN094, and any you add without one |
| Source | ESP32 through ThingSpeak | `SmartBin_Web/simulator.py`, same result on every computer |
| Forecast | Straight line over the last 3 minutes, for the lab demonstration | Learned model, 1 to 48 hours ahead |
| On screen | LIVE, or NO DATA when no reading arrives | Simulated bin |

The model is trained and tested on simulated history. The results show that the method works. They do not show how accurate it would be in a real city.

## Files

```
run.py                        starts the website
arduino/SmartBin_ThingSpeak/  sketch for the board
SmartBin_Web/
  bins.json                   areas and bins, edit to add your own
  server.py                   pages and JSON API
  accounts.py                 login, crew and manager roles
  engine.py                   joins readings, prediction, alerts, priority and routes
  registry.py                 the bins, with the changes made on the Manage page
  live.py                     real bins from ThingSpeak
  analytics.py                checks readings, finds collections, short forecast
  schedule.py                 collection rounds and advice for BIN001
  simulator.py                the 93 simulated bins
  predictor.py                machine learning model
  train.py                    trains and tests the model
  impact.py                   compares collection policies, finds round times
  alerts.py                   sudden dumping
  watcher.py                  checks all bins every minute, bell and Telegram
  questions.py                answers questions in English and Malay
  priority.py                 the 0 to 100 score
  router.py                   road distances and visiting order
  weather.py                  rain in the next hours
  storage.py                  the SQLite database
  static/, templates/         web pages
tests/                        automated tests
docs/                         methods, diagram, screenshots
```

## When something goes wrong

| What you see | What to do |
|---|---|
| "Address already in use" | `python run.py --port 8080` |
| No streets behind the bins | Check the internet. Some company networks block openstreetmap.org. |
| "Road service not reached" | The free OSRM server is busy or blocked. Try again after a minute; the estimate still works. |
| BIN001 is grey | Open *Physical bin*. The message says whether the board, the lid, the sensor or the cloud is the problem. |
| BIN001 shows "Not connected yet" | `secrets.toml` is missing or in the wrong folder. It belongs in `.streamlit/`. |
| Bin positions are wrong | Edit `lat` and `lon` in `SmartBin_Web/bins.json`. |
| You forgot the manager password | Another manager can set a new one under *Manage*. If there is none, use the next line. |
| Start again from zero | Stop the website and delete `SmartBin_Web/data/smartbin.db`. This removes accounts, records and added bins. |

## Limits

- One physical bin. City-scale results come from simulation.
- One ultrasonic sensor measures the height of the waste at one point, not its volume or weight.
- The website uses HTTP on the local network. Put it behind HTTPS and a production server before a real deployment.
- The question box understands a fixed set of questions. It is not a chatbot.
- Alerts need the website to be running.
- Bin positions are near well-known places. They are not positions of real council bins.

## Data and libraries

- Street map and roads: © OpenStreetMap contributors, ODbL, through openstreetmap.org and the OSRM demo server
- State borders: Department of Statistics Malaysia, [data-open](https://github.com/dosm-malaysia/data-open), simplified
- Rain: [Open-Meteo](https://open-meteo.com)
- [Leaflet](https://leafletjs.com) (BSD-2-Clause) and the [Overpass](https://github.com/RedHatOfficial/Overpass) typeface (SIL OFL), both included
- Flask, NumPy, scikit-learn, holidays, segno, requests
