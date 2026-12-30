# screen_manager.py
import pygame

from gui.effects import MetroCardRain, PressBurst
from gui.home_screen2 import HomeScreen2
from gui.preferences_screen import PreferencesScreen
from gui.settings_screen import SettingsScreen
from gui.bullet_select_screen import BulletSelectScreen
from gui.station_select_screen import SelectedStationsScreen, StationSelectScreen

class ScreenManager:
    def __init__(self, screen, frame_rate, config):
        self.screen = screen
        self.frame_rate = frame_rate
        self.config = config
        self.current_screen = HomeScreen2(screen, frame_rate, config)
        self.burst = None
        self.rain = None
        self.after_rain = None  # result to act on once the cards hide their area

    def handle_event(self, event):
        """
        Pass an event to the current screen, which answers with what its button does:
          "goto:<screen>"        change screens
          ["config", changes]    change settings; returned to the caller to carry out
          ["rain", area, <either>]  the same, hidden behind MetroCards falling in that area
          "pressed"              handled by the screen itself
        """
        if self.rain and event.type == pygame.MOUSEBUTTONDOWN:
            return None  # already switching

        result = self.current_screen.handle_event(event)
        if not result:
            return None

        self.burst = PressBurst(event.pos, self.frame_rate)
        if result[0] == "rain":
            self.rain = MetroCardRain(result[1], self.frame_rate)
            self.after_rain = result[2]
            return None
        return self.act_on(result)

    def act_on(self, result):
        if isinstance(result, str):
            if result.startswith("goto:"):
                self.change_screen(result.split("goto:")[1])
            return None
        return result

    def update(self, config, trains, weather, alerts):
        """Advance one frame. Like handle_event, may return a settings change to carry out."""
        if config is not self.config:
            self.config = config
            self.current_screen.set_config(config)
        self.current_screen.set_data(trains, weather, alerts)
        self.current_screen.update()

        if self.burst:
            self.burst.update()
            if self.burst.done:
                self.burst = None

        if self.rain:
            self.rain.update()
            if self.rain.covering:
                return self.act_on(self.after_rain)
            if self.rain.done:
                self.rain = None
        return None

    def render(self):
        self.current_screen.render()
        if self.rain:
            self.rain.draw(self.screen)
        if self.burst:
            self.burst.draw(self.screen)

    def change_screen(self, screen_name):
        if screen_name == "HomeScreen":
            self.current_screen = HomeScreen2(self.screen, self.frame_rate, self.config)
        elif screen_name == "SettingsScreen":
            self.current_screen = SettingsScreen(self.screen, self.frame_rate)
        elif screen_name == "PreferencesScreen":
            self.current_screen = PreferencesScreen(self.screen, self.frame_rate, self.config)
        elif screen_name == "BulletSelectScreen":
            self.current_screen = BulletSelectScreen(self.screen, self.frame_rate)
        elif screen_name.startswith("SelectedStationsScreen"):
            return_to = screen_name.split("SelectedStationsScreen:")[1]
            self.current_screen = SelectedStationsScreen(self.screen, self.frame_rate, self.config, return_to)
        elif screen_name.startswith("StationSelectScreen"):
            route_id = screen_name.split("StationSelectScreen:")[1]
            self.current_screen = StationSelectScreen(self.screen, self.frame_rate, route_id, self.config)
