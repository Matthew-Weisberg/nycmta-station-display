class BaseScreen:
    def __init__(self, screen):
        self.screen = screen
        self.next_screen = None

    def handle_event(self, event):
        pass

    def set_config(self, config):
        """Receive the settings after every change."""
        self.config = config

    def set_data(self, trains, weather, alerts):
        """Receive the latest downloads; called every frame. Screens without live data ignore it."""
        pass

    def update(self):
        pass

    def render(self):
        pass
