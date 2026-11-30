"""
Freno a la fuerza bruta sobre el link secreto.

Se guarda en la base (no en memoria) para que funcione igual con varios
workers de Gunicorn. La IP se guarda como HMAC, no en claro.
Nginx suma otra capa de rate limit general (ver deploy/nginx.conf).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from datetime import timedelta

from flask import current_app, request
from sqlalchemy import delete, func, select

from ..extensions import db
from ..models import Intento, utcnow


def _ip_hash() -> str:
    ip = request.remote_addr or "0.0.0.0"
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, ip.encode(), hashlib.sha256).hexdigest()


def demasiados_intentos() -> bool:
    ventana = utcnow() - timedelta(seconds=current_app.config["FAILED_WINDOW_SECONDS"])
    db.session.execute(delete(Intento).where(Intento.ts < ventana))
    cantidad = db.session.scalar(select(func.count()).select_from(Intento).where(Intento.ip_hash == _ip_hash()))
    db.session.commit()
    return (cantidad or 0) >= current_app.config["MAX_FAILED_ATTEMPTS"]


def registrar_intento_fallido() -> None:
    db.session.add(Intento(ip_hash=_ip_hash()))
    db.session.commit()
    if not current_app.testing:
        time.sleep(0.2 + secrets.randbelow(300) / 1000)  # demora aleatoria: encarece probar links
