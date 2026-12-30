import pygame
import os
from datetime import datetime
from alerts import alerts_for
from selected_stations import current_selection, next_selected, selection_changes
from gui.alert_strip import AlertStrip
from gui.gui_utils import crop_transparent_border, draw_banner, draw_train_time, draw_no_train_time, add_transparent_border, render_to_fit, Button
from gui.base_screen import BaseScreen
from routes import bullet_key
from stations import complex_of, direction_names, lines_with, most_transfer_lines, selection
from utils import get_train_text, next_transfer, trains_on

class HomeScreen2(BaseScreen):
    def __init__(self, 
                 screen, 
                 frame_rate,
                 config):
        
        super().__init__(screen)
        self.screen = screen
        self.frame_rate = frame_rate
        self.WIDTH, self.HEIGHT = screen.get_size()
        self.config = config
        self.weather = None  # set by set_data once downloaded

        self.trains = None       # every line at this station; None while loading
        self.line_trains = {}    # only the color on display
        self.transfer = None     # what the transfer button leads to, from next_transfer(); None hides it
        self.alerts = None  # alerts for every line; the strip shows only this line's
        self.num_trains = 4
        self.curr_train = 2
        self.old_train = 0
        self.north_next = None
        self.south_next = None
        self.north_following = None
        self.south_following = None

        # Layout constants
        self.BANNER_HEIGHT = int(self.HEIGHT * 0.12)
        self.SPACER = int(self.HEIGHT * 0.04)
        self.STATION_NAME_HEIGHT = int(self.HEIGHT * 0.09)
        self.ALERTS_HEIGHT = int(self.HEIGHT * 0.06)
        self.TRAIN_HEIGHT = (self.HEIGHT - (self.BANNER_HEIGHT + self.STATION_NAME_HEIGHT + self.ALERTS_HEIGHT + 5 * self.SPACER)) // 2

        self.WEATHER_SPLIT = 0.32

        # Colors
        self.SCREEN_BG = (0, 0, 0)
        self.BANNER_BG = (55, 55, 60)
        self.BORDER_COLOR = (255, 255, 255)
        self.BORDER_THICKNESS = 2

        self.ICON_TRANSPARENT_BORDER = 20

        # Train speed
        self.first_pass = True
        self.counter = 0
        self.TRAIN_SPEED = 2.0  # seconds to cross screen
        self.TRAIN_WAIT_TIME = 3.0 # seconds before next train

        self.divider = int(self.WEATHER_SPLIT * self.WIDTH)
        self.train_screen_width = self.WIDTH - self.divider
        self.weather_background_rect = pygame.Rect(0, self.BANNER_HEIGHT + self.BORDER_THICKNESS, self.divider, self.HEIGHT - (self.BANNER_HEIGHT + self.BORDER_THICKNESS))

        # Fonts
        self.banner_font = pygame.font.SysFont("Segoe UI", int(self.BANNER_HEIGHT * 0.60), bold=False)

        self.PAGE_SELECT_BUTTON_HEIGHT = int(self.STATION_NAME_HEIGHT * 0.8)

        # Load and scale images
        self.load_images()

        self.alert_strip = AlertStrip(
            rect=(self.divider + self.SPACER,
                  self.HEIGHT - self.SPACER - self.ALERTS_HEIGHT,
                  self.train_screen_width - 2 * self.SPACER,
                  self.ALERTS_HEIGHT),
            frame_rate=frame_rate,
            bullets=self.bullets,
            icons=self.alert_icons
        )

        # --- Larger text behind trains ---
        self.train_time_font_size = int(self.train_height * 0.4)
        self.train_time_font = pygame.font.SysFont("Helvetica", self.train_time_font_size)

        # Train positions
        self.train1_x = -self.train_width + self.divider
        self.train2_x = self.WIDTH

        self.settings_button = Button(
            text=None,  # icon-only button
            pos=(self.WIDTH - self.BANNER_HEIGHT, 0),  # top-right corner
            size=(self.BANNER_HEIGHT,self.BANNER_HEIGHT),    # square button
            font=None,
            bg_color=self.BANNER_BG,
            text_color=(255, 255, 255),
            hover_color=self.BANNER_BG,
            icon=self.gear_icon  # must be a pygame.Surface
        )

        # Right of the station name: the lines of the next transfer, then the arrow for selected stations
        self.icon_size = self.PAGE_SELECT_BUTTON_HEIGHT
        self.name_y = self.BANNER_HEIGHT + self.BORDER_THICKNESS + self.SPACER + self.STATION_NAME_HEIGHT // 2
        self.arrow_icon_right = pygame.transform.smoothscale(self.arrow_icon_right, (self.icon_size, self.icon_size))
        self.selected_rect = self.arrow_icon_right.get_rect(midright=(self.WIDTH - self.SPACER, self.name_y))
        self.transfer_right = self.selected_rect.left - self.SPACER
        self.refresh_station()

# ============================================================================

        self.WEATHER_ICON_SPLIT = 0.5
        self.TEMP_VALUE_UNIT_SPLIT = 0.7

        self.wpo_conversion = {
            '53' : '51',
            '55' : '51',
            '81' : '80',
            '82' : '80',
            '63' : '61',
            '65' : '61',
            '57' : '56',
            '66' : '56',
            '67' : '56',
            '77' : '71',
            '73' : '71',
            '75' : '71',
            '86' : '85',
            '57' : '56',
            '96' : '95',
            '99' : '95'
        }

        weather_width_two_column = self.divider - 3 * self.SPACER
        self.weather_icon_size = int(weather_width_two_column * self.WEATHER_ICON_SPLIT)
        self.curr_temp_size = weather_width_two_column - self.weather_icon_size
        self.curr_temp_unit_x = self.divider - int(self.SPACER + self.curr_temp_size * (1 - self.TEMP_VALUE_UNIT_SPLIT))
        
        weather_width_three_column = self.divider - 4 * self.SPACER
        self.three_col_width = weather_width_three_column // 3

        weather_width_four_column = self.divider - 5 * self.SPACER
        self.four_col_width = weather_width_four_column // 4

        self.WEATHER_BG = (25, 25, 25)
        self.weather_message = pygame.font.SysFont("Helvetica", int(self.curr_temp_size * 0.15)).render(
            "Weather unavailable", True, (220, 220, 220))

    def set_config(self, config):
        moved = selection_changes(current_selection(config)) != selection_changes(current_selection(self.config))
        self.config = config
        if moved:
            self.north_next = self.south_next = None
            self.north_following = self.south_following = None
        self.refresh_station()
        self.refresh_alerts()

    def set_data(self, trains, weather, alerts):
        if trains is not self.trains:
            self.trains = trains
            self.refresh_station()
        if alerts is not self.alerts:
            self.alerts = alerts
            self.refresh_alerts()
        if weather is not self.weather:
            self.weather = weather
            if weather is not None:
                self.prepare_weather()

        # Fill in as soon as trains arrive instead of waiting for the next animation
        if not (self.north_next or self.south_next):
            self.refresh_train_text()

    def refresh_station(self):
        """Work out which transfer to offer, and draw the station name to fit beside the buttons."""
        station_id = self.config['station']['id']
        self.lines = lines_with(self.config['route']['id'], complex_of(station_id))
        self.line_trains = trains_on(self.trains or {}, self.lines)

        # Always leave room for the most bullets this station could need, even while there are
        # fewer or none, so the name never changes size
        room = self.transfer_width(most_transfer_lines(station_id))

        self.transfer = next_transfer(self.trains or {}, self.lines[0])
        if self.transfer:
            self.transfer_icon = self.draw_transfer_icon(self.transfer[0], room)
            self.transfer_rect = self.transfer_icon.get_rect(midright=(self.transfer_right, self.name_y))

        header_font = pygame.font.SysFont("Helvetica", int(self.train_height * 0.14), bold=True)
        self.direction_headers = {direction: header_font.render(name, True, (170, 170, 170))
                                  for direction, name in direction_names(station_id).items()}

        self.station_name_surface = render_to_fit(
            self.config['station']['name'], "Helvetica", int(self.STATION_NAME_HEIGHT * 0.99),
            self.transfer_right - room - self.SPACER - (self.divider + self.SPACER), (255, 255, 255), bold=True)

    def transfer_width(self, count):
        """One line gets a full-size bullet; several get smaller ones that slightly overlap."""
        if count == 1:
            return self.icon_size
        size = int(self.icon_size * 0.8)
        return size + (count - 1) * int(size * 0.8)

    def draw_transfer_icon(self, lines, max_width):
        width = min(self.transfer_width(len(lines)), max_width)
        size = self.icon_size if len(lines) == 1 else int(self.icon_size * 0.8)
        icon = pygame.Surface((width, self.icon_size), pygame.SRCALPHA)
        for i, line in enumerate(lines):
            bullet = pygame.transform.smoothscale(self.bullets[bullet_key(line, self.bullets)], (size, size))
            x = i * (width - size) // max(1, len(lines) - 1)
            icon.blit(bullet, (x, (self.icon_size - size) // 2))
        return icon

    def refresh_alerts(self):
        self.alert_strip.set_alerts(None if self.alerts is None else alerts_for(
            self.alerts, self.lines, self.config['station']['id']))

    def refresh_train_text(self):
        following = max(self.old_train, 2)
        self.north_next = get_train_text('N', self.line_trains, 1)
        self.south_next = get_train_text('S', self.line_trains, 1)
        self.north_following = get_train_text('N', self.line_trains, following)
        self.south_following = get_train_text('S', self.line_trains, following)

    def prepare_weather(self):
        """Draw the weather text and icons once per download; render() only places them."""
        self.weather_current, self.weather_hourly, self.weather_daily = self.weather

        wpo = self.weather_current['weather_code']
        wpo = self.wpo_conversion.get(wpo, wpo)
        self.weather_image = self.wpo_icons[wpo]

        self.curr_temp = self.weather_current['temperature_2m']
        self.real_feel = self.weather_current['apparent_temperature']
        self.precip = self.weather_daily.at[0, 'precipitation_max']
        self.humid = self.weather_current['relative_humidity_2m']
        self.wind = self.weather_current['wind_speed_10m']
        self.uv = self.weather_daily.at[0, 'uv_index_category']
        self.sunrise = self.weather_daily.at[0, 'sunrise']
        self.sunset = self.weather_daily.at[0, 'sunset']
        self.weather_image = add_transparent_border(self.weather_image, 28)
        orig_width, orig_height = self.weather_image.get_size()
        scale_factor = self.weather_icon_size / orig_height
        target_width = int(orig_width * scale_factor)
        self.weather_image = pygame.transform.smoothscale(self.weather_image, (target_width, self.weather_icon_size))
        
        # FONTS ------------------------------------------------------
        curr_temp_font = pygame.font.SysFont("Helvetica", int(self.curr_temp_size * 0.5), bold=False)
        curr_unit_font = pygame.font.SysFont("Helvetica", int(self.curr_temp_size * 0.25), bold=False)
        real_feel_font = pygame.font.SysFont("Helvetica", int(self.curr_temp_size * 0.15), bold=False, italic=False)
        stat_desc_font = pygame.font.SysFont("Helvetica", int(self.curr_temp_size * 0.12), bold=False, italic=False)
        curr_stat_font = pygame.font.SysFont("Helvetica", int(self.curr_temp_size * 0.15), bold=False)
        daily_desc_font = pygame.font.SysFont("Helvetica", int(self.curr_temp_size * 0.11), bold=False, italic=False)
        daily_value_font = pygame.font.SysFont("Helvetica", int(self.curr_temp_size * 0.13), bold=False)

        # CURRENT ------------------------------------------------------
        self.curr_temp_surface = curr_temp_font.render(self.curr_temp, True, (255, 255, 255))
        self.curr_unit_surface = curr_unit_font.render('°F', True, (255, 255, 255))
        self.real_feel_surface = real_feel_font.render(f'Feels like {self.real_feel}°', True, (220, 220, 220))
        
        # HOURLY ------------------------------------------------------
        self.hourly_stats = []

        HOURLY_TRANSPARENT_BORDER = 50

        orig_width, orig_height = self.weather_image.get_size()
        scale_factor = self.curr_temp_size * 0.12 / orig_height
        target_width = int(orig_width * scale_factor)
        target_height = int(self.curr_temp_size * 0.12)

        hourly_precip_icon = pygame.transform.smoothscale(add_transparent_border(self.weather_icons['raindrop'], 20), (target_width, target_height))
        
        orig_width, orig_height = self.weather_image.get_size()
        scale_factor = self.four_col_width / orig_height
        target_width = int(orig_width * scale_factor)
        target_height = int(self.four_col_width)

        for index, row in self.weather_hourly.iterrows():
            hour = curr_stat_font.render(row['hour_label'], True, (255, 255, 255)) 
            
            wpo = row['weather_code']
            wpo = self.wpo_conversion.get(wpo, wpo)
            icon = self.wpo_icons[wpo]
            icon = pygame.transform.smoothscale(add_transparent_border(icon, HOURLY_TRANSPARENT_BORDER), (target_width, target_height))

            temp = stat_desc_font.render(f"{round(row['temperature_2m'])}°F", True, (255, 255, 255)) 
            precip = stat_desc_font.render(f"{round(row['max_precip_last_hour'])}%", True, (255, 255, 255)) 

            self.hourly_stats.append([hour, icon, temp, hourly_precip_icon, precip])

        # DAY STATS ------------------------------------------------------
        self.stats_rows = 2
        self.stats_cols = 3

        precip_desc_surface = daily_desc_font.render(f'Precipitation', True, (220, 220, 220))
        humid_desc_surface = daily_desc_font.render(f'Humidity', True, (220, 220, 220))
        uv_desc_surface =  daily_desc_font.render(f'UV Index', True, (220, 220, 220))
        wind_desc_surface = daily_desc_font.render(f'Wind Speed', True, (220, 220, 220))
        sunrise_desc_surface = daily_desc_font.render(f'Sunrise', True, (220, 220, 220))
        sunset_desc_surface =  daily_desc_font.render(f'Sunset', True, (220, 220, 220)) 

        precip_value_surface = daily_value_font.render(f'{self.precip}%', True, (255, 255, 255))
        humid_value_surface = daily_value_font.render(f'{self.humid}%', True, (255, 255, 255))
        uv_value_surface =  daily_value_font.render(f'{self.uv}', True, (255, 255, 255))
        wind_value_surface = daily_value_font.render(f'{self.wind} mph', True, (255, 255, 255))
        sunrise_value_surface = daily_value_font.render(f'{self.sunrise}', True, (255, 255, 255))
        sunset_value_surface =  daily_value_font.render(f'{self.sunset}', True, (255, 255, 255))

        DAY_STATS_SCALER = 0.6

        orig_width, orig_height = self.weather_image.get_size()
        scale_factor = DAY_STATS_SCALER * self.three_col_width / orig_height
        target_width = int(orig_width * scale_factor)
        target_height = int(DAY_STATS_SCALER * self.three_col_width )


        precip_icon = pygame.transform.smoothscale(add_transparent_border(self.weather_icons["precipitation"], 2), (target_width, target_height))
        humid_icon = pygame.transform.smoothscale(add_transparent_border(self.weather_icons["humidity"], 13), (target_width, target_height))
        uv_icon = pygame.transform.smoothscale(add_transparent_border(self.weather_icons["uv"], 4), (target_width, target_height))
        wind_icon = pygame.transform.smoothscale(add_transparent_border(self.weather_icons["wind"], 8), (target_width, target_height))
        sunrise_icon = pygame.transform.smoothscale(add_transparent_border(self.weather_icons["sunrise"], 4), (target_width, target_height))
        sunset_icon = pygame.transform.smoothscale(add_transparent_border(self.weather_icons["sunset"], 4), (target_width, target_height))

        self.curr_stats = [
            [wind_icon, wind_desc_surface, wind_value_surface],
            [precip_icon, precip_desc_surface, precip_value_surface],
            [sunrise_icon, sunrise_desc_surface, sunrise_value_surface],
            [uv_icon, uv_desc_surface, uv_value_surface],
            [humid_icon, humid_desc_surface, humid_value_surface],
            [sunset_icon, sunset_desc_surface, sunset_value_surface]
        ]

    def load_images(self):
        assets_dir = os.path.join(os.path.dirname(__file__), "../../../assets/images")

        # Load icon for banner
        icons_dir = os.path.join(assets_dir, "icons")
        gear_path = os.path.join(icons_dir, "gear_filled.png")
        self.gear_icon = pygame.image.load(gear_path).convert_alpha()
        self.gear_icon = add_transparent_border(self.gear_icon, self.ICON_TRANSPARENT_BORDER)

        # load icon for next progressing to next station
        arrow_path = os.path.join(icons_dir, "arrow_subway.png")
        self.arrow_icon_right = pygame.image.load(arrow_path).convert_alpha()

        self.alert_icons = {
            name: pygame.image.load(os.path.join(icons_dir, filename)).convert_alpha()
            for name, filename in (("live", "alert_red.png"),
                                   ("planned", "alert_yellow.png"),
                                   ("clear", "green_check.png"))
        }

        # Load train image 
        train_path = os.path.join(assets_dir, "r211.png")
        train_image = pygame.image.load(train_path).convert_alpha()
        train_image = crop_transparent_border(train_image)

        # Resize to right height
        orig_width, orig_height = train_image.get_size()
        scale_factor = self.TRAIN_HEIGHT / orig_height
        target_width = int(orig_width * scale_factor)
        self.train_image = pygame.transform.smoothscale(train_image, (target_width, self.TRAIN_HEIGHT))
       
        # Create a flipped version of the train to run in the opposite direction
        self.train_flipped = pygame.transform.flip(self.train_image, True, False)
        self.train_width, self.train_height = self.train_image.get_size()

        # Load subway bullets
        bullets_dir = os.path.join(assets_dir, "bullets")
        self.bullets = {}  # Dictionary to store bullet images

        if os.path.exists(bullets_dir):
            for filename in os.listdir(bullets_dir):
                if filename.endswith(".png"):
                    bullet_name = os.path.splitext(filename)[0]
                    bullet_path = os.path.join(bullets_dir, filename)
                    try:
                        bullet_image = pygame.image.load(bullet_path).convert_alpha()
                        self.bullets[bullet_name.upper()] = bullet_image
                    except pygame.error as e:
                        print(f"Failed to load {filename}: {e}")
        else:
            print(f"Subway bullets folder not found: {bullets_dir}")

        # Load subway bullets
        weather_dir = os.path.join(assets_dir, "weather_icons")
        self.weather_icons = {}  # Dictionary to store bullet images

        if os.path.exists(weather_dir):
            for filename in os.listdir(weather_dir):
                if filename.endswith(".png"):
                    weather_name = os.path.splitext(filename)[0]
                    weather_path = os.path.join(weather_dir, filename)
                    try:
                        weather_image = pygame.image.load(weather_path).convert_alpha()
                        self.weather_icons[weather_name] = weather_image
                    except pygame.error as e:
                        print(f"Failed to load {filename}: {e}")
        else:
            print(f"Subway bullets folder not found: {weather_dir}")

        # Load WPO Icons
        wpo_directory = os.path.join(assets_dir, "wpo_icons")
        self.wpo_icons = {}  # Dictionary to store bullet images

        if os.path.exists(wpo_directory):
            for filename in os.listdir(wpo_directory):
                if filename.endswith(".png"):
                    weather_name = os.path.splitext(filename)[0]
                    weather_path = os.path.join(wpo_directory, filename)
                    try:
                        weather_image = pygame.image.load(weather_path).convert_alpha()
                        self.wpo_icons[weather_name] = weather_image
                    except pygame.error as e:
                        print(f"Failed to load {filename}: {e}")
        else:
            print(f"Subway bullets folder not found: {wpo_directory}")

    def handle_event(self, event):
        if self.settings_button.handle_event(event):
            return "goto:SettingsScreen"

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # Touch areas are a little larger than the icons
            if self.transfer and self.transfer_rect.inflate(16, 20).collidepoint(event.pos):
                lines, station_id = self.transfer
                return ["config", selection_changes(selection(lines[0], station_id))]

            if self.selected_rect.inflate(16, 20).collidepoint(event.pos):
                station = next_selected(self.config)
                if station:
                    # Cards fall on the train side only: right of the weather, below the banner
                    top = self.BANNER_HEIGHT + self.BORDER_THICKNESS
                    area = pygame.Rect(self.divider + 1, top, self.WIDTH - self.divider - 1, self.HEIGHT - top)
                    return ["rain", area, ["config", selection_changes(station)]]
                return "goto:SelectedStationsScreen:HomeScreen"  # nowhere to cycle to yet

        return None

    def update(self):
        self.alert_strip.update()

        pixels_per_frame = (self.train_screen_width + 2 * self.train_width) // (self.TRAIN_SPEED * self.frame_rate)
        waiting_frames = self.TRAIN_WAIT_TIME * self.frame_rate
        self.train1_x += pixels_per_frame
        self.train2_x -= pixels_per_frame

        if self.old_train != self.curr_train and self.train1_x < self.divider and self.train1_x + self.train_width > self.WIDTH:
            self.old_train = self.curr_train
            self.refresh_train_text()
            self.refresh_alerts()  # some may have started or ended since the last download

        if self.train1_x > self.WIDTH:
            if self.first_pass:
                self.first_pass = False
            self.counter += 1
            if self.counter >= waiting_frames:
                self.train1_x = -self.train_width + self.divider
                self.train2_x = self.WIDTH
                self.counter = 0  
                self.curr_train += 1
                if self.curr_train > self.num_trains:
                    self.curr_train = 2 

    def render(self):
        self.screen.fill(self.SCREEN_BG)

        now_str = datetime.now().strftime("%A, %B %d     %I:%M %p")

        draw_banner(
            screen=self.screen,
            screen_width=self.WIDTH,
            banner_height=self.BANNER_HEIGHT,
            banner_font=self.banner_font,
            banner_background_color=self.BANNER_BG,
            banner_border_color=self.BORDER_COLOR,
            banner_border_thickness=self.BORDER_THICKNESS,
            left_text="",
            center_text=now_str,
            right_text="",
            right_button=self.settings_button
        )

        train1_y = self.BANNER_HEIGHT + self.STATION_NAME_HEIGHT + 2 * self.SPACER
        train2_y = train1_y + self.train_height + self.SPACER

        # --- Background rectangles behind text ---
        bg_rect_height = self.train_height

        # Placeholder y-values; adjust as needed
        rect1_y = self.BANNER_HEIGHT + self.BORDER_THICKNESS + self.STATION_NAME_HEIGHT + 2 * self.SPACER
        rect2_y = rect1_y + self.train_height + self.SPACER

        self.screen.blit(self.station_name_surface, self.station_name_surface.get_rect(
            midleft=(self.divider + self.SPACER, self.name_y)))

        if self.first_pass:
            train1_rect = pygame.Rect(self.train1_x, rect1_y, self.train_width + self.WIDTH, bg_rect_height)
            train2_rect = pygame.Rect(0, rect2_y, self.train2_x + self.train_width, bg_rect_height)
        else:
            train1_rect = pygame.Rect(self.train1_x, rect1_y, self.train_width, bg_rect_height)
            train2_rect = pygame.Rect(self.train2_x, rect2_y, self.train_width, bg_rect_height)

        
        # --- Direction headers, each with a line out to the right edge ---
        for direction, top in (('N', train1_y), ('S', train2_y)):
            header = self.direction_headers[direction]
            header_rect = header.get_rect(midleft=(self.divider + self.SPACER, top + self.train_height // 10))
            self.screen.blit(header, header_rect)
            pygame.draw.line(self.screen, (70, 70, 70), (header_rect.right + 10, header_rect.centery),
                             (self.WIDTH - self.SPACER, header_rect.centery))

        following = max(self.old_train, 2)
        for train, position, y in (
            (self.north_next, 1, train1_y + 4 * self.train_height // 10),
            (self.north_following, following, train1_y + 8 * self.train_height // 10),
            (self.south_next, 1, train2_y + 4 * self.train_height // 10),
            (self.south_following, following, train2_y + 8 * self.train_height // 10),
        ):
            if train:
                draw_train_time(screen=self.screen,
                                screen_width=self.WIDTH,
                                train_height=self.train_height,
                                text_y_center=y,
                                curr_train=train['train_num'],
                                destination=train['destination'],
                                minutes_to_arrival=train['minutes'],
                                bullet=train['bullet'],
                                bullets_dict=self.bullets,
                                divider=self.divider)
            else:
                draw_no_train_time(screen=self.screen,
                                   screen_width=self.WIDTH,
                                   train_height=self.train_height,
                                   text_y_center=y,
                                   curr_train=position,
                                   divider=self.divider,
                                   message="Loading..." if self.trains is None else "No train info available")

        pygame.draw.rect(self.screen, self.SCREEN_BG, train1_rect)
        pygame.draw.rect(self.screen, self.SCREEN_BG, train2_rect)

        # --- Draw trains on top ---
        self.screen.blit(self.train_flipped, (self.train1_x, train1_y))
        self.screen.blit(self.train_image, (self.train2_x, train2_y))

        self.alert_strip.draw(self.screen)

        # --- Draw transfer lines and selected stations arrow ---
        if self.transfer:
            self.screen.blit(self.transfer_icon, self.transfer_rect)
        self.screen.blit(self.arrow_icon_right, self.selected_rect)

        # pygame.draw.rect(self.screen, self.WEATHER_BG, self.weather_background_rect)
        pygame.draw.rect(self.screen, self.WEATHER_BG, self.weather_background_rect)
        pygame.draw.line(self.screen, self.BORDER_COLOR, (self.divider, self.BANNER_HEIGHT + self.BORDER_THICKNESS), (self.divider, self.HEIGHT), 1)

        # ----------------------------------------------------------
        # ----------------- WEATHER SECTION ------------------------
        # ----------------------------------------------------------

        if self.weather is None:
            self.screen.blit(self.weather_message, self.weather_message.get_rect(center=self.weather_background_rect.center))
            return

        self.screen.blit(self.weather_image, (self.SPACER, self.SPACER + self.BANNER_HEIGHT))

        bottom_banner = self.BANNER_HEIGHT + self.BORDER_THICKNESS
        temp_y =  bottom_banner + self.SPACER + self.weather_icon_size // 2 - 9
        real_feel_y = bottom_banner + self.SPACER + self.weather_icon_size
        hourly_stats_y = real_feel_y + int(1.5 * self.SPACER)
        stat_text_y = real_feel_y + 2 * self.SPACER + self.three_col_width + 120


        curr_temp_rect = self.curr_temp_surface.get_rect(midright=(self.curr_temp_unit_x, temp_y))
        self.screen.blit(self.curr_temp_surface, curr_temp_rect)

        curr_unit_rect = self.curr_unit_surface.get_rect(midleft=(self.curr_temp_unit_x, temp_y - 8))
        self.screen.blit(self.curr_unit_surface, curr_unit_rect)

        real_feel_rect = self.real_feel_surface.get_rect(midbottom=(self.divider - (self.SPACER + self.curr_temp_size // 2 + 3), real_feel_y - 13))
        self.screen.blit(self.real_feel_surface, real_feel_rect)

        for i, (hour, icon, temp, precip_icon, precip) in enumerate(self.hourly_stats):
            x = self.SPACER + self.four_col_width // 2 + i * (self.four_col_width + self.SPACER)
            
            hour_rect = hour.get_rect(midbottom=(x, hourly_stats_y))
            self.screen.blit(hour, hour_rect)

            icon_rect = icon.get_rect(midtop=(x, hourly_stats_y))
            self.screen.blit(icon, icon_rect)

            temp_rect = temp.get_rect(midtop=(x, hourly_stats_y + self.four_col_width))
            self.screen.blit(temp, temp_rect)

            precip_icon_rect = precip_icon.get_rect(topright=(x - 4, hourly_stats_y + self.four_col_width + 14))
            self.screen.blit(precip_icon, precip_icon_rect)

            precip_rect = precip.get_rect(topleft=(x - 1, hourly_stats_y + self.four_col_width + 14))
            self.screen.blit(precip, precip_rect)

        y = precip_rect.bottom + int(self.SPACER * 1.3)

        for i, (icon, desc, stat) in enumerate(self.curr_stats):
            
            x = self.SPACER + self.three_col_width // 2 + (i % self.stats_cols) * (self.three_col_width + self.SPACER)
            y_top = y + int((i // self.stats_cols) * (self.three_col_width + 1.2 * self.SPACER))

            icon_rect = icon.get_rect(midtop=(x, y_top))
            self.screen.blit(icon, icon_rect)

            desc_rect = desc.get_rect(midbottom=(x, y_top + self.three_col_width - 8))
            self.screen.blit(desc, desc_rect)

            stat_rect = stat.get_rect(midtop=(x, y_top + self.three_col_width - 8))
            self.screen.blit(stat, stat_rect)
