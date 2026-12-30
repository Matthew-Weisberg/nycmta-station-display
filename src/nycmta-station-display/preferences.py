"""Settings that can be changed on the Display Settings screen, stored in the config file."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Preference:
    key: str        # name under [settings] in the config file
    label: str
    default: object
    choices: tuple  # what - and + step through, in order
    unit: str = ""

    def text(self, value):
        if isinstance(value, bool):
            return "On" if value else "Off"
        return f"{value} {self.unit}".strip()


# To add a setting: add a line here, then read it with get_preference() where it's needed
PREFERENCES = (
    Preference("train_wait", "Time per upcoming train", 3, (1, 2, 3, 4, 5, 7, 10, 15, 20, 30), "sec"),
    Preference("train_crossing", "Train crossing time", 2, (1, 1.5, 2, 2.5, 3, 4, 5), "sec"),
    Preference("trains_shown", "Upcoming trains to show", 4, (2, 3, 4, 5, 6, 7, 8)),
    Preference("metrocards", "Falling MetroCards", True, (False, True)),
    Preference("temperature", "Temperature", "°F", ("°F", "°C")),
    Preference("alert_time", "Time per alert", 6, (3, 4, 5, 6, 8, 10, 15, 20), "sec"),
    Preference("alert_speed", "Alert scrolling speed", 80, (40, 60, 80, 100, 120, 160), "px/sec"),
    Preference("train_refresh", "Update train times every", 15, (15, 30, 45, 60, 90, 120), "sec"),
    Preference("weather_refresh", "Update weather every", 10, (5, 10, 15, 20, 30, 60), "min"),
)

_BY_KEY = {preference.key: preference for preference in PREFERENCES}


def get_preference(config, key):
    """The chosen value, or the default if it's missing or isn't one of the choices."""
    preference = _BY_KEY[key]
    value = config.get('settings', {}).get(key, preference.default)
    return value if value in preference.choices else preference.default


def step_preference(config, key, direction):
    """The next choice up (1) or down (-1), or None at the end of the list."""
    choices = _BY_KEY[key].choices
    index = choices.index(get_preference(config, key)) + direction
    return choices[index] if 0 <= index < len(choices) else None
