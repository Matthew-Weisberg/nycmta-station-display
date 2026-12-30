"""The stations the user has selected to cycle through, stored in the config file."""
from routes import line_group
from stations import complex_of

MAX_SELECTED = 5


def current_selection(config):
    station = config['station']
    return {'route': config['route']['id'],
            **{key: station[key] for key in ('id', 'name', 'latitude', 'longitude')}}


def selection_changes(choice):
    """Config changes that make this the station on display."""
    return {'route:id': choice['route'],
            **{f'station:{key}': choice[key] for key in ('id', 'name', 'latitude', 'longitude')}}


def is_same(a, b):
    """Lines of one color share a display, so the 2 and 3 at a station count as the same."""
    return (line_group(a['route']), a['id']) == (line_group(b['route']), b['id'])


def get_selected(config):
    return config.get('selected_stations', [])[:MAX_SELECTED]


def is_selected(config, choice):
    return any(is_same(station, choice) for station in get_selected(config))


def toggle_selected(config, choice):
    """The new list of selected stations, or None if there's no room for another."""
    selected = get_selected(config)
    if is_selected(config, choice):
        return [station for station in selected if not is_same(station, choice)]
    if len(selected) >= MAX_SELECTED:
        return None
    return selected + [choice]


def next_selected(config):
    """The selected station to show after the current station, or None if there's no other."""
    selected = get_selected(config)
    current = current_selection(config)

    for i, station in enumerate(selected):
        if is_same(station, current):
            return selected[(i + 1) % len(selected)] if len(selected) > 1 else None

    # After browsing another line at a selected station, carry on from there
    for i, station in enumerate(selected):
        if station['id'] in complex_of(current['id']):
            return selected[(i + 1) % len(selected)]

    return selected[0] if selected else None
