"""Downloads train and weather data in the background so the display never waits on the network."""
import logging
import threading
import time

from open_meteo_connector import OpenMeteoConnector
from utils import fetch_train_feed, load_stop_names

log = logging.getLogger(__name__)

TRAIN_INTERVAL = 15          # seconds between train downloads
WEATHER_INTERVAL = 10 * 60   # seconds between weather downloads
WEATHER_RETRY = 60           # seconds before retrying a failed weather download
TRAIN_MAX_AGE = 5 * 60       # stop showing predictions older than this
WEATHER_MAX_AGE = 2 * 60 * 60


def _fetch_weather(latitude, longitude):
    return OpenMeteoConnector(latitude, longitude).get_response()


class DataService:
    def __init__(self, config, fetch_trains=None, fetch_weather=None):
        if fetch_trains is None:
            stop_names = load_stop_names()
            fetch_trains = lambda route, station: fetch_train_feed(route, station, stop_names)

        self._fetch_trains = fetch_trains
        self._fetch_weather = fetch_weather or _fetch_weather

        self._lock = threading.Lock()
        self._stopping = threading.Event()
        self._wake_trains = threading.Event()
        self._wake_weather = threading.Event()

        self._config = config
        self._trains = {}
        self._trains_at = 0
        self._weather = None
        self._weather_at = 0

    def start(self):
        for name, refresh, wake in (
            ("trains", self.refresh_trains, self._wake_trains),
            ("weather", self.refresh_weather, self._wake_weather),
        ):
            threading.Thread(target=self._run, args=(refresh, wake), name=name, daemon=True).start()

    def stop(self):
        self._stopping.set()
        self._wake_trains.set()
        self._wake_weather.set()

    def set_config(self, config):
        """Switch stations: drop the old station's trains and download again right away."""
        with self._lock:
            self._config = config
            self._trains = {}
            self._trains_at = 0
        self._wake_trains.set()
        self._wake_weather.set()

    def trains(self):
        with self._lock:
            if time.monotonic() - self._trains_at > TRAIN_MAX_AGE:
                return {}
            return self._trains

    def weather(self):
        with self._lock:
            if time.monotonic() - self._weather_at > WEATHER_MAX_AGE:
                return None
            return self._weather

    def refresh_trains(self):
        """Download once. Returns the number of seconds to wait before the next download."""
        config = self._config
        try:
            trains = self._fetch_trains(config['route']['id'], config['station']['id'])
        except Exception as e:  # keep the display running whatever goes wrong
            log.warning("Train update failed: %s", e)
            return TRAIN_INTERVAL

        with self._lock:
            # Discard the result if the station changed while downloading
            if config is self._config:
                self._trains = trains
                self._trains_at = time.monotonic()
        return TRAIN_INTERVAL

    def refresh_weather(self):
        """Download once. Returns the number of seconds to wait before the next download."""
        config = self._config
        try:
            weather = self._fetch_weather(config['station']['latitude'], config['station']['longitude'])
        except Exception as e:
            log.warning("Weather update failed: %s", e)
            return WEATHER_RETRY

        with self._lock:
            if config is self._config:
                self._weather = weather
                self._weather_at = time.monotonic()
        return WEATHER_INTERVAL

    def _run(self, refresh, wake):
        while not self._stopping.is_set():
            wake.clear()
            wake.wait(refresh())
