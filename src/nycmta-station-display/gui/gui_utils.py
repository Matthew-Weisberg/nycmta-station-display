import pygame                 # Pygame library for GUI and graphics rendering

from routes import bullet_key

# Arial on Windows and macOS. A Raspberry Pi has Liberation Sans, whose letters are exactly as wide.
# That one has to come first: when Arial is missing, pygame swaps in any similar font it finds.
FONT = "liberationsans,arial"

# -----------------------------------------------------------------------------------------------------------------
#   Class:      Button
#   Input:      text (str)                – Label to display on the button (optional if icon is used)
#               pos (tuple[int, int])     – (x, y) top-left position of the button
#               size (tuple[int, int])    – Width and height of the button
#               font (pygame.Font)        – Font used for rendering text
#               bg_color (tuple[int])     – RGB background color
#               text_color (tuple[int])   – RGB color for the text
#               hover_color (tuple[int])  – RGB color for hover state
#               icon (pygame.Surface)     – Optional icon to display instead of text
#               border_color (tuple[int]) – RGB color of the border (if any)
#               border_thickness (int)    – Thickness of the border in pixels
#               border_sides (list[str])  – List of sides ("top", "bottom", etc.) to show border
#   Output:     Button object with interactive drawing and hover/click support
#   Description: Reusable button class that supports hover states, optional icon/text, and borders
# -----------------------------------------------------------------------------------------------------------------

class Button:
    def __init__(self, text, pos, size, font, bg_color, text_color, hover_color,
                 icon=None, border_color=None, border_thickness=0, border_sides=None):
        self.text = text
        self.pos = pos
        self.size = size
        self.font = font
        self.bg_color = bg_color
        self.text_color = text_color
        self.hover_color = hover_color
        self.icon = icon
        self.border_color = border_color
        self.border_thickness = border_thickness
        self.border_sides = border_sides or []

        self.rect = pygame.Rect(pos, size)
        self.hovered = False

        # Render text surface (supporting optional "[left]" flag for alignment)
        if self.text:
            if isinstance(self.text, str) and self.text.startswith("[left]"):
                clean_text = self.text.replace("[left]", "", 1)
                self.text_surf = self.font.render(clean_text, True, self.text_color)
                self.text_rect = self.text_surf.get_rect(midleft=(self.rect.left + 10, self.rect.centery))
            else:
                self.text_surf = self.font.render(self.text, True, self.text_color)
                self.text_rect = self.text_surf.get_rect(center=self.rect.center)
        else:
            self.text_surf = None
            self.text_rect = None

        # Scale and center icon if provided
        if self.icon:
            self.icon = pygame.transform.smoothscale(self.icon, (min(size), min(size)))
            self.icon_rect = self.icon.get_rect(center=self.rect.center)
        else:
            self.icon_rect = None

    def draw(self, screen):
        # Draw background based on hover state
        color = self.hover_color if self.hovered else self.bg_color
        pygame.draw.rect(screen, color, self.rect)

        # Draw border on specified sides
        if self.border_color and self.border_thickness > 0:
            x, y, w, h = self.rect
            t = self.border_thickness
            if "top" in self.border_sides:
                pygame.draw.rect(screen, self.border_color, (x, y, w, t))
            if "bottom" in self.border_sides:
                pygame.draw.rect(screen, self.border_color, (x, y + h - t, w, t))
            if "left" in self.border_sides:
                pygame.draw.rect(screen, self.border_color, (x, y, t, h))
            if "right" in self.border_sides:
                pygame.draw.rect(screen, self.border_color, (x + w - t, y, t, h))

        # Draw text or icon
        if self.text_surf:
            screen.blit(self.text_surf, self.text_rect)
        elif self.icon and self.icon_rect:
            screen.blit(self.icon, self.icon_rect)

    def handle_event(self, event):
        # Update hover state on mouse move; detect click on button
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if self.rect.collidepoint(event.pos):
                return True
        return False

# -----------------------------------------------------------------------------------------------------------------
#   Function:   crop_transparent_border
#   Input:      image (pygame.Surface) – surface that might have transparent padding
#   Output:     Cropped surface with transparent padding removed
#   Description: Uses alpha channel to crop out fully transparent edges around image content
# -----------------------------------------------------------------------------------------------------------------
def crop_transparent_border(image: pygame.Surface) -> pygame.Surface:
    mask = pygame.mask.from_surface(image)
    rect = mask.get_bounding_rects()
    if rect:
        return image.subsurface(rect[0]).copy()
    return image

# -----------------------------------------------------------------------------------------------------------------
#   Function:   render_to_fit
#   Input:      text (str), font_name (str), size (int) - largest font size to use,
#               max_width (int), color (tuple), bold (bool)
#   Output:     Surface no wider than max_width
#   Description: Renders text, shrinking the font only as much as needed to fit
# -----------------------------------------------------------------------------------------------------------------
def render_to_fit(text, font_name, size, max_width, color, bold=False):
    surface = pygame.font.SysFont(font_name, size, bold=bold).render(text, True, color)
    if surface.get_width() > max_width:
        size = int(size * max_width / surface.get_width()) + 1  # close estimate; stepped down below
        while size > 1:
            surface = pygame.font.SysFont(font_name, size, bold=bold).render(text, True, color)
            if surface.get_width() <= max_width:
                break
            size -= 1
    return surface

# -----------------------------------------------------------------------------------------------------------------
#   Function:   draw_banner
#   Input:      screen (pygame.Surface), screen_width (int), banner_height (int),
#               banner_font (pygame.Font), banner_background_color (tuple),
#               banner_border_color (tuple), banner_border_thickness (int),
#               left_text (str), center_text (str), right_text (str),
#               right_button (Button)
#   Output:     None
#   Description: Draws a full-width banner at the top with optional aligned text and button
# -----------------------------------------------------------------------------------------------------------------
def draw_banner(screen, screen_width, banner_height, banner_font,
                banner_background_color, banner_border_color,
                banner_border_thickness=2,
                left_text="", center_text="", right_text="", right_button=None):

    WHITE = (255, 255, 255)

    pygame.draw.rect(screen, banner_background_color, (0, 0, screen_width, banner_height))
    pygame.draw.line(screen, banner_border_color, (0, banner_height), (screen_width, banner_height), banner_border_thickness)

    button_width = banner_height if right_button else 0

    # Render each text item
    left_surface = banner_font.render(left_text, True, WHITE)
    center_surface = banner_font.render(center_text, True, WHITE)
    right_surface = banner_font.render(right_text, True, WHITE)

    y_pos = (banner_height - center_surface.get_height()) // 2
    screen.blit(left_surface, (20, y_pos))
    screen.blit(center_surface, ((screen_width - center_surface.get_width()) // 2, y_pos))
    screen.blit(right_surface, (screen_width - right_surface.get_width() - button_width - 20, y_pos))

    # Draw right-aligned button if provided
    if right_button:
        right_button.rect.topleft = (screen_width - banner_height, 0)
        right_button.draw(screen)

# -----------------------------------------------------------------------------------------------------------------
#   Function:   draw_train_time
#   Input:      screen, screen_width, train_height, text_y_center, curr_train,
#               destination, minutes_to_arrival, bullet, bullets_dict, divider
#   Output:     None
#   Description: Draws one line of train info including destination, time, and bullet image
# -----------------------------------------------------------------------------------------------------------------
def draw_train_time(screen, screen_width, train_height, text_y_center,
                    curr_train, destination, minutes_to_arrival,
                    bullet, bullets_dict, divider):

    WHITE = (255, 255, 255) if curr_train == 1 else (200, 200, 200)

    train_screen_width = screen_width - divider

    # Calculate font sizes
    font_size_main = int(train_height * 0.25)
    font_size_minute = int(train_height * 0.19)
    font_train_time = pygame.font.SysFont(FONT, font_size_main, bold=True)
    font_minute = pygame.font.SysFont(FONT, font_size_minute, bold=True)

    # Format minutes
    minutes_to_arrival = f'  {minutes_to_arrival}' if len(str(minutes_to_arrival)) == 1 else minutes_to_arrival

    # Render main text surfaces
    train_surf = font_train_time.render(f"{curr_train}.", True, WHITE)
    minute_surf = font_train_time.render(f"{minutes_to_arrival}", True, WHITE)

    train_rect = train_surf.get_rect(midleft=(divider + int(train_screen_width * 0.03), text_y_center))
    if minutes_to_arrival == 'now':
        minute_rect = minute_surf.get_rect(center=(divider + int(train_screen_width * 0.88), text_y_center))
    else:
        minute_rect = minute_surf.get_rect(midright=(divider + int(train_screen_width * 0.865), text_y_center))

    # Shrink destination text to fit space
    dest_x = divider + int(train_screen_width * 0.19)
    # Always leave room for two digits, so the size doesn't change as the minutes count down
    two_digits_left = divider + int(train_screen_width * 0.865) - font_train_time.size("00")[0]
    available_width = min(minute_rect.left, two_digits_left) - dest_x - 10

    dest_surf = render_to_fit(destination, FONT, font_size_main, available_width, WHITE, bold=True)
    dest_rect = dest_surf.get_rect(midleft=(dest_x, text_y_center))

    # Draw all surfaces
    screen.blit(train_surf, train_rect)
    screen.blit(dest_surf, dest_rect)
    screen.blit(minute_surf, minute_rect)

    if minutes_to_arrival != 'now':
        label_surf = font_minute.render("min", True, WHITE)
        label_rect = label_surf.get_rect(midleft=(divider + int(train_screen_width * 0.87), 0))
        label_rect.bottom = minute_rect.bottom - 2
        screen.blit(label_surf, label_rect)

    # Draw bullet icon
    key = bullet_key(bullet, bullets_dict)
    if key:
        bullet_image = bullets_dict[key]
        is_diamond = len(key) > 1 and key.endswith("D")
        scale_factor = 1.05 if is_diamond else 0.9
        desired_height = scale_factor * train_surf.get_height()
        scale = desired_height / bullet_image.get_height()
        scaled_bullet = pygame.transform.smoothscale(bullet_image, (int(bullet_image.get_width() * scale), int(desired_height)))
        bullet_rect = scaled_bullet.get_rect(center=(train_rect.right + 25, train_rect.centery))
        screen.blit(scaled_bullet, bullet_rect)

# -----------------------------------------------------------------------------------------------------------------
#   Function:   draw_no_train_time
#   Description: Displays a fallback message when no arrival data is available
# -----------------------------------------------------------------------------------------------------------------
def draw_no_train_time(screen, screen_width, train_height, text_y_center, curr_train, divider,
                       message="No train info available"):
    WHITE = (255, 255, 255) if curr_train == 1 else (200, 200, 200)
    font_size_main = int(train_height * 0.25)
    font_train_time = pygame.font.SysFont(FONT, font_size_main, bold=True)
    train_screen_width = screen_width - divider

    train_surf = font_train_time.render(f"{curr_train}.  {message}", True, WHITE)
    train_rect = train_surf.get_rect(midleft=(divider + int(train_screen_width * 0.03), text_y_center))
    screen.blit(train_surf, train_rect)

# -----------------------------------------------------------------------------------------------------------------
#   Function:   add_transparent_border
#   Description: Pads a surface with a transparent border
# -----------------------------------------------------------------------------------------------------------------
def add_transparent_border(image, padding):
    width, height = image.get_size()
    new_width = width + 2 * padding
    new_height = height + 2 * padding

    new_image = pygame.Surface((new_width, new_height), pygame.SRCALPHA)
    new_image.fill((0, 0, 0, 0))
    new_image.blit(image, (padding, padding))
    return new_image

# -----------------------------------------------------------------------------------------------------------------
#   Function:   fill_gaps
#   Description: Fills see-through gaps inside a picture's outline (such as between a train's wheels),
#                leaving everything outside the outline transparent
# -----------------------------------------------------------------------------------------------------------------
def fill_gaps(image, color):
    filled = pygame.Surface(image.get_size(), pygame.SRCALPHA)
    mask = pygame.mask.from_surface(image)
    width, height = image.get_size()
    for y in range(height):
        solid = [x for x in range(width) if mask.get_at((x, y))]
        if solid:
            filled.fill(color, (solid[0], y, solid[-1] - solid[0] + 1, 1))
    filled.blit(image, (0, 0))
    return filled
