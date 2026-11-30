"""
Configuración de la app.

Todo sale de variables de entorno (archivo .env en el servidor), así el mismo
código corre en tu máquina, en tests y en producción sin tocar nada.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "si", "sí"}


class Config:
    # Clave para firmar/derivar hashes internos (IPs de intentos fallidos).
    # En producción es obligatoria: create_app() se niega a arrancar sin ella.
    SECRET_KEY: str = os.getenv("SECRET_KEY", "")

    # Carpeta de datos (base SQLite). Fuera del código, con permisos solo para el usuario del servicio.
    DATA_DIR: Path = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))

    # Si mañana pasás a PostgreSQL, solo cambiás esta URL (ej: postgresql+psycopg://...).
    SQLALCHEMY_DATABASE_URI: str = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'agenda.sqlite'}")
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    TIMEZONE: str = os.getenv("TZ_AGENDA", "America/Argentina/Buenos_Aires")

    # Sesión: cuánto tiempo queda abierta la agenda en el celular sin volver a usar el link.
    SESSION_DAYS: int = int(os.getenv("SESSION_DAYS", "180"))
    # Cookie solo por HTTPS. En desarrollo local (http) se desactiva con COOKIE_SECURE=false.
    COOKIE_SECURE: bool = _bool("COOKIE_SECURE", True)

    # Fuerza bruta sobre el link: N intentos fallidos por IP dentro de la ventana -> 429.
    MAX_FAILED_ATTEMPTS: int = int(os.getenv("MAX_FAILED_ATTEMPTS", "10"))
    FAILED_WINDOW_SECONDS: int = int(os.getenv("FAILED_WINDOW_SECONDS", "900"))

    # Límite de tamaño de cualquier request (protege la importación de respaldos).
    MAX_CONTENT_LENGTH: int = 2 * 1024 * 1024

    # Cantidad de proxies delante de la app (Nginx = 1). Necesario para ver la IP real del cliente.
    PROXY_COUNT: int = int(os.getenv("PROXY_COUNT", "1"))

    TESTING: bool = False


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key-solo-para-tests-0123456789"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    COOKIE_SECURE = False
    PROXY_COUNT = 0
