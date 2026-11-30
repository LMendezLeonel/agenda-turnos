"""Punto de entrada para Gunicorn (`gunicorn wsgi:app`) y para `flask --app wsgi ...`."""
from dotenv import load_dotenv

load_dotenv()  # lee el .env antes de construir la config

from agenda import create_app  # noqa: E402

app = create_app()
