"""Downloads train, weather and alert data in the background so the display never waits on the network."""
import logging
import threading
import time

from alerts import fetch_alerts
from open_meteo_connector import OpenMeteoConnector
from stations import complex_of
from utils import TrainFetcher

log = logging.getLogger(__name__)

NO_TRAINS = {}  # one shared object, so screens can tell that nothing changed


class _Source:
    """One kind of data: how to download it, how often, and how long it stays usable."""

    def __init__(self, name, key, fetch, interval, retry, max_age):
        """key(config): the part of the config this data depends on"""
        self.name = name
        self.key = key
        self.fetch = fetch
        self.interval = interval
        self.retry = retry
        self.max_age = max_age
        self.wake = threading.Event()
        self.clear()

    def clear(self):
        self.value = None
        self.updated_at = 0
        self.tried = False  # whether a download has finished, even if it failed


class DataService:
    def __init__(self, config, fetch_trains=None, fetch_weather=None, fetch_alerts=fetch_alerts):
        fetch_trains = fetch_trains or TrainFetcher().fetch
        fetch_weather = fetch_weather or (lambda lat, lon: OpenMeteoConnector(lat, lon).get_response())

        self._config = config
        self._lock = threading.Lock()
        self._stopping = threading.Event()

        # All times in seconds
        self._trains = _Source(
            "Train",
            # Connected stations are downloaded together, so moving between them needs no download
            key=lambda c: complex_of(c['station']['id']),
            fetch=lambda c: fetch_trains(c['station']['id']),
            interval=15, retry=15, max_age=5 * 60)
        self._weather = _Source(
            "Weather",
            # To about a kilometer: stations closer than that share their weather
            key=lambda c: tuple(round(float(c['station'][k]), 2) for k in ('latitude', 'longitude')),
            fetch=lambda c: fetch_weather(c['station']['latitude'], c['station']['longitude']),
            interval=10 * 60, retry=60, max_age=2 * 60 * 60)
        self._alerts = _Source(
            "Alert",
            key=lambda c: None,  # one download covers every line
            fetch=lambda c: fetch_alerts(),
            interval=60, retry=30, max_age=15 * 60)

    def start(self):
        for source in (self._trains, self._weather, self._alerts):
            threading.Thread(target=self._run, args=(source,), name=source.name, daemon=True).start()

    def stop(self):
        self._stopping.set()
        for source in (self._trains, self._weather, self._alerts):
            source.wake.set()

    def set_config(self, config):
        """Switch stations, downloading right away whatever the new station needs."""
        with self._lock:
            old, self._config = self._config, config
            stale = [source for source in (self._trains, self._weather, self._alerts)
                     if source.key(old) != source.key(config)]
            if self._trains in stale:
                self._trains.clear()  # weather stays up until the new forecast arrives
        for source in stale:
            source.wake.set()

    def trains(self):
        """Trains for every line at the station. {} if unavailable, None while first loading."""
        trains = self._latest(self._trains)
        if trains is None and self._trains.tried:
            return NO_TRAINS
        return trains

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
            with self._lock:
                source.tried = source.key(config) == source.key(self._config)
            return source.retry

        with self._lock:
            # Discard the result if the station changed while downloading
            if source.key(config) == source.key(self._config):
                source.value = value
                source.tried = True
                source.updated_at = time.monotonic()
        return source.interval

    def _run(self, source):
        while not self._stopping.is_set():
            source.wake.clear()
            source.wake.wait(self._refresh(source))
