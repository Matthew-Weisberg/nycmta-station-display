"""Which stations exist, which are connected by transfers, and which lines stop there."""
import ast
import csv
import os
from functools import lru_cache

from routes import FEED_URLS, base_line, line_group

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'assets')


def _read(*path):
    with open(os.path.join(ASSETS_DIR, *path), newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=None)
def _stops():
    return {row['stop_id']: row for row in _read('gtfs_subway_raw', 'stops.txt')}


@lru_cache(maxsize=None)
def _route_stations():
    rows = _read('gtfs_subway', 'route_stations.txt')
    for row in rows:
        row['complex'] = frozenset(ast.literal_eval(row['transfer_station_ids']))
        row['transfer_routes'] = ast.literal_eval(row['transfer_routes'])
    return rows


@lru_cache(maxsize=None)
def _direction_labels():
    # From the "MTA Subway Stations" dataset: https://data.ny.gov/d/39hk-dx4f
    return {row['station_id']: row for row in _read('gtfs_subway', 'direction_labels.txt')}


# Labels that already read as a direction; the rest are places, as in "Manhattan-bound"
_COMPLETE_LABELS = ("Uptown", "Downtown", "Inbound", "Outbound", "Last Stop",
                    "Northbound", "Southbound", "Eastbound", "Westbound")


def direction_names(station_id):
    """What the MTA calls each direction at a station: {'N': 'Uptown', 'S': 'Brooklyn-bound'}"""
    labels = _direction_labels().get(station_id, {'north': 'Northbound', 'south': 'Southbound'})

    def name(label):
        return label if label.startswith(_COMPLETE_LABELS) else label.removeprefix("The ") + "-bound"

    return {'N': name(labels['north']), 'S': name(labels['south'])}


def stop_name(stop_id):
    stop = _stops().get(stop_id)
    return stop['stop_name'] if stop else stop_id


def selection(route_id, station_id):
    """A line at a station, in the form used by the config file."""
    stop = _stops()[station_id]
    return {'route': route_id, 'id': station_id, 'name': stop['stop_name'],
            'latitude': stop['stop_lat'], 'longitude': stop['stop_lon']}


def stations_on(route_id):
    """A line's stations in order."""
    return sorted((row for row in _route_stations() if row['route_id'] == route_id),
                  key=lambda row: int(row['stop_sequence']))


@lru_cache(maxsize=None)
def complex_of(station_id):
    """IDs of every station connected to this one by a free transfer, including itself."""
    for row in _route_stations():
        if row['station_id'] == station_id:
            return row['complex']
    return frozenset([station_id])


def lines_at(station_ids):
    """Every line that stops at any of these stations at some time of day."""
    return {base_line(row['route_id']) for row in _route_stations() if row['station_id'] in station_ids}


def lines_with(line, station_ids):
    """This line and any others of its color at these stations, in order."""
    return sorted(lines_at(station_ids).intersection(line_group(line)) | {line})


def feeds_for(station_ids):
    """URLs of every feed carrying a line that stops at any of these stations."""
    return {FEED_URLS[line] for line in lines_at(station_ids) if line in FEED_URLS}


def most_transfer_lines(station_id):
    """The most lines any one color has at this station and its connections."""
    lines = lines_at(complex_of(station_id))
    return max((len(lines.intersection(line_group(line))) for line in lines), default=1)
