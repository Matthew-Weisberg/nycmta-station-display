import re

import pygame

from gui.gui_utils import FONT
from routes import bullet_key, normalize_route


class AlertStrip:
    """One line of alerts, shown in turn. Alerts too long to fit scroll sideways."""

    PAUSE_TIME = 2.0     # seconds to hold still before and after scrolling

    TEXT_COLOR = (255, 255, 255)
    QUIET_COLOR = (170, 170, 170)

    def __init__(self, rect, frame_rate, bullets, icons, show_time, scroll_speed):
        """
        icons: dict with 'live', 'planned' and 'clear' images
        show_time: seconds to show an alert that fits
        scroll_speed: pixels per second for alerts that don't
        """
        self.show_time = show_time
        self.scroll_speed = scroll_speed
        self.rect = pygame.Rect(rect)
        self.frame_rate = frame_rate
        self.bullets = bullets
        self.font = pygame.font.SysFont(FONT, int(self.rect.height * 0.62))

        size = int(self.rect.height * 0.85)
        self.icons = {name: pygame.transform.smoothscale(icon, (size, size)) for name, icon in icons.items()}
        text_left = self.rect.left + size + 10
        self.text_rect = pygame.Rect(text_left, self.rect.top, self.rect.right - text_left, self.rect.height)

        self.alerts = ()  # anything set_alerts can't receive, so the first call always applies
        self.set_alerts(None)

    def set_alerts(self, alerts):
        """alerts: list from alerts_for(), or None when they couldn't be downloaded"""
        if alerts == self.alerts:
            return  # keep the current scroll position

        self.alerts = alerts
        self.index = 0
        self.frame = 0
        if alerts is None:
            self.items = [(None, self.font.render("Alerts unavailable", True, self.QUIET_COLOR))]
        elif not alerts:
            self.items = [('clear', self.font.render("No active alerts", True, self.QUIET_COLOR))]
        else:
            self.items = [('planned' if alert['planned'] else 'live', self._render_text(alert['text']))
                          for alert in alerts]

    def _overflow(self):
        return max(0, self.items[self.index][1].get_width() - self.text_rect.width)

    def update(self):
        self.frame += 1
        overflow = self._overflow()
        duration = 2 * self.PAUSE_TIME + overflow / self.scroll_speed if overflow else self.show_time
        if self.frame >= duration * self.frame_rate:
            self.frame = 0
            self.index = (self.index + 1) % len(self.items)

    def draw(self, screen):
        icon, text = self.items[self.index]
        if icon:
            screen.blit(self.icons[icon], self.icons[icon].get_rect(midleft=self.rect.midleft))

        scrolled = (self.frame / self.frame_rate - self.PAUSE_TIME) * self.scroll_speed
        offset = int(min(max(scrolled, 0), self._overflow()))
        area = pygame.Rect(offset, 0, self.text_rect.width, text.get_height())
        screen.blit(text, (self.text_rect.left, self.rect.centery - text.get_height() // 2), area)

    def _render_text(self, text):
        """Draw text with the MTA's [A]-style line codes replaced by bullet images."""
        pieces = []
        for part in re.split(r'(\[[^\]]*\])', text):
            if part.startswith('['):
                code = part[1:-1].strip()
                key = bullet_key(normalize_route(code.upper()), self.bullets)
                if key:
                    image = self.bullets[key]
                    height = int(self.rect.height * 0.75)
                    width = image.get_width() * height // image.get_height()
                    pieces.append(pygame.transform.smoothscale(image, (width, height)))
                    continue
                # "[shuttle bus icon]" -> "shuttle bus"
                part = code.removesuffix(' icon')
            if part:
                pieces.append(self.font.render(part, True, self.TEXT_COLOR))

        surface = pygame.Surface((sum(p.get_width() for p in pieces), self.rect.height), pygame.SRCALPHA)
        x = 0
        for piece in pieces:
            surface.blit(piece, (x, (self.rect.height - piece.get_height()) // 2))
            x += piece.get_width()
        return surface
