"""Visual effects drawn on top of the current screen."""
import math
import os
import random

import pygame

PIXEL = 3  # screen pixels per "pixel" of artwork, to match the train

CARD_PATH = os.path.join(os.path.dirname(__file__), "../../../assets/images/metrocard.png")


class PressBurst:
    """A quick ring of pixels flying out from where a button was pressed."""
    DURATION = 0.3  # seconds
    RADIUS = 48
    COLORS = ((255, 255, 255), (252, 190, 20))

    def __init__(self, pos, frame_rate):
        self.pos = pos
        self.frames = int(self.DURATION * frame_rate)
        self.frame = 0

    @property
    def done(self):
        return self.frame >= self.frames

    def update(self):
        self.frame += 1

    def draw(self, screen):
        progress = self.frame / self.frames
        distance = self.RADIUS * (1 - (1 - progress) ** 2)  # fast at first, then slowing
        size = PIXEL * max(1, round(3 * (1 - progress)))
        for i in range(12):
            angle = i * math.tau / 12
            reach = distance * (1 if i % 2 else 0.65)
            # Snap to the pixel grid so it looks like the rest of the artwork
            x, y = (PIXEL * round((center + reach * direction) / PIXEL)
                    for center, direction in zip(self.pos, (math.cos(angle), math.sin(angle))))
            screen.fill(self.COLORS[i % 2], (x - size // 2, y - size // 2, size, size))


class MetroCardRain:
    """
    MetroCards falling down one area of the screen. For one frame, when `covering` is true, they
    hide all of it, which is the moment to switch what's underneath.
    """
    COVER_TIME = 0.75           # seconds until the area is hidden
    SPEEDS = (900, 1500)        # pixels per second
    SPACING = (92, 52)          # close enough together to leave no gaps when covering
    JITTER = 8
    ANGLES = (-12, -6, 0, 6, 12)
    KEY = (255, 0, 255)         # stands for transparent; quicker to draw than real transparency

    def __init__(self, area, frame_rate, rng=random):
        self.area = pygame.Rect(area)
        self.frame_rate = frame_rate
        self.cover_frame = int(self.COVER_TIME * frame_rate)
        self.frame = 0

        cards = self._load_cards()
        across, down = self.SPACING
        # Each card: image, x, y at the covering moment, speed
        self.cards = [(rng.choice(cards),
                       x + rng.randint(-self.JITTER, self.JITTER),
                       y + rng.randint(-self.JITTER, self.JITTER),
                       rng.uniform(*self.SPEEDS))
                      for x in range(self.area.left, self.area.right + across, across)
                      for y in range(self.area.top, self.area.bottom + down, down)]
        rng.shuffle(self.cards)

    def _load_cards(self):
        card = pygame.image.load(CARD_PATH).convert_alpha()
        images = []
        for angle in self.ANGLES:
            # Turn it while small, then enlarge, so the pixels stay chunky
            turned = pygame.transform.rotate(card, angle)
            turned = pygame.transform.scale(turned, [side * PIXEL for side in turned.get_size()])
            image = pygame.Surface(turned.get_size()).convert()
            image.fill(self.KEY)
            image.blit(turned, (0, 0))
            image.set_colorkey(self.KEY, pygame.RLEACCEL)
            images.append(image)
        return images

    @property
    def covering(self):
        return self.frame == self.cover_frame

    @property
    def done(self):
        return self.frame > self.cover_frame and all(top >= self.area.bottom for _, _, top in self._positions())

    def update(self):
        self.frame += 1

    def _positions(self):
        seconds = (self.frame - self.cover_frame) / self.frame_rate
        for image, x, y, speed in self.cards:
            yield image, x - image.get_width() // 2, int(y + speed * seconds) - image.get_height() // 2

    def draw(self, screen):
        screen.set_clip(self.area)
        for image, left, top in self._positions():
            if self.area.top - image.get_height() < top < self.area.bottom:
                screen.blit(image, (left, top))
        screen.set_clip(None)
