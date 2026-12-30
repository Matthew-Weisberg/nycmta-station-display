"""Run from the project folder with: python -m unittest discover tests"""
import logging
import os
import random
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
from selected_stations import current_selection, next_selected, toggle_selected
from gui.alert_strip import AlertStrip
from gui.effects import MetroCardRain, PressBurst
from gui.home_screen2 import HomeScreen2
from gui.screen_manager import ScreenManager
from gui.station_select_screen import SelectedStationsScreen, StationSelectScreen
from routes import bullet_key, feed_url_for, normalize_route
from stations import _direction_labels, _route_stations, complex_of, direction_names, feeds_for, lines_with, stop_name
import utils
from utils import (TrainFetcher, extract_trains, get_train_text, load_config, next_transfer,
                   trains_on, update_config)

NOW = 1_800_000_000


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


def train(seconds_away, route='G', destination='Court Sq', station='G35'):
    return {'trip_id': 't', 'route_id': route, 'line': route.rstrip('X'), 'station_id': station, 'arrival_time': NOW + seconds_away, 'destination': destination}


class RouteTests(unittest.TestCase):
    def test_every_selectable_line_has_a_feed(self):
        routes = {row['route_id'] for row in _route_stations()}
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
        trains = extract_trains(feed, {'G35'})
        self.assertEqual([t['arrival_time'] - NOW for t in trains['N']], [60, 600])
        self.assertEqual(trains['N'][0]['destination'], 'Court Sq')
        self.assertEqual(trains['S'][0]['destination'], 'Church Av')

    def test_unknown_stop_does_not_crash(self):
        trains = extract_trains(
            make_feed(('SS', [('G35N', NOW, None), ('X99N', NOW + 9, None)])), {'G35'})
        self.assertEqual(trains['N'][0]['destination'], 'X99N')
        self.assertEqual(trains['N'][0]['route_id'], 'SIR')

    def test_real_stop_names_load(self):
        self.assertEqual(stop_name('G35N'), 'Clinton-Washington Avs')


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

        def fetch(station):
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
        def fetch(station):
            service.set_config(config_for('A24'))  # user switches mid-download
            return {'N': ['wrong station']}

        service = DataService(config_for('G35'), fetch, lambda lat, lon: None, lambda: [])
        service._refresh(service._trains)
        self.assertIsNone(service.trains())  # still loading the new station

    def test_station_change_downloads_immediately(self):
        fetched = {'G35': threading.Event(), 'A24': threading.Event()}

        def fetch(station):
            fetched[station].set()
            return {}

        service = DataService(config_for('G35'), fetch, lambda lat, lon: None, lambda: [])
        service.start()
        self.addCleanup(service.stop)
        self.assertTrue(fetched['G35'].wait(2))
        service.set_config(config_for('A24'))
        self.assertTrue(fetched['A24'].wait(2))

    def test_connected_stations_share_their_trains(self):
        service = DataService(config_for('127', '1'), lambda s: {'N': ['x']}, lambda lat, lon: None, lambda: [])
        service._refresh(service._trains)
        service.set_config(config_for('R16', 'N'))  # Times Sq, a different feed
        self.assertEqual(service.trains(), {'N': ['x']})
        service.set_config(config_for('G35'))
        self.assertIsNone(service.trains())

    def test_failed_first_download_is_not_loading_forever(self):
        service = DataService(config_for('G35'), lambda s: 1 / 0, lambda lat, lon: None, lambda: [])
        self.assertIsNone(service.trains())
        service._refresh(service._trains)
        self.assertEqual(service.trains(), {})
        self.assertIs(service.trains(), service.trains())


class MultiFeedTests(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.addCleanup(setattr, utils, 'fetch_feed', utils.fetch_feed)
        self.down = set()
        self.calls = []
        later = int(time.time()) + 600
        feeds = {feed_url_for('F'): make_feed(('F', [('F20N', later, None)])),
                 feed_url_for('G'): make_feed(('G', [('F20N', later - 60, None)]))}

        def fetch_feed(url):
            self.calls.append(url)
            if url in self.down:
                raise ConnectionError('down')
            return feeds[url]
        utils.fetch_feed = fetch_feed

    def lines(self, trains):
        return [t['line'] for t in trains['N']]

    def test_every_feed_at_the_station_is_merged(self):
        self.assertEqual(self.lines(TrainFetcher().fetch('F20')), ['G', 'F'])
        self.assertCountEqual(self.calls, [feed_url_for('F'), feed_url_for('G')])
        self.assertEqual(len(feeds_for(complex_of('G22'))), 4)  # Court Sq: E/M/G/7

    def test_one_feed_down_keeps_its_last_trains(self):
        fetcher = TrainFetcher()
        fetcher.fetch('F20')
        self.down.add(feed_url_for('F'))
        self.assertEqual(self.lines(fetcher.fetch('F20')), ['G', 'F'])
        self.assertEqual(self.lines(TrainFetcher().fetch('F20')), ['G'])

    def test_all_feeds_down_is_an_error(self):
        self.down.update((feed_url_for('F'), feed_url_for('G')))
        with self.assertRaises(ConnectionError):
            TrainFetcher().fetch('F20')


class LineTests(unittest.TestCase):
    def test_same_colors_stay_together(self):
        trains = {'N': [train(60, '2'), train(60, '3'), train(60, '5X'), train(-99, 'A')],
                  'S': [train(60, '4', station='419'), train(90, '5', station='419'), train(60, 'J')]}
        go = lambda line: next_transfer(trains, line, NOW)
        self.assertEqual(go('2'), (['4', '5'], '419'))
        self.assertEqual(go('3'), go('2'))
        self.assertEqual(go('5'), (['J'], 'G35'))
        self.assertEqual(go('J'), (['2', '3'], 'G35'))  # back to the start, without the departed A
        self.assertEqual([t['route_id'] for t in trains_on(trains, ['4', '5'])['N']], ['5X'])

    def test_no_transfer(self):
        self.assertIsNone(next_transfer({'N': [train(60, '2'), train(60, '3')]}, '2', NOW))
        self.assertIsNone(next_transfer({}, 'G', NOW))
        self.assertEqual(next_transfer({'N': [train(60, 'F')]}, 'G', NOW)[0], ['F'])

    def test_lines_shown_with(self):
        self.assertEqual(lines_with('2', complex_of('248')), ['2', '3'])  # Nostrand Av
        self.assertEqual(lines_with('G', complex_of('F20')), ['G'])


class DirectionTests(unittest.TestCase):
    def test_every_station_has_official_labels(self):
        for row in _route_stations():
            labels = _direction_labels()[row['station_id']]
            self.assertTrue(labels['north'] and labels['south'], row['station_id'])

    def test_wording(self):
        self.assertEqual(direction_names('127'), {'N': 'Uptown', 'S': 'Downtown'})
        self.assertEqual(direction_names('G35'), {'N': 'Queens-bound', 'S': 'Southbound'})
        self.assertEqual(direction_names('G22'), {'N': 'Last Stop', 'S': 'Brooklyn-bound'})
        self.assertEqual(direction_names('unknown'), {'N': 'Northbound', 'S': 'Southbound'})
        names = {name for row in _route_stations() for name in direction_names(row['station_id']).values()}
        self.assertIn('Bronx-bound', names)
        self.assertIn('Uptown & Queens', names)


class SelectedStationTests(unittest.TestCase):
    def choice(self, station, route='G'):
        return current_selection(config_for(station, route))

    def test_toggle_up_to_five(self):
        config = config_for('G35')
        for i in range(5):
            config['selected_stations'] = toggle_selected(config, self.choice(f'G{i}'))
        self.assertIsNone(toggle_selected(config, self.choice('G9')))
        config['selected_stations'] = toggle_selected(config, self.choice('G0'))
        self.assertEqual([f['id'] for f in config['selected_stations']], ['G1', 'G2', 'G3', 'G4'])

    def test_cycle(self):
        selected = [self.choice('F20', 'F'), self.choice('G35')]
        at = lambda station, route='G', favs=selected: next_selected(
            {**config_for(station, route), 'selected_stations': favs})
        self.assertEqual(at('F20', 'F')['id'], 'G35')
        self.assertEqual(at('G35')['id'], 'F20')
        self.assertEqual(at('F20', 'G')['id'], 'G35')   # other line at a selected station: carry on
        self.assertEqual(at('101', '1')['id'], 'F20')   # elsewhere: start at the first
        self.assertIsNone(at('G35', favs=[self.choice('G35')]))
        self.assertIsNone(at('G35', favs=[]))
        # The 2 and 3 share a display, so they're one stop in the cycle
        nostrand = [self.choice('248', '3'), self.choice('G35')]
        self.assertEqual(at('248', '2', nostrand)['id'], 'G35')
        config = {**config_for('G35'), 'selected_stations': nostrand}
        self.assertEqual(len(toggle_selected(config, self.choice('248', '2'))), 1)

    def test_old_favorites_are_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'config.toml')
            with open(path, 'w') as f:
                f.write('[[favorites]]\nid = "248"\n')
            update_config({'route:id': '3'}, path)
            config = load_config(path)
            self.assertEqual(config['selected_stations'], [{'id': '248'}])
            self.assertNotIn('favorites', config)

    def test_saved_to_config_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'config.toml')
            open(path, 'w').close()
            selected = [{**self.choice('S15', 'SIR'), 'name': "Prince's Bay"}, self.choice('G35')]
            update_config({'selected_stations': selected}, path)
            self.assertEqual(load_config(path)['selected_stations'], selected)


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

    def click(self, rect):
        return self.home.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))

    def test_transfer_bullet_appears_only_with_another_line(self):
        soon = time.time() + 300 - NOW
        self.step(None, 1)
        self.assertIsNone(self.home.transfer)
        self.step({'N': [train(soon)]}, 1)
        self.assertIsNone(self.home.transfer)
        name_size = self.home.station_name_surface.get_size()

        trains = {'N': [train(soon), train(soon, 'F', 'Jamaica-179 St', 'F20')]}
        self.step(trains, 1)
        self.assertEqual(self.home.north_next['bullet'], 'G')
        self.assertEqual(self.home.station_name_surface.get_size(), name_size)  # no shrinking
        kind, changes = self.click(self.home.transfer_rect)
        self.assertEqual((kind, changes['route:id'], changes['station:name']), ('config', 'F', 'Bergen St'))

        self.home.set_config(config_for('F20', 'F'))
        self.step(trains, 1)
        self.assertEqual(self.home.north_next['destination'], 'Jamaica-179 St')

    def test_selected_arrow(self):
        self.assertEqual(self.click(self.home.selected_rect), 'goto:SelectedStationsScreen:HomeScreen')
        self.home.set_config({**config_for('G35'), 'selected_stations': [current_selection(config_for('F20', 'F'))]})
        action, area, (kind, changes) = self.click(self.home.selected_rect)
        self.assertEqual((action, kind, changes['station:id']), ('rain', 'config', 'F20'))
        self.assertGreater(area.left, self.home.divider)
        self.assertEqual(area.bottomright, (800, 480))

    def test_every_station_name_fits_beside_the_icons(self):
        soon = time.time() + 300 - NOW
        # The busiest transfer button (N/Q/R/W at Times Sq) with the longest names
        trains = {'N': [train(soon, line) for line in '1NQRW']}
        left = self.home.divider + self.home.SPACER
        for name in sorted({row['station_name'] for row in _route_stations()}, key=len)[-40:]:
            config = config_for('127', '1')
            config['station']['name'] = name
            self.home.set_config(config)
            self.home.set_data(trains, None, None)
            self.assertEqual(self.home.transfer[0], list('NQRW'))
            self.assertLess(left + self.home.station_name_surface.get_width(), self.home.transfer_rect.left, name)
            self.assertGreaterEqual(self.home.station_name_surface.get_height(), 20, name)

    def test_strip_follows_the_downloaded_alerts(self):
        strip = self.home.alert_strip
        self.step({}, 1)
        self.assertIsNone(strip.alerts)
        self.step({}, 1, [alert('Uptown [G] delayed'), alert('other line', routes={'A'})])
        self.assertEqual([a['text'] for a in strip.alerts], ['Uptown [G] delayed'])
        self.step({}, 1, [])
        self.assertEqual(strip.alerts, [])


class StationSelectTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.addCleanup(pygame.quit)
        self.screen = pygame.display.set_mode((800, 480))

    def test_arrow_adds_and_row_selects(self):
        screen = StationSelectScreen(self.screen, 60, 'G', config_for('G35'))
        row = screen.station_buttons[0]
        click = lambda pos: screen.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
        self.assertEqual(click(row.mark_rect.center)[1]['selected_stations'], [row.selection])
        self.assertEqual(click(row.rect.center)[1]['station:id'], row.selection['id'])
        screen.set_config({**config_for('G35'), 'selected_stations': [
            current_selection(config_for(str(i))) for i in range(5)]})
        self.assertEqual(click(row.mark_rect.center), 'pressed')
        screen.render()

    def test_selected_screen(self):
        for count in (0, 1, 5):
            selected = [current_selection(config_for(f'G{i}')) for i in range(count)]
            screen = SelectedStationsScreen(self.screen, 60, {**config_for('G35'), 'selected_stations': selected}, 'HomeScreen')
            screen.render()
            self.assertEqual(len(screen.station_buttons), count)
        self.assertEqual(screen.handle_event(pygame.event.Event(
            pygame.MOUSEBUTTONDOWN, button=1, pos=screen.return_button.rect.center)), 'goto:HomeScreen')


class EffectTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.addCleanup(pygame.quit)
        self.screen = pygame.display.set_mode((800, 480))

    def test_cards_hide_only_their_area_then_clear(self):
        uncovered = (1, 2, 3)
        area = pygame.Rect(257, 59, 543, 421)
        for seed in range(60):
            rain = MetroCardRain(area, 60, random.Random(seed))
            self.screen.fill(uncovered)
            rain.draw(self.screen)
            self.assertEqual(self.gaps(uncovered), 800 * 480, seed)  # starts off screen
            while not rain.covering:
                rain.update()
            rain.draw(self.screen)
            self.assertEqual(self.gaps(uncovered), 800 * 480 - area.width * area.height, seed)
            self.assertNotIn(self.screen.get_at((area.left, area.top))[:3], [uncovered])
            self.assertNotIn(self.screen.get_at((799, 479))[:3], [uncovered])
        while not rain.done:
            rain.update()
        self.assertLess(rain.frame, 60 * 2)

    def gaps(self, color):
        return pygame.mask.from_threshold(self.screen, color, (1, 1, 1, 255)).count()

    def test_switch_waits_for_the_cards(self):
        config = {**config_for('G35'), 'selected_stations': [current_selection(config_for('F20', 'F'))]}
        manager = ScreenManager(self.screen, 60, config)
        press = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                   pos=manager.current_screen.selected_rect.center)
        self.assertIsNone(manager.handle_event(press))
        self.assertIsNone(manager.handle_event(press))  # ignored while cards fall
        results = []
        for _ in range(120):
            results.append(manager.update(config, {}, None, None))
            manager.render()
        changes = [r for r in results if r]
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0][1]['station:id'], 'F20')
        self.assertIsNone(manager.rain)
        self.assertIsNone(manager.burst)

    def test_only_real_buttons_burst(self):
        manager = ScreenManager(self.screen, 60, config_for('G35'))
        click = lambda pos: manager.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
        click((500, 300))
        self.assertIsNone(manager.burst)
        click(manager.current_screen.settings_button.rect.center)
        self.assertIsInstance(manager.burst, PressBurst)
        manager.render()


def alert(text, routes=('G',), planned=False, type='Delays', periods=(), stations=()):
    return {'text': text, 'type': type, 'planned': planned, 'periods': list(periods),
            'routes': set(routes), 'stations': set(stations)}


class AlertTests(unittest.TestCase):
    def texts(self, alerts, lines=('G',), station='G35'):
        return [a['text'] for a in alerts_for(alerts, lines, station, NOW)]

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
