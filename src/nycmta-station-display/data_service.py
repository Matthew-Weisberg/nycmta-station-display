"""Downloads train, weather and alert data in the background so the display never waits on the network."""
import logging
import threading
import time

from alerts import fetch_alerts
from open_meteo_connector import OpenMeteoConnector
from utils import fetch_train_feed, load_stop_names

log = logging.getLogger(__name__)


class _Source:
    """One kind of data: how to download it, how often, and how long it stays usable."""

    def __init__(self, name, fetch, interval, retry, max_age):
        self.name = name
        self.fetch = fetch
        self.interval = interval
        self.retry = retry
        self.max_age = max_age
        self.wake = threading.Event()
        self.clear()

    def clear(self):
        self.value = None
        self.updated_at = 0


class DataService:
    def __init__(self, config, fetch_trains=None, fetch_weather=None, fetch_alerts=fetch_alerts):
        if fetch_trains is None:
            stop_names = load_stop_names()
            fetch_trains = lambda route, station: fetch_train_feed(route, station, stop_names)
        if fetch_weather is None:
            fetch_weather = lambda lat, lon: OpenMeteoConnector(lat, lon).get_response()

        self._config = config
        self._lock = threading.Lock()
        self._stopping = threading.Event()

        # All times in seconds
        self._trains = _Source(
            "Train", lambda c: fetch_trains(c['route']['id'], c['station']['id']),
            interval=15, retry=15, max_age=5 * 60)
        self._weather = _Source(
            "Weather", lambda c: fetch_weather(c['station']['latitude'], c['station']['longitude']),
            interval=10 * 60, retry=60, max_age=2 * 60 * 60)
        self._alerts = _Source(
            "Alert", lambda c: fetch_alerts(),
            interval=60, retry=30, max_age=15 * 60)

    def start(self):
        for source in (self._trains, self._weather, self._alerts):
            threading.Thread(target=self._run, args=(source,), name=source.name, daemon=True).start()

    def stop(self):
        self._stopping.set()
        for source in (self._trains, self._weather, self._alerts):
            source.wake.set()

    def set_config(self, config):
        """Switch stations: drop the old station's trains and download again right away."""
        with self._lock:
            self._config = config
            self._trains.clear()
        self._trains.wake.set()
        self._weather.wake.set()  # alerts already cover every line

    def trains(self):
        return self._latest(self._trains) or {}

    def weather(self):
        """Latest weather, or None if unavailable."""
        return self._latest(self._weather)

    def alerts(self):
        """Alerts for every line, or None if unavailable. Narrow down with alerts_for()."""
        return self._latest(self._alerts)

    def _latest(self, source):
        with self._lock:
            if time.monotonic() - source.updated_at > source.max_age:
                return None
            return source.value

    def _refresh(self, source):
        """Download once. Returns the number of seconds to wait before the next download."""
        config = self._config
        try:
            value = source.fetch(config)
        except Exception as e:  # keep the display running whatever goes wrong
            log.warning("%s update failed: %s", source.name, e)
            return source.retry

        with self._lock:
            # Discard the result if the station changed while downloading
            if config is self._config or source is self._alerts:
                source.value = value
                source.updated_at = time.monotonic()
        return source.interval

    def _run(self, source):
        while not self._stopping.is_set():
            source.wake.clear()
            source.wake.wait(self._refresh(source))
