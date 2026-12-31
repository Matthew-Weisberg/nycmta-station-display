import argparse
import logging

import pygame

from data_service import DataService
from gui.screen_manager import ScreenManager
from utils import load_config, update_config

WIDTH, HEIGHT = 800, 480
FRAME_RATE = 60


class FramePacer:
    """
    Animations move a fixed amount per update. When drawing can't keep up, this asks for extra
    updates between draws, so they skip frames rather than play in slow motion.
    """
    MOST = 6  # updates per draw, so a long pause doesn't make everything jump ahead

    def __init__(self, frame_rate):
        self.frame_time = 1000 / frame_rate
        self.behind = 0  # in updates

    def updates(self, elapsed):
        """How many updates to do, given the milliseconds since the last draw."""
        self.behind = min(max(self.behind + elapsed / self.frame_time - 1, 0), self.MOST - 1)
        extra = int(self.behind)
        self.behind -= extra
        return 1 + extra


def open_screen(fullscreen):
    if not fullscreen:
        return pygame.display.set_mode((WIDTH, HEIGHT))
    # SCALED enlarges the picture on bigger screens, and converts touches to match
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN | pygame.SCALED)
    pygame.mouse.set_visible(False)
    return screen


def main():
    parser = argparse.ArgumentParser(description="NYC subway arrivals and weather display")
    parser.add_argument("--fullscreen", action="store_true", help="fill the screen; press Escape to quit")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    config = load_config()
    data = DataService(config)
    data.start()

    pygame.init()
    screen = open_screen(args.fullscreen)
    pygame.display.set_caption("MTA + Weather Display")
    clock = pygame.time.Clock()

    pacer = FramePacer(FRAME_RATE)
    elapsed = 0

    manager = ScreenManager(screen, FRAME_RATE, config)
    running = True

    def apply(result):
        """Carry out a settings change asked for by a screen, if there is one."""
        nonlocal config
        if result:
            config = update_config(result[1])
            data.set_config(config)

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (
                    args.fullscreen and event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                running = False
                continue

            apply(manager.handle_event(event))

        for _ in range(pacer.updates(elapsed)):
            result = manager.update(config, data.trains(), data.weather(), data.alerts())
            if result:
                apply(result)
                break  # draw this moment, when MetroCards hide the change
        manager.render()
        pygame.display.flip()
        elapsed = clock.tick(FRAME_RATE)

    data.stop()
    pygame.quit()


if __name__ == "__main__":
    main()
