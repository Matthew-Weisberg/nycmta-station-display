"""One direction's trains: a header, the next train, a second row scrolling through the rest, and the
train that crosses to bring in changes."""
import pygame

from gui.gui_utils import draw_no_train_time, draw_train_time
from utils import get_train_text, upcoming_trains


class RowScroller:
    """
    Decides which train the second row shows: 2, 3, ... to the last, then straight back to 2.
    `previous` is the train sliding out while `position` slides in, or None between slides.
    """
    SLIDE_TIME = 0.7  # seconds

    def __init__(self, frame_rate, show_time):
        self.show_frames = int(show_time * frame_rate)
        self.slide_frames = int(self.SLIDE_TIME * frame_rate)
        self.reset()

    def reset(self):
        self.position = 2
        self.direction = 1  # 1: rows slide up, to a later train; -1: down, back to train 2
        self.previous = None
        self.frame = 0

    def update(self, last):
        """last: number of the last train to show"""
        self.frame += 1
        if self.previous is not None:
            if self.frame >= self.slide_frames:
                self.previous = None
                self.frame = 0
            return

        last = max(2, last)
        self.position = min(self.position, last)
        if last > 2 and self.frame >= self.show_frames:
            self.previous = self.position
            self.direction = 1 if self.position < last else -1
            self.position = self.position + 1 if self.position < last else 2
            self.frame = 0

    @property
    def progress(self):
        """How far through the slide, from 0 to 1, easing in and out."""
        t = self.frame / self.slide_frames
        return t * t * (3 - 2 * t)


class TrainSection:
    """
    A train crosses, changing the text while it's hidden, when a different train becomes number 1 or
    when asked to by set_trains(). Otherwise times just update in place.
    """
    # Heights as fractions of the section
    HEADER_Y, FIRST_Y, SECOND_Y = 0.10, 0.40, 0.80
    WINDOW = 0.54       # what the second row scrolls through
    FADE = 0.15         # of that, how much is faded at the top and at the bottom
    SLIDE = 0.44        # distance between rows while sliding

    def __init__(self, rect, frame_rate, bullets, trains_shown, show_time, margin,
                 train_image, heading, crossing_time):
        """heading: 1 if the train crosses to the right, -1 if to the left"""
        self.rect = pygame.Rect(rect)
        self.bullets = bullets
        self.trains_shown = trains_shown
        self.margin = margin
        self.scroller = RowScroller(frame_rate, show_time)
        self.rows = {}  # position -> (train details, drawn row)

        # What's on screen, and what the next train to cross will bring in. None while loading.
        self.trains = self.latest = None
        self.header = self.latest_header = None

        # How far the crossing train has gone in pixels, or None when there isn't one
        self.crossing = None
        self.covered = False      # whether it has already brought in the changes
        self.run_again = False
        self.train_image = train_image
        self.heading = heading
        self.whole_way = self.rect.width + train_image.get_width()
        self.speed = (self.rect.width + 2 * train_image.get_width()) // (crossing_time * frame_rate)

        height = self.rect.height
        self.window = pygame.Surface((self.rect.width, int(height * self.WINDOW)), pygame.SRCALPHA)
        self.mask = self._fade_mask(self.window.get_size(), int(height * self.FADE))

    def set_trains(self, trains, header, run_train=False, at_once=False):
        """
        trains: this direction's trains in arrival order, or None while loading
        run_train: bring them in with a train, even if number 1 is the same
        at_once: swap them in with no train
        """
        self.latest = trains
        self.latest_header = header
        if at_once:
            self.crossing = None
            self._show_latest()
        elif run_train:
            self._run_train()

    def _run_train(self):
        if self.crossing is None:
            self.crossing = 0
            self.covered = self.run_again = False
        elif self.covered:
            self.run_again = True  # too late for this train

    def _show_latest(self):
        self.trains = None if self.latest is None else upcoming_trains(self.latest)
        self.header = self.latest_header
        self.scroller.reset()

    @staticmethod
    def _first_trip(trains):
        return (trains[0]['trip_id'], trains[0]['station_id']) if trains else None

    def text(self, position):
        if self.trains is None or position > len(self.trains):
            return None
        return get_train_text(self.trains[position - 1], position)

    def update(self):
        if self.crossing is not None:
            self._move_train()
            return

        if self.latest is not None:
            upcoming = upcoming_trains(self.latest)
            if self._first_trip(upcoming) != self._first_trip(self.trains):
                self._run_train()  # until it covers them, the old trains stay up
                return
            self.trains = upcoming
        self.scroller.update(min(self.trains_shown, len(self.trains or ())))

    def _move_train(self):
        self.crossing += self.speed
        # Change the text once the middle of the train reaches the middle of the section
        if not self.covered and self.crossing >= self.whole_way / 2:
            self.covered = True
            self._show_latest()
        if self.crossing >= self.whole_way:
            self.crossing = None
            if self.run_again:
                self._run_train()

    def draw(self, screen):
        left, top, width, height = self.rect

        header_rect = self.header.get_rect(midleft=(left + self.margin, top + int(height * self.HEADER_Y)))
        screen.blit(self.header, header_rect)
        pygame.draw.line(screen, (70, 70, 70), (header_rect.right + 10, header_rect.centery),
                         (self.rect.right - self.margin, header_rect.centery))

        first = self._row(1)
        screen.blit(first, first.get_rect(midleft=(left, top + int(height * self.FIRST_Y))))

        # The window stays still and is see-through at its edges, so a row sliding through it
        # fades bit by bit from whichever side reaches the edge first
        self.window.fill((0, 0, 0, 0))
        scroller = self.scroller
        if scroller.previous is None:
            self._draw_in_window(scroller.position, 0)
        else:
            distance = height * self.SLIDE
            travelled = distance * scroller.progress
            self._draw_in_window(scroller.previous, -scroller.direction * travelled)
            self._draw_in_window(scroller.position, scroller.direction * (distance - travelled))
            self.window.blit(self.mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        screen.blit(self.window, self.window.get_rect(midleft=(left, top + int(height * self.SECOND_Y))))

        if self.crossing is not None:
            screen.blit(self.train_image, (self.train_x(), top))

    def train_x(self):
        if self.heading > 0:
            return self.rect.left - self.train_image.get_width() + self.crossing
        return self.rect.right - self.crossing

    def _draw_in_window(self, position, offset):
        row = self._row(position)
        self.window.blit(row, (0, (self.window.get_height() - row.get_height()) // 2 + round(offset)))

    def _row(self, position):
        """A drawn row, kept until something in it changes."""
        train = self.text(position)
        details = train or ("Loading..." if self.trains is None else "No train info available")
        if self.rows.get(position, (None,))[0] != details:
            height = self.rect.height
            row = pygame.Surface((self.rect.width, int(height * 0.36)), pygame.SRCALPHA)
            place = dict(screen=row, screen_width=self.rect.width, train_height=height,
                         text_y_center=row.get_height() // 2, curr_train=position, divider=0)
            if train:
                draw_train_time(**place, destination=train['destination'], minutes_to_arrival=train['minutes'],
                                bullet=train['bullet'], bullets_dict=self.bullets)
            else:
                draw_no_train_time(**place, message=details)
            self.rows[position] = (details, row)
        return self.rows[position][1]

    @staticmethod
    def _fade_mask(size, fade):
        width, height = size
        mask = pygame.Surface(size, pygame.SRCALPHA)
        for y in range(height):
            edge = min(y, height - 1 - y)
            mask.fill((255, 255, 255, min(255, 255 * edge // fade)), (0, y, width, 1))
        return mask
