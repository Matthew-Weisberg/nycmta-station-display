import logging

import pygame

from data_service import DataService
from gui.screen_manager import ScreenManager
from utils import load_config, update_config

WIDTH, HEIGHT = 800, 480
FRAME_RATE = 60


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    config = load_config()
    data = DataService(config)
    data.start()

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("MTA + Weather Display")
    clock = pygame.time.Clock()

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
            if event.type == pygame.QUIT:
                running = False
                continue

            apply(manager.handle_event(event))

        apply(manager.update(config, data.trains(), data.weather(), data.alerts()))
        manager.render()
        pygame.display.flip()
        clock.tick(FRAME_RATE)

    data.stop()
    pygame.quit()


if __name__ == "__main__":
    main()
