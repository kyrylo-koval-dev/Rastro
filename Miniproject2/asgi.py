"""
ASGI config for Miniproject2 project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/asgi/
"""

# Expose the asynchronous WSGI-compatible Django application for ASGI servers.
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Miniproject2.settings')

application = get_asgi_application()
