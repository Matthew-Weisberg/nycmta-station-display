"""Run from the project folder with: python -m unittest discover tests"""
import csv
import logging
import os
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'src', 'nycmta-station-display'))
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import pygame

import gtfs_realtime_pb2
from alerts import alerts_for, parse_alerts
from data_service import DataService
from gui.alert_strip import AlertStrip
from gui.home_screen2 import HomeScreen2
from routes import bullet_key, feed_url_for, normalize_route
from utils import extract_trains_for_station, get_train_text, load_config, load_stop_names, update_config

NOW = 1_800_000_000
STOPS = {'G22N': 'Court Sq', 'F27S': 'Church Av', 'G35N': 'Clinton-Washington Avs'}


def config_for(station, route='G'):
    return {'route': {'id': route},
            'station': {'id': station, 'name': station, 'latitude': '40.7', 'longitude': '-73.9'}}


def make_feed(*trips):
    """Each trip is (route_id, [(stop_id, arrival or None, departure or None), ...])"""
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = '1.0'
    for i, (route_id, stops) in enumerate(trips):
        entity = feed.entity.add(id=str(i))
        entity.trip_update.trip.trip_id = f'trip{i}'
        entity.trip_update.trip.route_id = route_id
        for stop_id, arrival, departure in stops:
            stu = entity.trip_update.stop_time_update.add(stop_id=stop_id)
            if arrival:
                stu.arrival.time = arrival
            if departure:
                stu.departure.time = departure
    return feed


def train(seconds_away, route='G', destination='Court Sq'):
    return {'trip_id': 't', 'route_id': route, 'arrival_time': NOW + seconds_away, 'destination': destination}


class RouteTests(unittest.TestCase):
    def test_every_selectable_line_has_a_feed(self):
        with open(os.path.join(ROOT, 'assets', 'gtfs_subway', 'route_stations.txt'), encoding='utf-8') as f:
            routes = {row['route_id'] for row in csv.DictReader(f)}
        for route in routes - {'6X', '7X'}:  # not offered on the line screen
            self.assertTrue(feed_url_for(route), route)

    def test_every_live_code_has_a_bullet(self):
        images = os.listdir(os.path.join(ROOT, 'assets', 'images', 'bullets'))
        bullets = {os.path.splitext(name)[0].upper() for name in images}
        live = '1 2 3 4 5 5X 6 6X 7 7X A B C D E F FX FS G GS H J L M N Q R SI SS W Z'.split()
        for code in live:
            self.assertIsNotNone(bullet_key(normalize_route(code), bullets), code)
        self.assertEqual(bullet_key('6X', bullets), '6D')
        self.assertEqual(bullet_key('5X', bullets), '5')


class ExtractTests(unittest.TestCase):
    def test_sorts_and_uses_last_stop_as_destination(self):
        feed = make_feed(
            ('G', [('G35N', NOW + 600, None), ('G22N', NOW + 1200, None)]),
            ('G', [('G35N', None, NOW + 60), ('G22N', NOW + 700, None)]),
            ('G', [('G35S', NOW + 90, None), ('F27S', NOW + 900, None)]),
            ('G', [('G22N', NOW + 90, None)]),  # doesn't stop here
        )
        trains = extract_trains_for_station(feed, 'G35', STOPS)
        self.assertEqual([t['arrival_time'] - NOW for t in trains['N']], [60, 600])
        self.assertEqual(trains['N'][0]['destination'], 'Court Sq')
        self.assertEqual(trains['S'][0]['destination'], 'Church Av')

    def test_unknown_stop_does_not_crash(self):
        trains = extract_trains_for_station(
            make_feed(('SS', [('G35N', NOW, None), ('X99N', NOW + 9, None)])), 'G35', STOPS)
        self.assertEqual(trains['N'][0]['destination'], 'X99N')
        self.assertEqual(trains['N'][0]['route_id'], 'SIR')

    def test_real_stop_names_load(self):
        self.assertEqual(load_stop_names()['G35N'], 'Clinton-Washington Avs')


class TrainTextTests(unittest.TestCase):
    def test_departed_trains_drop_off(self):
        trains = {'N': [train(-31), train(20), train(300)]}
        self.assertEqual(get_train_text('N', trains, 1, NOW)['minutes'], 'now')
        self.assertEqual(get_train_text('N', trains, 2, NOW)['minutes'], 5)
        self.assertIsNone(get_train_text('N', trains, 3, NOW))
        self.assertIsNone(get_train_text('S', trains, 1, NOW))

    def test_under_a_minute_is_never_zero(self):
        self.assertEqual(get_train_text('N', {'N': [train(45)]}, 1, NOW)['minutes'], 1)


class ConfigTests(unittest.TestCase):
    def test_update_keeps_other_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'config.toml')
            with open(path, 'w') as f:
                f.write('[station]\nid = "G35"\nname = "Old"\n')
            update_config({'station:name': "Prince's Bay", 'route:id': 'SIR'}, path)
            self.assertEqual(load_config(path),
                             {'station': {'id': 'G35', 'name': "Prince's Bay"}, 'route': {'id': 'SIR'}})
            self.assertEqual(os.listdir(folder), ['config.toml'])


class DataServiceTests(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def test_failed_download_keeps_last_data_until_it_is_too_old(self):
        results = [{'N': ['train']}, ConnectionError('wifi down')]

        def fetch(route, station):
            result = results.pop(0)
            if isinstance(result, Exception):
                raise result
            return result

        service = DataService(config_for('G35'), fetch, lambda lat, lon: None, lambda: [])
        service._refresh(service._trains)
        service._refresh(service._trains)
        self.assertEqual(service.trains(), {'N': ['train']})

        service._trains.updated_at -= service._trains.max_age + 1
        self.assertEqual(service.trains(), {})

    def test_result_for_previous_station_is_discarded(self):
        def fetch(route, station):
            service.set_config(config_for('A24'))  # user switches mid-download
            return {'N': ['wrong station']}

        service = DataService(config_for('G35'), fetch, lambda lat, lon: None, lambda: [])
        service._refresh(service._trains)
        self.assertEqual(service.trains(), {})

    def test_station_change_downloads_immediately(self):
        fetched = {'G35': threading.Event(), 'A24': threading.Event()}

        def fetch(route, station):
            fetched[station].set()
            return {}

        service = DataService(config_for('G35'), fetch, lambda lat, lon: None, lambda: [])
        service.start()
        self.addCleanup(service.stop)
        self.assertTrue(fetched['G35'].wait(2))
        service.set_config(config_for('A24'))
        self.assertTrue(fetched['A24'].wait(2))


class HomeScreenTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.addCleanup(pygame.quit)
        self.home = HomeScreen2(pygame.display.set_mode((800, 480)), 60, config_for('G35'))

    def step(self, trains, frames, alerts=None):
        for _ in range(frames):
            self.home.set_data(trains, None, alerts)
            self.home.update()
            self.home.render()

    def test_new_downloads_reach_the_screen(self):
        now = time.time()
        first = {'N': [dict(train(0), arrival_time=now + 630)]}
        second = {'N': [dict(train(0, destination='Bedford Av'), arrival_time=now + 330)]}
        self.step({}, 5)  # nothing downloaded yet, no weather
        self.assertIsNone(self.home.north_next)
        self.step(first, 1)
        self.assertEqual(self.home.north_next['minutes'], 10)
        self.step(second, 60 * 12)  # two animation cycles
        self.assertEqual(self.home.north_next['minutes'], 5)
        self.assertEqual(self.home.north_next['destination'], 'Bedford Av')

    def test_strip_follows_the_downloaded_alerts(self):
        strip = self.home.alert_strip
        self.step({}, 1)
        self.assertIsNone(strip.alerts)
        self.step({}, 1, [alert('Uptown [G] delayed'), alert('other line', routes={'A'})])
        self.assertEqual([a['text'] for a in strip.alerts], ['Uptown [G] delayed'])
        self.step({}, 1, [])
        self.assertEqual(strip.alerts, [])


def alert(text, routes=('G',), planned=False, type='Delays', periods=(), stations=()):
    return {'text': text, 'type': type, 'planned': planned, 'periods': list(periods),
            'routes': set(routes), 'stations': set(stations)}


class AlertTests(unittest.TestCase):
    def texts(self, alerts, route='G', station='G35'):
        return [a['text'] for a in alerts_for(alerts, route, station, NOW)]

    def test_parses_feed(self):
        feed = gtfs_realtime_pb2.FeedMessage()
        feed.header.gtfs_realtime_version = '1.0'
        entity = feed.entity.add(id='lmm:planned_work:1')
        entity.alert.header_text.translation.add(text='<p>x</p>', language='en-html')
        entity.alert.header_text.translation.add(text='[6X] skips 125 St\nUse the [4]', language='en')
        entity.alert.informed_entity.add(route_id='6X', stop_id='621N')
        entity.alert.active_period.add(start=5)
        # MTA extension: field 1001 containing field 3 = "Station Notice"
        entity.alert.MergeFromString(b'\xca\x3e\x10\x1a\x0eStation Notice')
        self.assertEqual(parse_alerts(feed), [alert(
            '[6X] skips 125 St • Use the [4]', {'6'}, True, 'Station Notice', [(5, 0)], {'621'})])

    def test_only_current_alerts_for_the_line(self):
        self.assertEqual(self.texts([
            alert('open-ended', periods=[(NOW - 9, 0)]),
            alert('second period', periods=[(1, 2), (NOW - 9, NOW + 9)]),
            alert('over', periods=[(NOW - 9, NOW)]),
            alert('future', periods=[(NOW + 9, 0)]),
            alert('other line', routes={'A'}),
        ]), ['open-ended', 'second period'])

    def test_station_notices_only_for_this_station(self):
        self.assertEqual(self.texts([
            alert('here', type='Station Notice', stations={'G35'}),
            alert('elsewhere', type='Station Notice', stations={'G22'}),
            alert('service change elsewhere', type='Planned - Stops Skipped', stations={'G22'}),
        ]), ['here', 'service change elsewhere'])

    def test_order(self):
        self.assertEqual(self.texts([
            alert('planned', planned=True),
            alert('planned here', planned=True, stations={'G35'}),
            alert('live'),
        ]), ['live', 'planned here', 'planned'])


class AlertStripTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.addCleanup(pygame.quit)
        self.screen = pygame.display.set_mode((800, 480))
        icon = pygame.Surface((64, 64), pygame.SRCALPHA)
        self.strip = AlertStrip((275, 433, 506, 28), 60, {'G': icon},
                                {'live': icon, 'planned': icon, 'clear': icon})

    def frames_until_next(self):
        start = self.strip.index
        for frames in range(1, 60 * 120):
            self.strip.update()
            self.strip.draw(self.screen)
            if self.strip.index != start:
                return frames
        self.fail('never moved on')

    def test_long_alerts_get_time_to_scroll(self):
        self.strip.set_alerts([alert('Short [G]'), alert('Long [shuttle bus icon] ' * 20)])
        short = self.frames_until_next()
        self.assertEqual(short, 360)
        self.assertGreater(self.frames_until_next(), short)

    def test_same_alerts_do_not_restart_scrolling(self):
        self.strip.set_alerts([alert('a')])
        self.strip.update()
        self.strip.set_alerts([alert('a')])
        self.assertEqual(self.strip.frame, 1)


if __name__ == '__main__':
    unittest.main()
