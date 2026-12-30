import pygame
import os
from selected_stations import (MAX_SELECTED, current_selection, get_selected, is_selected, is_same,
                       selection_changes, toggle_selected)
from gui.gui_utils import crop_transparent_border, draw_banner, add_transparent_border, Button
from gui.base_screen import BaseScreen
from stations import lines_with, selection, stations_on

class StationSelectScreen(BaseScreen):
    TITLE = "Station Select"
    EMPTY_MESSAGE = "No stations found"
    RETURN_TO = "BulletSelectScreen"
    MESSAGE_TIME = 3  # seconds

    def __init__(self, screen, frame_rate, route_id, config):
        super().__init__(screen)
        self.screen = screen
        self.frame_rate = frame_rate
        self.WIDTH, self.HEIGHT = screen.get_size()
        self.route_id = route_id
        self.config = config
        self.message_frames = 0  # how much longer to say there's no room to select more

        # Layout constants
        self.BANNER_HEIGHT = int(self.HEIGHT * 0.12)
        self.SPACER = int(self.HEIGHT * 0.05)

        self.PAGE_SELECT_BUTTON_HEIGHT = int(self.HEIGHT * 0.10)

        # Colors
        self.SCREEN_BG = (0, 0, 0)
        self.BANNER_BG = (0, 0, 0)
        self.BORDER_COLOR = (255, 255, 255)
        self.BORDER_THICKNESS = 1
        self.BUTTON_BG_COLOR = (20, 20, 20)
        self.BUTTON_BORDER_COLOR = (100, 100, 100)
        self.BUTTON_BORDER_THICKNESS = 1
        self.BUTTON_BORDER_SIDES = ["top", "bottom", "left", "right"]

        self.BULLET_BORDER_PADDING = 10

        self.RETURN_TRANSPARENT_BORDER = 20
        self.CHECK_TRANSPARENT_BORDER = 60

        self.BULLET_SIZE_SCALAR = 0.7
        self.CHECK_SIZE_SCALAR = 1.0

        # Fonts
        self.banner_font = pygame.font.SysFont("Helvetica", int(self.BANNER_HEIGHT * 0.46), bold=True)

        self.load_images()
        self.station_rows = self.load_rows()

        self.page = 0
        self.n_row = 5

        self.return_button = Button(
            text=None,  # icon-only button
            pos=(self.WIDTH - self.BANNER_HEIGHT, 0),
            size=(self.BANNER_HEIGHT, self.BANNER_HEIGHT),
            font=None,
            bg_color=self.BANNER_BG,
            text_color=(255, 255, 255),
            hover_color=self.BANNER_BG,
            icon=self.undo_icon
        )

        self.station_buttons = []
        self.button_width = self.WIDTH - 2 * self.SPACER
        self.button_height = int((self.HEIGHT - ((self.n_row + 2) * self.SPACER + self.BANNER_HEIGHT + self.PAGE_SELECT_BUTTON_HEIGHT)) / self.n_row)
        self.button_font = pygame.font.SysFont("Helvetica", int(self.button_height * 0.5), bold=True)

        for i, station in enumerate(self.station_rows):
            button_y = (i % self.n_row) * (self.button_height + self.SPACER) + self.SPACER + self.BANNER_HEIGHT
            btn = Button(
                text=f"[left]       {station['label']}",
                pos=(self.SPACER, button_y),
                size=(self.button_width, self.button_height),
                font=self.button_font,
                bg_color=self.BUTTON_BG_COLOR,
                text_color=(255, 255, 255),
                hover_color=(90, 90, 90),
                border_color=self.BUTTON_BORDER_COLOR,
                border_thickness=self.BUTTON_BORDER_THICKNESS,
                border_sides=self.BUTTON_BORDER_SIDES
            )

            btn.selection = station['selection']
            btn.mark_rect = pygame.Rect(0, 0, self.button_height, self.button_height)
            btn.mark_rect.midright = btn.rect.midright

            btn.bullets = []
            for rid in station['bullets']:
                if rid in self.bullets:
                    bullet_img = self.bullets[rid]
                    scale_height = int(self.button_height * self.BULLET_SIZE_SCALAR)
                    scale_width = int(bullet_img.get_width() * (scale_height / bullet_img.get_height()))
                    scaled_bullet = pygame.transform.smoothscale(bullet_img, (scale_width, scale_height))
                    btn.bullets.append(scaled_bullet)

            self.station_buttons.append(btn)

        check_scale_height = int(self.button_height * self.CHECK_SIZE_SCALAR)
        check_scale_width = int(self.check_icon.get_width() * (check_scale_height / self.check_icon.get_height()))
        self.check_icon = pygame.transform.smoothscale(self.check_icon, (check_scale_height, check_scale_width))

        # The home screen's arrow marks selected stations: white when selected, dim when not
        mark_size = int(self.button_height * 0.6)
        chosen = pygame.transform.smoothscale(self.arrow_icon_right, (mark_size, mark_size))
        not_chosen = chosen.copy()
        not_chosen.fill((75, 75, 75, 255), special_flags=pygame.BLEND_RGBA_MULT)
        self.selected_marks = {True: chosen, False: not_chosen}

        # Arrow Buttons
        arrow_button_size = (self.PAGE_SELECT_BUTTON_HEIGHT, self.PAGE_SELECT_BUTTON_HEIGHT)
        arrow_y = self.HEIGHT - self.PAGE_SELECT_BUTTON_HEIGHT - self.SPACER
        arrow_padding = self.SPACER

        self.left_button = Button(
            text=None,
            pos=(arrow_padding, arrow_y),
            size=arrow_button_size,
            font=self.banner_font,
            bg_color=self.SCREEN_BG,
            text_color=(255, 255, 255),
            hover_color=self.SCREEN_BG,
            icon=self.arrow_icon_left
        )

        self.right_button = Button(
            text=None,
            pos=(self.WIDTH - arrow_padding - arrow_button_size[0], arrow_y),
            size=arrow_button_size,
            font=self.banner_font,
            bg_color=self.SCREEN_BG,
            text_color=(255, 255, 255),
            hover_color=self.SCREEN_BG,
            icon=self.arrow_icon_right
        )

    def load_images(self):

        assets_dir = os.path.join(os.path.dirname(__file__), "../../../assets/images")

        # Load icon for banner
        icons_dir = os.path.join(assets_dir, "icons")
        undo_path = os.path.join(icons_dir, "undo.png")
        self.undo_icon = pygame.image.load(undo_path).convert_alpha()
        self.undo_icon = add_transparent_border(self.undo_icon, self.RETURN_TRANSPARENT_BORDER)
        
        check_path = os.path.join(icons_dir, "green_check.png")
        self.check_icon = pygame.image.load(check_path).convert_alpha()
        self.check_icon = add_transparent_border(self.check_icon, self.CHECK_TRANSPARENT_BORDER)

        arrow_path = os.path.join(icons_dir, "arrow_subway.png")
        self.arrow_icon_right = pygame.image.load(arrow_path).convert_alpha()
        self.arrow_icon_left = pygame.transform.flip(self.arrow_icon_right, True, False)


        # Load subway bullets
        bullets_dir = os.path.join(assets_dir, "bullets")
        self.bullets = {}  # Dictionary to store bullet images

        if os.path.exists(bullets_dir):
            for filename in os.listdir(bullets_dir):
                if filename.endswith(".png"):
                    bullet_name = os.path.splitext(filename)[0]
                    if not bullet_name.endswith('d') or bullet_name.startswith('d'):
                        bullet_path = os.path.join(bullets_dir, filename)
                        try:
                            bullet_image = pygame.image.load(bullet_path).convert_alpha()
                            bullet_image = add_transparent_border(bullet_image, self.BULLET_BORDER_PADDING)
                            self.bullets[bullet_name.upper()] = bullet_image
                        except pygame.error as e:
                            print(f"Failed to load {filename}: {e}")
        else:
            print(f"Subway bullets folder not found: {bullets_dir}")

    def load_rows(self):
        """Each row: the station to select, its label, and the line bullets shown on the right."""
        return [{'selection': selection(self.route_id, station['station_id']),
                 'label': f"{station['stop_sequence']}.  {station['station_name']}",
                 'bullets': [route for route in station['transfer_routes'] if route != self.route_id]}
                for station in stations_on(self.route_id)]

    def last_page(self):
        return max(0, (len(self.station_buttons) - 1) // self.n_row)

    def handle_event(self, event):
        if self.return_button.handle_event(event):
            return f"goto:{self.RETURN_TO}"
        
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mouse_pos = event.pos
            max_pages = self.last_page()

            # Check for page arrows
            if self.left_button.rect.collidepoint(mouse_pos):
                if self.page > 0:
                    self.page -= 1
                else:
                    self.page = max_pages
                return "pressed"

            elif self.right_button.rect.collidepoint(mouse_pos):
                if self.page < max_pages:
                    self.page += 1
                else:
                    self.page = 0
                return "pressed"

            # Check for station button click
            start = self.page * self.n_row
            end = min(start + self.n_row, len(self.station_buttons))
            for button in self.station_buttons[start:end]:
                if button.rect.collidepoint(mouse_pos):
                    if button.mark_rect.collidepoint(mouse_pos):
                        selected = toggle_selected(self.config, button.selection)
                        if selected is None:
                            self.message_frames = self.MESSAGE_TIME * self.frame_rate
                            return "pressed"
                        return ["config", {"selected_stations": selected}]
                    return ["config", selection_changes(button.selection)]

    def update(self):
        self.message_frames = max(0, self.message_frames - 1)

    def render(self):
        self.screen.fill(self.SCREEN_BG)

        count = f"{len(get_selected(self.config))} of {MAX_SELECTED} selected"

        draw_banner(
            screen=self.screen,
            screen_width=self.WIDTH,
            banner_height=self.BANNER_HEIGHT,
            banner_font=self.banner_font,
            banner_background_color=self.BANNER_BG,
            banner_border_color=self.BORDER_COLOR,
            banner_border_thickness=self.BORDER_THICKNESS,
            left_text=self.TITLE,
            center_text="",
            right_text=f"Full: {count}" if self.message_frames else count,
            right_button=self.return_button
        )

        # Draw visible bullet buttons
        start = self.page * self.n_row

        end = min(start + self.n_row, len(self.station_buttons))

        if not self.station_buttons:
            message = self.button_font.render(self.EMPTY_MESSAGE, True, (200, 200, 200))
            self.screen.blit(message, message.get_rect(center=self.screen.get_rect().center))

        current = current_selection(self.config)

        for button in self.station_buttons[start:end]:
            button.hovered = button.rect.collidepoint(pygame.mouse.get_pos())
            button.draw(self.screen)
            mark = self.selected_marks[is_selected(self.config, button.selection)]
            self.screen.blit(mark, mark.get_rect(center=button.mark_rect.center))

            # Draw bullets (transfer routes only) to the right of the button
            if hasattr(button, "bullets"):

                bullet_x = button.mark_rect.left - self.BULLET_BORDER_PADDING
                bullet_y = button.rect.centery
                spacing = 5  # Pixels between bullets

                for bullet_img in reversed(button.bullets):  # right to left
                    rect = bullet_img.get_rect()
                    rect.midright = (bullet_x, bullet_y)
                    self.screen.blit(bullet_img, rect)
                    bullet_x -= rect.width + spacing

            if is_same(button.selection, current):
                check_x = button.rect.left
                check_y = button.rect.top
                rect = self.check_icon.get_rect(topleft=(check_x, check_y))  
                self.screen.blit(self.check_icon, rect)  


        if self.last_page() == 0:
            return

        # Draw paging arrows
        self.left_button.hovered = self.left_button.rect.collidepoint(pygame.mouse.get_pos())
        self.left_button.draw(self.screen)

        self.right_button.hovered = self.right_button.rect.collidepoint(pygame.mouse.get_pos())
        self.right_button.draw(self.screen)


class SelectedStationsScreen(StationSelectScreen):
    TITLE = "Selected Stations"
    EMPTY_MESSAGE = "No stations selected. Choose a subway station in settings and tap its arrow."

    def __init__(self, screen, frame_rate, config, return_to):
        self.RETURN_TO = return_to
        super().__init__(screen, frame_rate, None, config)

    def load_rows(self):
        # Fixed while the screen is open, so a station removed by mistake can be put back
        return [{'selection': station, 'label': station['name'],
                 'bullets': lines_with(station['route'], [station['id']])}
                for station in get_selected(self.config)]
