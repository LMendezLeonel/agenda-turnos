"""
Agenda de Turnos — factory de la aplicación Flask.

Estructura:
    config.py       configuración por variables de entorno
    extensions.py   SQLAlchemy
    models.py       tablas
    schemas.py      validación de entrada (Pydantic)
    services/       lógica de negocio
    routes/         web (HTML) y api (JSON)
    security/       acceso por link, sesiones, CSRF, cabeceras, rate limit
    cli.py          comandos de administración (flask --app wsgi ...)
"""
from __future__ import annotations

import logging

from flask import Flask, jsonify, request
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Config
from .extensions import db


def create_app(config: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config)
    _validar_config(app)

    # Detrás de Nginx: confiar en X-Forwarded-For/Proto/Host de UN proxy (el nuestro) y nada más.
    if app.config["PROXY_COUNT"]:
        n = app.config["PROXY_COUNT"]
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)

    app.config["DATA_DIR"].mkdir(parents=True, exist_ok=True, mode=0o700)
    db.init_app(app)

    from .routes import api, web
    from .security import headers
    from . import cli

    app.register_blueprint(web.bp)
    app.register_blueprint(api.bp)
    headers.init_app(app)
    cli.init_app(app)
    _registrar_errores(app)
    _configurar_logs(app)

    with app.app_context():
        db.create_all()  # crea las tablas que falten (idempotente)

    return app


def _validar_config(app: Flask) -> None:
    if not app.testing and len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("Falta SECRET_KEY (mínimo 32 caracteres) en el .env")


@event.listens_for(Engine, "connect")
def _sqlite_pragmas(dbapi_conn, _record) -> None:
    """Ajustes de SQLite: WAL permite leer mientras se escribe; busy_timeout evita 'database is locked'."""
    if type(dbapi_conn).__module__.startswith("sqlite3"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


def _registrar_errores(app: Flask) -> None:
    @app.errorhandler(HTTPException)
    def _http(e: HTTPException):
        # En la API siempre JSON; en las páginas, el HTML por defecto de Flask.
        if request.path.startswith("/api/"):
            return jsonify(error=e.description), e.code
        return e

    @app.errorhandler(Exception)
    def _inesperado(e: Exception):
        # Nunca mostramos el stack trace al cliente: queda en el log del servidor.
        app.logger.exception("Error no controlado en %s %s", request.method, request.path)
        db.session.rollback()
        if request.path.startswith("/api/"):
            return jsonify(error="Error del servidor"), 500
        return "Error del servidor", 500


def _configurar_logs(app: Flask) -> None:
    # Gunicorn manda stdout/stderr a journald: `journalctl -u agenda -f` para verlos.
    if not app.debug and not app.testing:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
