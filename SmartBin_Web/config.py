"""
Settings shared by every module.

Secrets are read from environment variables first, then from
.streamlit/secrets.toml, so the website and the original Streamlit dashboard
use one file. Neither place is committed to Git.
"""

import os
import tomllib
from datetime import timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("SMARTBIN_DATA", PACKAGE / "data"))
SECRETS = ROOT / ".streamlit" / "secrets.toml"

MYT = timezone(timedelta(hours=8))

# Map colours. FULL_AT matches the 90% threshold in the Arduino sketch.
NEAR_FULL_AT = 60
FULL_AT = 90

# BIN001 is offline after this many seconds without a message.
OFFLINE_AFTER = 90
LID_ALERT_AFTER = 60        # must match LID_ALERT_MS in the Arduino sketch

# Routing assumptions, used only when the road service cannot be reached.
ROAD_FACTOR = 2.0           # road km per straight-line km, see docs/ALGORITHMS.md
CITY_SPEED_KMH = 25
SERVICE_MINUTES = 3         # time to empty one bin
CO2_KG_PER_KM = 2.4         # diesel waste truck, JRC on-road study in Milan

OSRM_URL = os.environ.get("OSRM_URL", "https://router.project-osrm.org")
WEATHER_URL = os.environ.get("WEATHER_URL", "https://api.open-meteo.com/v1/forecast")
THINGSPEAK_URL = os.environ.get("THINGSPEAK_URL", "https://api.thingspeak.com")


def secret(name):
    """Return one secret, or None when it has not been set."""
    value = os.environ.get(f"SMARTBIN_{name.upper()}")
    if value:
        return value
    try:
        value = tomllib.loads(SECRETS.read_text(encoding="utf-8")).get(name)
    except (OSError, tomllib.TOMLDecodeError):
        return None
    return str(value) if value not in (None, "") else None
