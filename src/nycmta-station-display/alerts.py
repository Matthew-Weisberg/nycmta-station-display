"""Downloads MTA service alerts and picks the ones that matter for a line and station."""
import time

from google.protobuf.empty_pb2 import Empty
from google.protobuf.unknown_fields import UnknownFieldSet

from routes import normalize_route
from utils import fetch_feed

ALERTS_URL = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/camsys%2Fsubway-alerts"

# The MTA adds its own details to each alert, which standard GTFS doesn't define
_MTA_EXTENSION = 1001
_MTA_ALERT_TYPE = 3


def fetch_alerts():
    return parse_alerts(fetch_feed(ALERTS_URL))


def parse_alerts(feed):
    alerts = []
    for entity in feed.entity:
        if not entity.HasField('alert'):
            continue
        alert = entity.alert
        text = _english(alert.header_text)
        if not text:
            continue

        alerts.append({
            'text': ' • '.join(line.strip() for line in text.splitlines() if line.strip()),
            'type': _alert_type(alert),
            # Live problems are "lmm:alert:..."; planned work is "lmm:planned_work:..."
            'planned': 'planned_work' in entity.id,
            'periods': [(p.start, p.end) for p in alert.active_period],
            'routes': {_base_route(ie.route_id) for ie in alert.informed_entity if ie.route_id},
            'stations': {ie.stop_id.rstrip('NS') for ie in alert.informed_entity if ie.stop_id},
        })
    return alerts


def alerts_for(alerts, route_id, station_id, now=None):
    """
    Alerts in effect right now for a line: live problems first, then work at this station,
    then the rest of the line. Notices about other stations (closed entrances etc.) are left out.
    """
    now = time.time() if now is None else now

    def applies(alert):
        if _base_route(route_id) not in alert['routes']:
            return False
        if alert['periods'] and not any(start <= now and (not end or now < end)
                                        for start, end in alert['periods']):
            return False
        return (alert['type'] != 'Station Notice'
                or not alert['stations']
                or station_id in alert['stations'])

    return sorted(filter(applies, alerts),
                  key=lambda alert: (alert['planned'], station_id not in alert['stations']))


def _base_route(route_id):
    """Express variants share their line's alerts: 6X -> 6."""
    route = normalize_route(route_id)
    return route[:-1] if len(route) > 1 and route.endswith('X') else route


def _english(translated):
    for translation in translated.translation:
        if translation.language in ('en', ''):
            return translation.text
    return ''


def _alert_type(alert):
    """The MTA's category such as "Delays" or "Station Notice", or '' if it isn't given."""
    for field in UnknownFieldSet(alert):
        if field.field_number == _MTA_EXTENSION and isinstance(field.data, bytes):
            details = Empty()
            details.ParseFromString(field.data)
            for detail in UnknownFieldSet(details):
                if detail.field_number == _MTA_ALERT_TYPE and isinstance(detail.data, bytes):
                    return detail.data.decode('utf-8', 'replace')
    return ''
