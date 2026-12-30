"""Subway line codes: which feed carries each line, and how the feeds name them."""

_FEED_BASE = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/nyct%2Fgtfs"

_FEED_ROUTES = {
    "": ("1", "2", "3", "4", "5", "6", "7", "S"),
    "-ace": ("A", "C", "E", "H", "SR"),
    "-bdfm": ("B", "D", "F", "M", "SF"),
    "-g": ("G",),
    "-jz": ("J", "Z"),
    "-l": ("L",),
    "-nqrw": ("N", "Q", "R", "W"),
    "-si": ("SIR",),
}

FEED_URLS = {
    route: _FEED_BASE + suffix
    for suffix, routes in _FEED_ROUTES.items()
    for route in routes
}

# Codes used by the realtime feeds -> names used by this app's icons and station list
_FEED_CODE_TO_ROUTE = {
    "GS": "S",    # 42 St Shuttle
    "FS": "SF",   # Franklin Av Shuttle
    "SI": "SIR",  # Staten Island Railway
    "SS": "SIR",  # Staten Island Railway express
}

# Lines that share a color are shown together
_COLOR_GROUPS = (
    ("1", "2", "3"),
    ("4", "5", "6"),
    ("A", "C", "E", "H"),
    ("B", "D", "F", "M"),
    ("J", "Z"),
    ("N", "Q", "R", "W"),
)


def line_group(line):
    """Every line with the same color, including this one."""
    return next((group for group in _COLOR_GROUPS if line in group), (line,))


def feed_url_for(route_id):
    try:
        return FEED_URLS[route_id]
    except KeyError:
        raise ValueError(f"No feed URL found for route_id: {route_id}") from None


def normalize_route(feed_route_id):
    """Translate a realtime feed route code to the app's route name."""
    return _FEED_CODE_TO_ROUTE.get(feed_route_id, feed_route_id)


def bullet_key(route_id, bullets):
    """
    Name of the bullet image for a route, or None if there isn't one.
    Express trains ("6X") use the diamond ("6D"), or the plain bullet if no diamond exists.
    """
    if len(route_id) > 1 and route_id.endswith("X"):
        candidates = (route_id[:-1] + "D", route_id[:-1])
    else:
        candidates = (route_id,)
    return next((key for key in candidates if key in bullets), None)


def base_line(route_id):
    """The line a feed code belongs to, with express trains counted under their line: 6X -> 6."""
    route = normalize_route(route_id)
    return route[:-1] if len(route) > 1 and route.endswith("X") else route
