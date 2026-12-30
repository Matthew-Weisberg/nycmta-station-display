import logging
import os
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests
import toml

import gtfs_realtime_pb2
from routes import base_line, line_group, normalize_route
from stations import complex_of, feeds_for, stop_name

log = logging.getLogger(__name__)

REQUEST_TIMEOUT = 10  # seconds
DEPARTED_GRACE = 30   # keep showing a train as "now" for this many seconds

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'config.toml')


def load_config(config_path=CONFIG_PATH):
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Missing config file at {config_path}")
    config = toml.load(config_path)
    if 'favorites' in config:  # what selected stations were called at first
        config.setdefault('selected_stations', config.pop('favorites'))
    return config


def update_config(changes, config_path=CONFIG_PATH):
    """
    Apply several settings in one write and return the new config.

    Args:
        changes (dict): colon-delimited key path -> value (e.g. {"station:latitude": "40.7"}).
    """
    config = load_config(config_path)

    for key_path, value in changes.items():
        *parents, last = key_path.split(":")
        d = config
        for key in parents:
            if not isinstance(d.get(key), dict):
                d[key] = {}
            d = d[key]
        d[last] = value

    # Replace the file in one step so losing power mid-write can't corrupt it
    temp_path = config_path + '.tmp'
    with open(temp_path, 'w', encoding='utf-8') as f:
        toml.dump(config, f)
    os.replace(temp_path, config_path)

    return config


class TrainFetcher:
    """
    Downloads the trains for every line at a station, including connected stations.
    Lines are spread over several MTA feeds; if one fails, its last good trains are kept.
    """
    MAX_AGE = 5 * 60  # seconds to keep using a feed's last good trains

    def __init__(self):
        self._last = {}  # feed url -> (station_ids, time, trains)

    def fetch(self, station_id):
        station_ids = complex_of(station_id)
        urls = sorted(feeds_for(station_ids))
        if not urls:
            raise ValueError(f"No feed found for station {station_id}")

        with ThreadPoolExecutor(len(urls)) as pool:
            downloads = {url: pool.submit(fetch_feed, url) for url in urls}

        results = []
        error = None
        for url, download in downloads.items():
            try:
                trains = extract_trains(download.result(), station_ids)
                self._last[url] = (station_ids, time.monotonic(), trains)
                results.append(trains)
            except Exception as e:
                error = e
                log.warning("Feed failed: %s", e)

        if not results:
            raise error

        for url, (ids, fetched_at, trains) in self._last.items():
            failed = url in downloads and downloads[url].exception() is not None
            if failed and ids == station_ids and time.monotonic() - fetched_at < self.MAX_AGE:
                results.append(trains)

        return {direction: sorted((train for trains in results for train in trains.get(direction, [])),
                                  key=lambda train: train['arrival_time'])
                for direction in ('N', 'S')}


def fetch_feed(feed_url):
    response = requests.get(feed_url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(response.content)
    return feed


def extract_trains(feed, station_ids):
    """Return {'N': [...], 'S': [...]} with each direction's trains in arrival order."""
    trains = defaultdict(list)

    for entity in feed.entity:
        if not entity.HasField('trip_update'):
            continue

        trip = entity.trip_update.trip
        stops = entity.trip_update.stop_time_update

        for stu in stops:
            station_id, direction = stu.stop_id[:-1], stu.stop_id[-1:]
            if station_id not in station_ids or direction not in ('N', 'S'):
                continue

            arrival_time = stu.arrival.time or stu.departure.time
            if not arrival_time:
                continue

            # A trip's last stop is where the train is actually going today
            trains[direction].append({
                'trip_id': trip.trip_id,
                'route_id': normalize_route(trip.route_id),
                'line': base_line(trip.route_id),
                'station_id': station_id,
                'arrival_time': arrival_time,
                'destination': stop_name(stops[-1].stop_id),
            })

    for direction in trains:
        trains[direction].sort(key=lambda train: train['arrival_time'])

    return dict(trains)


def _upcoming(trains, now):
    return [train for train in trains if train['arrival_time'] >= now - DEPARTED_GRACE]


def trains_on(trains, lines):
    """Only the trains on these lines (including their express trains)."""
    return {direction: [train for train in entries if train['line'] in lines]
            for direction, entries in trains.items()}


def next_transfer(trains, current_line, now=None):
    """
    The next color of trains at the station, as (its running lines, station ID where they stop).
    None if every train on the way is the current color.
    """
    now = time.time() if now is None else now
    lines = defaultdict(set)
    stops = defaultdict(Counter)
    for entries in trains.values():
        for train in _upcoming(entries, now):
            group = line_group(train['line'])
            lines[group].add(train['line'])
            stops[group][train['station_id']] += 1

    current = line_group(current_line)
    others = sorted(group for group in lines if group != current)
    if not others:
        return None
    group = next((group for group in others if group > current), others[0])
    return sorted(lines[group]), stops[group].most_common(1)[0][0]


def get_train_text(direction, trains, position, now=None):
    """
    Display details for the Nth upcoming train (1 = next), or None if there isn't one.
    Counts from the current time, so trains drop off as they leave even between downloads.
    """
    now = time.time() if now is None else now
    upcoming = _upcoming(trains.get(direction, []), now)

    if position > len(upcoming):
        return None

    train = upcoming[position - 1]
    seconds = train['arrival_time'] - now
    return {
        'train_num': position,
        'bullet': train['route_id'],
        'arrival_time': train['arrival_time'],
        'destination': train['destination'],
        # Under a minute away but not arriving yet still reads as 1 min, never 0
        'minutes': max(1, int(seconds / 60)) if seconds > 30 else 'now',
    }
