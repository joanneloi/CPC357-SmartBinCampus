import os
import tempfile

# Tests never touch the real database, the real channel or the internet.
os.environ["SMARTBIN_DATA"] = tempfile.mkdtemp(prefix="smartbin-test-")
os.environ["OSRM_URL"] = "http://127.0.0.1:9"
os.environ["WEATHER_URL"] = "http://127.0.0.1:9"
os.environ["THINGSPEAK_URL"] = "http://127.0.0.1:9"
os.environ["SMARTBIN_CHANNEL_ID"] = "1"
os.environ["SMARTBIN_READ_KEY"] = "test"
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"

from datetime import datetime, timedelta  # noqa: E402

import pytest  # noqa: E402

from SmartBin_Web import accounts, live, registry, storage  # noqa: E402
from SmartBin_Web.config import MYT  # noqa: E402
from SmartBin_Web.engine import Engine  # noqa: E402
from SmartBin_Web.server import create_app  # noqa: E402
from SmartBin_Web.simulator import World  # noqa: E402
from SmartBin_Web.train import train  # noqa: E402

NOW = datetime(2026, 12, 28, 15, 30, tzinfo=MYT)


@pytest.fixture(scope="session")
def world():
    return World(NOW.date())


@pytest.fixture(scope="session")
def trained(world):
    """A smaller training run, enough to check quality."""
    return train(world, examples=60000, progress=lambda text: None)


@pytest.fixture
def feed(monkeypatch):
    """Set what the fake ThingSpeak answers: feed(records) or feed(error=...)."""
    live._feeds.clear()

    def set_feed(records=(), error=None):
        def download(bin_id, results):
            if error:
                raise error
            return list(records)
        monkeypatch.setattr(live, "download", download)
        for one in live._feeds.values():
            one.clear()
    set_feed()
    return set_feed


@pytest.fixture
def engine(trained, feed):
    with storage.database() as db:
        for table in ("collections", "reports", "trips", "notices", "users", "bin_changes",
                      "area_changes", "readings"):
            db.execute(f"DELETE FROM {table}")
    registry._changed()
    e = Engine(*trained, clock=lambda: e.time)
    e.time = NOW
    return e


@pytest.fixture
def app(engine):
    return create_app(engine)


def logged_in(app, name, role):
    accounts.create(name, "a-long-password", role)
    c = app.test_client()
    assert c.post("/login", data={"name": name, "password": "a-long-password"}).status_code == 302
    return c


@pytest.fixture
def client(app):
    """A browser where a manager is logged in."""
    return logged_in(app, "boss", "manager")


@pytest.fixture
def crew(app):
    return logged_in(app, "ali", "crew")


@pytest.fixture
def visitor(app):
    """A browser without an account."""
    return app.test_client()


@pytest.fixture
def ago():
    """A UTC time some seconds before the real present."""
    return lambda s: storage.now() - timedelta(seconds=s)
