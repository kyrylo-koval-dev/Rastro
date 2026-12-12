from django.apps import AppConfig


class ShopappConfig(AppConfig):
    # Application configuration for Django's app registry.
    name = 'ShopApp'

    def ready(self):
        # Register profile signals after Django finishes loading the application.
        from . import signals
