import os

import pygame

from gui.base_screen import BaseScreen
from gui.gui_utils import Button, add_transparent_border, draw_banner
from preferences import PREFERENCES, get_preference, step_preference


class PreferencesScreen(BaseScreen):
    """Display Settings: one row per setting, with - and + to change it."""
    ROWS = 5

    TEXT_COLOR = (255, 255, 255)
    DIM_COLOR = (75, 75, 75)
    ROW_COLOR = (20, 20, 20)
    BORDER_COLOR = (100, 100, 100)

    def __init__(self, screen, frame_rate, config):
        super().__init__(screen)
        self.config = config
        self.page = 0
        self.last_page = (len(PREFERENCES) - 1) // self.ROWS

        width, height = screen.get_size()
        self.banner_height = int(height * 0.12)
        spacer = int(height * 0.05)
        arrow_size = int(height * 0.10)
        row_height = (height - self.banner_height - arrow_size - (self.ROWS + 2) * spacer) // self.ROWS

        self.banner_font = pygame.font.SysFont("Helvetica", int(self.banner_height * 0.46), bold=True)
        self.font = pygame.font.SysFont("Helvetica", int(row_height * 0.5), bold=True)

        self.rows = []  # for each row: whole row, minus button, value, plus button
        for i in range(self.ROWS):
            row = pygame.Rect(spacer, self.banner_height + spacer + i * (row_height + spacer),
                              width - 2 * spacer, row_height)
            plus = pygame.Rect(row.right - 56, row.top, 56, row_height)
            value = pygame.Rect(plus.left - 130, row.top, 130, row_height)
            minus = pygame.Rect(value.left - 56, row.top, 56, row_height)
            self.rows.append((row, minus, value, plus))

        icons_dir = os.path.join(os.path.dirname(__file__), "../../../assets/images/icons")
        load = lambda name: pygame.image.load(os.path.join(icons_dir, name)).convert_alpha()
        self.return_button = Button(
            text=None, pos=(width - self.banner_height, 0), size=(self.banner_height, self.banner_height),
            font=None, bg_color=(0, 0, 0), text_color=self.TEXT_COLOR, hover_color=(0, 0, 0),
            icon=add_transparent_border(load("undo.png"), 20))

        self.right_arrow = pygame.transform.smoothscale(load("arrow_subway.png"), (arrow_size, arrow_size))
        self.left_arrow = pygame.transform.flip(self.right_arrow, True, False)
        arrow_top = height - arrow_size - spacer
        self.left_rect = self.left_arrow.get_rect(topleft=(spacer, arrow_top))
        self.right_rect = self.right_arrow.get_rect(topright=(width - spacer, arrow_top))

        self.reset_rect = pygame.Rect(0, 0, 240, row_height)
        self.reset_rect.center = (width // 2, self.left_rect.centery)

    def visible(self):
        start = self.page * self.ROWS
        return zip(PREFERENCES[start:start + self.ROWS], self.rows)

    def handle_event(self, event):
        if self.return_button.handle_event(event):
            return "goto:SettingsScreen"
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return None

        for rect, change in ((self.left_rect, -1), (self.right_rect, 1)):
            if rect.collidepoint(event.pos):
                self.page = (self.page + change) % (self.last_page + 1)
                return "pressed"

        if self.reset_rect.collidepoint(event.pos):
            return ["config", {"settings": {}}]

        for preference, (_, minus, _, plus) in self.visible():
            for rect, direction in ((minus, -1), (plus, 1)):
                if rect.collidepoint(event.pos):
                    value = step_preference(self.config, preference.key, direction)
                    return None if value is None else ["config", {f"settings:{preference.key}": value}]
        return None

    def render(self):
        self.screen.fill((0, 0, 0))
        draw_banner(screen=self.screen, screen_width=self.screen.get_width(), banner_height=self.banner_height,
                    banner_font=self.banner_font, banner_background_color=(0, 0, 0),
                    banner_border_color=self.TEXT_COLOR, left_text="Display Settings",
                    right_button=self.return_button)

        for preference, (row, minus, value, plus) in self.visible():
            self._draw_box(row)
            label = self.font.render(preference.label, True, self.TEXT_COLOR)
            self.screen.blit(label, label.get_rect(midleft=(row.left + 16, row.centery)))

            text = self.font.render(preference.text(get_preference(self.config, preference.key)),
                                    True, self.TEXT_COLOR)
            self.screen.blit(text, text.get_rect(center=value.center))

            for rect, direction in ((minus, -1), (plus, 1)):
                can_step = step_preference(self.config, preference.key, direction) is not None
                self._draw_sign(rect.center, direction > 0, self.TEXT_COLOR if can_step else self.DIM_COLOR)

        self._draw_box(self.reset_rect)
        reset = self.font.render("Reset to defaults", True, self.TEXT_COLOR)
        self.screen.blit(reset, reset.get_rect(center=self.reset_rect.center))

        self.screen.blit(self.left_arrow, self.left_rect)
        self.screen.blit(self.right_arrow, self.right_rect)

    def _draw_box(self, rect):
        pygame.draw.rect(self.screen, self.ROW_COLOR, rect)
        pygame.draw.rect(self.screen, self.BORDER_COLOR, rect, 1)

    def _draw_sign(self, center, plus, color):
        """Thick, square-ended - or +, to match the arrows."""
        bar = pygame.Rect(0, 0, 18, 5)
        bar.center = center
        self.screen.fill(color, bar)
        if plus:
            post = pygame.Rect(0, 0, 5, 18)
            post.center = bar.center
            self.screen.fill(color, post)
