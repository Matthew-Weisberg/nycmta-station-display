import csv
import os
import time
from collections import defaultdict

import requests
import toml

import gtfs_realtime_pb2
from routes import feed_url_for, normalize_route

REQUEST_TIMEOUT = 10  # seconds
DEPARTED_GRACE = 30   # keep showing a train as "now" for this many seconds

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, 'config', 'config.toml')
STOPS_PATH = os.path.join(BASE_DIR, '..', '..', 'assets', 'gtfs_subway_raw', 'stops.txt')


def load_config(config_path=CONFIG_PATH):
    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Missing config file at {config_path}")
    return toml.load(config_path)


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


def load_stop_names(stops_path=STOPS_PATH):
    with open(stops_path, newline='', encoding='utf-8') as f:
        return {row['stop_id']: row['stop_name'] for row in csv.DictReader(f)}


def fetch_train_feed(route_id, station_id, stop_names):
    feed = fetch_feed(feed_url_for(route_id))
    return extract_trains_for_station(feed, station_id, stop_names)


def fetch_feed(feed_url):
    response = requests.get(feed_url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(response.content)
    return feed


def extract_trains_for_station(feed, station_id, stop_names):
    """Return {'N': [...], 'S': [...]} with each direction's trains in arrival order."""
    stop_ids = (f"{station_id}N", f"{station_id}S")
    trains = defaultdict(list)

    for entity in feed.entity:
        if not entity.HasField('trip_update'):
            continue

        trip = entity.trip_update.trip
        stops = entity.trip_update.stop_time_update

        for stu in stops:
            if stu.stop_id not in stop_ids:
                continue

            arrival_time = stu.arrival.time or stu.departure.time
            if not arrival_time:
                continue

            # A trip's last stop is where the train is actually going today
            last_stop_id = stops[-1].stop_id
            trains[stu.stop_id[-1]].append({
                'trip_id': trip.trip_id,
                'route_id': normalize_route(trip.route_id),
                'arrival_time': arrival_time,
                'destination': stop_names.get(last_stop_id, last_stop_id),
            })

    for direction in trains:
        trains[direction].sort(key=lambda train: train['arrival_time'])

    return dict(trains)


def get_train_text(direction, trains, position, now=None):
    """
    Display details for the Nth upcoming train (1 = next), or None if there isn't one.
    Counts from the current time, so trains drop off as they leave even between downloads.
    """
    now = time.time() if now is None else now
    upcoming = [train for train in trains.get(direction, [])
                if train['arrival_time'] >= now - DEPARTED_GRACE]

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
