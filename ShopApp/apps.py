
from django.apps import AppConfig


class ShopappConfig(AppConfig):
    """
    Configuration for the ShopApp application.
    """

    name = 'ShopApp'

    def ready(self):
        """
        Load signals when Django starts the application.
        """

        from . import signals
