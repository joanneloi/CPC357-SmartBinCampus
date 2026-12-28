"""
Rain in the next hours for every area (Open-Meteo, free, no key).

Heavy tropical rain washes litter from an overfull outdoor bin into the drains,
so an outdoor bin that is nearly full should be emptied before the rain.
The forecast is fetched in the background; the website works without it.
"""

import logging

import requests

from SmartBin_Web.background import Refresher
from SmartBin_Web.config import WEATHER_URL
from SmartBin_Web.registry import areas

log = logging.getLogger(__name__)
HOURS = 6
HEAVY_MM = 5                # total rain in the next 6 hours
LIKELY = 60                 # highest hourly chance, %


def _fetch():
    places = list(areas().values())
    try:
        r = requests.get(WEATHER_URL, timeout=8, params={
            "latitude": ",".join(str(a["lat"]) for a in places),
            "longitude": ",".join(str(a["lon"]) for a in places),
            "hourly": "precipitation,precipitation_probability",
            "forecast_hours": HOURS, "timezone": "Asia/Kuala_Lumpur"})
        r.raise_for_status()
        rain = {}
        for a, body in zip(places, r.json(), strict=True):
            hourly = body["hourly"]
            mm = sum(v or 0 for v in hourly["precipitation"])
            chance = max(v or 0 for v in hourly["precipitation_probability"])
            rain[a["id"]] = {"mm": round(mm, 1), "chance": int(chance),
                             "heavy": mm >= HEAVY_MM and chance >= LIKELY}
        return rain
    except (requests.RequestException, KeyError, TypeError, ValueError) as e:
        log.warning("Weather not used: %s", type(e).__name__)
        return {}


_forecast = Refresher(_fetch, keep=30 * 60, empty={})


def rain():
    """Latest rain forecast by area id. Empty when it is not available."""
    return _forecast.get(first=2)
