# Methods

Each part has its own file and its own tests, so it can be explained and checked alone.

## 1. Collection cycles of BIN001 (`analytics.py`)

A drop of 40 points or more to 25% or less starts a candidate. Three valid low readings in a row confirm a collection. The forecast then uses readings from the new cycle only, so waste from before the collection cannot disturb it.

## 2. Short forecast of BIN001 (`analytics.py`)

A line `F(t) = m t + b` is fitted to the last three minutes. The time to 90% is `(90 - fill) / m`. The forecast is withheld when there are fewer than five readings, when `m < 1` point per minute or when `R² < 0.5`.

## 3. Learned prediction, 1 to 48 hours (`predictor.py`)

**Question.** How much waste will this bin receive in the next *h* hours?

**Model.** Gradient-boosted trees (`HistGradientBoostingRegressor`). Three models with the quantile loss give the 10%, 50% and 90% quantile. The middle one gives the expected time a bin becomes full. The outer two give the earliest and latest time. A monotonic constraint makes sure that more hours never mean less waste.

**Inputs.** 16 numbers known at the time of prediction: type of place, hours ahead, hour and weekday now and then, public holiday now and then (by state), waste added in the last 3 and 24 hours, the average of the last 7 days, the same hours yesterday, last week and over 4 weeks, and how today and this week compare with usual.

**Full bins.** A full bin hides what people still try to throw in. Those hours are filled with the bin's own average for that hour, and are not used as training answers.

**Split by time.** 120 days: the first 28 only fill the inputs, the next 57 train the trees, 14 calibrate the window, and the last 21 test the result. Nothing is shuffled between these parts.

**Calibration.** The outer quantiles are moved by the error seen on the calibration weeks (conformalized quantile regression, by hours ahead). The target is that the window holds 80% of outcomes.

**Result on the test weeks** (`python -m SmartBin_Web.train`):

| Average error in fill, looking ahead | 1 h | 3 h | 6 h | 12 h | 24 h | 48 h | Time of 90% |
|---|---|---|---|---|---|---|---|
| SmartBin model | 0.9 | 1.5 | 2.6 | 4.2 | 6.7 | 10.6 | 2.6 h |
| Average of the last 4 weeks | 0.9 | 1.7 | 3.0 | 4.8 | 7.8 | 12.4 | 2.7 h |
| Straight line from the last 3 h | 1.6 | 4.4 | 10.4 | 21.9 | 38.5 | 63.3 | 17.1 h |

The model is about 14% better than the best simple method over all hours, and far better than a straight line, which cannot know that the night is quiet. For the time of 90% the gain over the 4-week average is small. The window held 81% of outcomes.

## 4. Sudden dumping (`alerts.py`)

An hour is an alert when it adds at least 15 points and at least three times the usual amount for that hour plus 4 points. In the test weeks it found 17 of 20 simulated dumping events with 4 false alarms.

## 5. Priority score (`priority.py`)

| Part | Points |
|---|---|
| Level | 45 × fill / 90, at most 45 |
| Time to 90% | 30 × e^(-hours / 8) |
| Public reports | 7.5 each, at most 15 |
| Food waste nearby | 5 × fill / 60, at most 5 |
| Heavy rain in 6 h, outdoor bin at 60% or more | 5 |

Heavy rain counts because it washes litter from an overfull bin into the drains. Heavy means 5 mm or more in total with a chance of 60% or more. The weights are our choice and are easy to change.

## 6. Route (`router.py`)

1. Choose bins that are full or predicted to reach 90% within the chosen hours. If the vehicle is small, take the most urgent bins that fit.
2. Ask OSRM for the driving time between all points. One-way streets make this matrix asymmetric.
3. Start with every possible first stop, continue with the nearest neighbour, and improve each order with 2-opt and or-opt. Keep the shortest.

On real road data for George Town (`tests/osrm_george_town.json`), 60 random sets of 7 stops all gave the best possible route, compared with trying every order.

Without the road service, distance is straight-line distance × 2.0. That factor is the median of 83 real road legs between our bins, measured with OSRM on 28 December 2026.

## 7. Four policies on the same waste (`impact.py`)

93 simulated bins, 20 test days:

| Policy | Hours at 90% or more | Visits | Distance |
|---|---|---|---|
| Every bin, once a day | 3,597 | 1,860 | 6,160 km |
| Every bin, twice a day | 450 | 3,720 | 12,320 km |
| Only bins at 80%, twice a day | 4,847 | 1,188 | 5,445 km |
| SmartBin prediction, twice a day | 951 | 1,700 | 6,954 km |

- Against one round a day: 74% less time full and 9% fewer visits, but 13% more driving, because there are two rounds.
- Against two rounds a day: 54% fewer visits and 44% less driving, but about twice as many hours full.
- Against a fixed 80% threshold: 80% less time full, for 43% more visits and 28% more driving. A threshold reacts too late when the next round is 12 hours away.

CO₂ is distance × 2.4 kg per km, the average measured on diesel waste trucks in Milan by the European Commission's Joint Research Centre (publication JRC68367). It is not a Malaysian figure.

## 8. When should the rounds be? (`impact.py`)

The planning page suggests round times. The search tries every even hour (for two rounds, pairs at least 6 hours apart) on the two calibration weeks and keeps the times with the fewest hours full. The numbers below are from the later test weeks, so the choice and the result use different data.

| Rounds, 20 test days | Hours at 90% or more | Visits | Distance |
|---|---|---|---|
| Every bin at 07:00 | 3,597 | 1,860 | 6,160 km |
| Every bin at 14:00 | 1,820 | 1,860 | 6,160 km |
| Prediction at 14:00 | 1,943 | 1,592 | 5,528 km |
| Every bin at 12:00 and 22:00 | 437 | 3,720 | 12,320 km |
| Prediction at 12:00 and 22:00 | 744 | 1,705 | 7,153 km |

- With one round a day, most of the gain comes from the better time: 49% fewer hours full. Prediction then saves 14% of the visits and 10% of the driving, for 7% more hours full.
- Together, prediction at 14:00 is better than every bin at 07:00 in all three numbers: 46% fewer hours full, 14% fewer visits, 10% less driving.
- With two rounds a day, prediction halves the visits (-54%) and cuts driving by 42%, for more hours full (744 against 437).

These times fit the simulated waste. A city would run the search again on its own readings.

## 9. Alerts (`watcher.py`)

Every minute the server compares the problems of now with the open notices. A problem that is new becomes one notice, and a problem that is gone ends its notice, so nobody gets the same message every minute. Telegram receives problems of real bins and every fire report, not the simulated bins.

## 10. Questions (`questions.py`)

The question is searched for a place (area, state or bin, with small spelling mistakes allowed), a time ("tonight", "at 8pm", "dalam 3 jam", "esok pagi") and what is asked (full, when, first, level, clean, worst, rain, problems, route). The answer is a sentence filled with the same data as the map. When nothing fits, it says so and shows examples. It is a set of rules, not a language model, so it cannot invent an answer.
