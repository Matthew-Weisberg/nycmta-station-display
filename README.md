# NYC Subway + Weather Display

![Demo](https://github.com/Matthew-Weisberg/nycmta-station-display/blob/main/MTA_Station_Display.gif?raw=true)

*(The GIF shows an earlier version of the design.)*

**A touch-friendly 800×480 Pygame display that shows real-time NYC subway arrivals, service alerts and current weather, using the MTA's GTFS-Realtime feeds and the Open-Meteo API.** It's made for a small Raspberry Pi screen and also runs on a desktop.

---

## 📑 Contents

- [Features](#-features)
- [Installation](#-installation)
- [Usage](#-usage)
- [Raspberry Pi](#-raspberry-pi)
- [Configuration](#-configuration)
- [How it works](#-how-it-works)
- [File structure](#-file-structure)
- [Tests](#-tests)
- [Known limitations](#-known-limitations)

---

## 📦 Features

- 🚇 **Real-time arrivals** in both directions, with the MTA's own direction names ("Uptown", "Manhattan-bound")
- 🔁 **Upcoming trains** that slide and fade through the second row, like the signs in stations
- 🚉 **Pixel-art trains** that cross the screen to bring in changes
- 🔀 **Transfers** between line colors at connected stations
- ⭐ **Up to 5 selected stations** to cycle through, behind a shower of falling MetroCards
- ⚠️ **Service alerts** for the lines on display
- 🌤️ **Weather**: current conditions, the next several hours and daily details
- ⚙️ **On-screen settings** that save right away
- 📶 **Keeps running through network problems**, using recent data until it's too old to trust

---

## 🚀 Installation

Requires Python 3.11 or newer. No API keys are needed.

```bash
git clone https://github.com/Matthew-Weisberg/nycmta-station-display.git
cd nycmta-station-display
python -m venv venv
```

Activate the environment, then install the dependencies:

```bash
venv\Scripts\activate          # Windows
source venv/bin/activate       # macOS, Linux, Raspberry Pi

pip install -r requirements.txt
```

---

## 🛠 Usage

```bash
python src/nycmta-station-display/core.py
```

The app opens in an 800×480 window. Add `--fullscreen` to fill the screen, and press Escape to quit. Everything works by tapping or clicking.

| On the home screen | What it does |
|---|---|
| Line bullets beside the station name | Switches to that color's trains. Hidden when no other color has trains coming |
| Arrow | Goes to your next selected station, or opens the Selected Stations screen if there's no other to go to |
| Subway entrance (top right) | Opens Settings |

| In Settings | What it does |
|---|---|
| **Choose Subway Station** | Pick a line, then a station. Tap a row to display that station; tap its arrow to add it to or remove it from your selected stations |
| **Selected Stations** | View, switch to or remove your selected stations |
| **Display Settings** | Change the settings below with − and +. "Reset to defaults" keeps your stations |

---

## 🍓 Raspberry Pi

You need the **64-bit Raspberry Pi OS with desktop** (Bookworm or newer), not the Lite version. On the Pi:

```bash
git clone https://github.com/Matthew-Weisberg/nycmta-station-display.git
cd nycmta-station-display
bash pi/install.sh
sudo reboot
```

The script installs what the app needs, including Liberation Sans, a font with the same letter widths as Arial. It also makes the Pi log in to the desktop by itself, turns off screen blanking, and starts the display fullscreen at boot. If the app crashes, it starts again after 5 seconds.

| To | Run |
|---|---|
| Start it by hand, from the Pi's desktop | `bash pi/run.sh` |
| Stop it without a keyboard, such as over SSH | `pkill -f pi/run.sh; pkill -f core.py` |
| See errors | `cat ~/.cache/nycmta-station-display.log` |
| Update | `git pull`, then `bash pi/install.sh` |
| Stop starting at boot | `bash pi/install.sh --remove` |

The picture is made for an 800×480 screen. On a larger one it's enlarged by a whole number (2×, 3×) with black around it.

---

## 🔧 Configuration

Settings are stored in `src/nycmta-station-display/config/config.toml`. The app rewrites this file whenever you change something on screen, so close the app before editing it by hand.

### Display settings

These go under `[settings]`. A missing value, or one that isn't in the list, uses the default.

| Key | On screen | Default | Choices |
|---|---|---|---|
| `train_wait` | Time per upcoming train | 3 sec | 1, 2, 3, 4, 5, 7, 10, 15, 20, 30 |
| `train_crossing` | Train crossing time | 2 sec | 1, 1.5, 2, 2.5, 3, 4, 5 |
| `trains_shown` | Upcoming trains to show | 4 | 2–8 |
| `metrocards` | Falling MetroCards | On | `true`, `false` |
| `temperature` | Temperature | °F | `"°F"`, `"°C"` |
| `alert_time` | Time per alert | 6 sec | 3, 4, 5, 6, 8, 10, 15, 20 |
| `alert_speed` | Alert scrolling speed | 80 px/sec | 40, 60, 80, 100, 120, 160 |
| `train_refresh` | Update train times every | 15 sec | 15, 30, 45, 60, 90, 120 |
| `weather_refresh` | Update weather every | 10 min | 5, 10, 15, 20, 30, 60 |

To add a setting, add a line to `PREFERENCES` in `preferences.py`, then read it with `get_preference()` where it's needed. The settings screen picks it up by itself.

### Stations

```toml
[route]
id = "3"                      # line on display

[station]                     # station on display
id = "239"                    # stop_id from assets/gtfs_subway_raw/stops.txt
name = "Franklin Av-Medgar Evers College"
latitude = "40.670682"        # used for the weather
longitude = "-73.958131"

[[selected_stations]]         # repeat for up to 5 stations
route = "G"
id = "G22"
name = "Court Sq"
latitude = "40.746554"
longitude = "-73.943832"
```

---

## 🧠 How it works

### Overview

```mermaid
flowchart LR
    MTA[MTA train feeds] --> DS
    AL[MTA alerts feed] --> DS
    OM[Open-Meteo] --> DS
    DS[DataService<br>background threads] -->|latest data, every frame| SM[ScreenManager]
    SM --> SC[Current screen]
    SC -->|settings change| CORE[core.py]
    CORE -->|saves| CFG[(config.toml)]
    CORE -->|new config| DS
    CORE -->|new config| SM
```

`core.py` runs the main loop at 60 frames per second. Each frame it passes taps to the current screen, gives the screen the latest data, and draws it. If a slow computer can't draw that often, animations skip frames instead of slowing down. Downloads run on background threads, so a slow network never freezes the display.

### Downloading data

`DataService` runs one thread for each kind of data:

| Data | Refreshes every | Retries after a failure | Stops being shown after |
|---|---|---|---|
| Trains | 15 sec (adjustable) | 15 sec | 5 min without an update |
| Weather | 10 min (adjustable) | 1 min | 2 hours |
| Alerts | 1 min | 30 sec | 15 min |

- **Changing stations** downloads the new trains right away. A result that arrives for the old station is thrown away.
- **Connected stations** are downloaded together, so transfers need no download.
- **Weather** is only downloaded again for a new station if its location, rounded to about a kilometer, is different.

### Finding the trains

1. **Feeds.** The MTA splits its lines over eight feeds. `routes.py` knows which feed carries each line, and `stations.py` knows which lines stop at each station and its free transfers. `TrainFetcher` downloads every feed the station needs at the same time. If one fails, its last good trains are used for up to 5 minutes.
2. **Trains.** Every trip stopping at the station is sorted by direction and arrival time. The destination shown is the trip's actual last stop, so reroutes and short trips read correctly.
3. **Line names.** Some feed codes are translated for display: `GS` is the 42 St Shuttle (S), `FS` the Franklin Av Shuttle, and `SI`/`SS` the Staten Island Railway. Express trains such as `6X` count as their line and use the diamond bullet if there is one.
4. **Minutes.** Times count down between downloads. A train reads "now" from 30 seconds before its arrival time until 30 seconds after, then counts as gone.

Direction names come from the MTA's [Subway Stations dataset](https://data.ny.gov/d/39hk-dx4f).

### Line colors and transfers

Lines of the same color are shown together: 1/2/3, 4/5/6, A/C/E, B/D/F/M, J/Z and N/Q/R/W. The G, L, 7 and shuttles stand alone.

The transfer button cycles through the other colors at the station and its free transfers. It only offers colors with trains on the way, and its bullets show what you'll get next.

### The train display

Each direction has two rows. The first is always the next train. The second steps through the rest:

- It shows train 2, then 3, and so on up to the "Upcoming trains to show" setting, or fewer if fewer are coming.
- Each step slides up, fading out toward the top and in from the bottom.
- After the last train, it slides the other way, straight back to train 2.

**When a pixel-art train crosses:**

| Event | Trains that cross |
|---|---|
| A station's times first load | Both directions |
| The transfer button is pressed | Both directions |
| A different train becomes number 1, usually because the last one left | That direction only |
| Times change but number 1 is the same train | None; the numbers update in place |

The text changes while the train is covering it. No train crosses when you return from Settings with times already loaded, or when the MetroCards hide a change of line at the same station.

### Selected stations

The arrow moves through your selected stations in order. Because colors are shown together, the 2 and 3 at one station count as the same selection. If you've wandered to another line at a selected station, the arrow carries on from there.

Pressing it drops MetroCards over the train side of the screen, and the station changes at the moment they hide it completely.

### Service alerts

The strip at the bottom shows alerts that are in effect now for the lines on display:

1. Live problems first (red icon), then planned work (yellow icon).
2. Within each group, alerts that name this station come first.
3. Station notices about other stations, such as a closed entrance, are left out.

Short alerts are shown for a set time. Long ones pause, scroll sideways, and pause again. Codes like `[A]` in the MTA's text become line bullets.

### Weather

- **Now:** temperature, "feels like" temperature and conditions, with moon icons at night.
- **Ahead:** four forecasts, two hours apart, each with the chance of rain in the hour before.
- **Today:** wind, humidity, highest UV level, sunrise, sunset, and the highest chance of rain in the rest of the day.

### Screens and settings changes

`ScreenManager` holds the current screen, and draws the button and MetroCard effects over it. A screen answers a tap with what should happen:

| Answer | Meaning |
|---|---|
| `"goto:<screen>"` | Change screens |
| `["config", {changes}]` | Save settings. Keys are paths such as `"station:id"` |
| `["rain", area, <either of the above>]` | The same, hidden behind falling MetroCards |
| `"pressed"` | The screen handled it itself |

Settings are written to a temporary file that then replaces the old one, so losing power in the middle of a save can't corrupt them.

### When something goes wrong

| Problem | What you see |
|---|---|
| Trains still loading | "Loading..." |
| No trains listed, or the feeds have been down too long | "No train info available" |
| Alerts can't be downloaded | "Alerts unavailable" |
| Weather still loading, or can't be downloaded | "Weather unavailable" |

Errors are printed in the terminal, and the app keeps retrying.

---

## 📁 File structure

```
nycmta-station-display/
├── assets/
│   ├── gtfs_subway/               Station order, transfers and direction names
│   ├── gtfs_subway_raw/           The MTA's static GTFS files
│   └── images/                    Bullets, icons, train and MetroCard art
├── pi/
│   ├── install.sh                 Raspberry Pi setup
│   └── run.sh                     Runs fullscreen, restarting after a crash
├── src/
│   ├── nycmta-station-display/
│   │   ├── core.py                Start here: main loop and saving changes
│   │   ├── data_service.py        Background downloads
│   │   ├── utils.py               Config file, train feeds, arrival times
│   │   ├── routes.py              Lines, feeds and colors
│   │   ├── stations.py            Stations, transfers and direction names
│   │   ├── selected_stations.py   Your list of up to 5 stations
│   │   ├── preferences.py         Display settings and their defaults
│   │   ├── alerts.py              Service alerts
│   │   ├── open_meteo_connector.py    Weather
│   │   ├── gtfs_realtime_pb2.py   Generated from the .proto file
│   │   ├── config/config.toml     Your settings
│   │   └── gui/
│   │       ├── screen_manager.py          Switches between screens
│   │       ├── base_screen.py             What every screen has in common
│   │       ├── home_screen2.py            Home screen and weather panel
│   │       ├── train_section.py           One direction's rows and crossing train
│   │       ├── alert_strip.py             Alerts along the bottom
│   │       ├── effects.py                 Button bursts and falling MetroCards
│   │       ├── settings_screen.py         Settings menu
│   │       ├── preferences_screen.py      Display Settings
│   │       ├── bullet_select_screen.py    Pick a line
│   │       ├── station_select_screen.py   Pick a station, and Selected Stations
│   │       └── gui_utils.py               Buttons, banner and text drawing
│   └── proto/gtfs-realtime.proto
├── tests/test_data.py
├── requirements.txt
└── setup.py
```

---

## 🧪 Tests

```bash
python -m unittest discover -s tests -p "test_*.py"
```

The tests need no network connection and don't open a window.

---

## 🚧 Known limitations

- The Raspberry Pi setup hasn't been tried on a real Pi yet.
- The layout is fixed at 800×480, and the time zone is New York's.
- Lines with branches, such as the A, list their stations in a jumbled order.
- At the end of a line, arriving trains are listed under "Last Stop".
- Station data comes from files saved in `assets/`, so new or renamed stations need those files updated.

---

## 🌐 Data sources

- [MTA GTFS-Realtime feeds](https://api.mta.info/) for train arrivals and service alerts
- [MTA Subway Stations](https://data.ny.gov/d/39hk-dx4f) for direction names
- [Open-Meteo](https://open-meteo.com/) for weather

---

## License

This project is licensed under the MIT License - see the [LICENSE.txt](LICENSE.txt) file for details.

---

## 🙌 Acknowledgments

- NYC MTA for providing public GTFS and GTFS-RT feeds
- Open-Meteo for free weather API access
- [Pygame](https://www.pygame.org/) community for the awesome rendering engine

---

## 👨‍💻 Author

Matthew Weisberg
Feel free to reach out or contribute!
