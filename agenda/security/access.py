"""
Acceso sin usuario ni contraseña: "link secreto" (capability URL).

Cómo funciona:
1. Se genera un token aleatorio de 256 bits. En la base solo queda su SHA-256.
2. La usuaria abre https://agenda.../?k=TOKEN. Si coincide, se crea una sesión de servidor,
   se le deja una cookie HttpOnly + Secure, y se redirige a "/" para sacar el token
   de la barra de direcciones (no queda en capturas ni en el historial).
3. Cada request a la API exige la cookie de sesión. Cada request que modifica datos
   exige además el token CSRF de esa sesión en un header y que el Origin sea el propio.
4. "Generar link nuevo" rota el token y cierra TODAS las sesiones: si el link se filtró,
   queda inservible al instante.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Callable
from urllib.parse import urlsplit

from flask import Response, current_app, g, jsonify, request
from sqlalchemy import delete

from ..extensions import db
from ..models import Ajuste, Sesion, utcnow

TOKEN_KEY = "token_hash"
_HEX64 = frozenset("0123456789abcdef")


def _sha256(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


def _es_hex64(valor: str | None) -> bool:
    return bool(valor) and len(valor) == 64 and set(valor) <= _HEX64


def cookie_name() -> str:
    # El prefijo __Host- obliga al navegador a: Secure, Path=/, sin Domain. Imposible de pisar desde un subdominio.
    return "__Host-agenda" if current_app.config["COOKIE_SECURE"] else "agenda_sid"


def _aware(dt: datetime) -> datetime:
    """SQLite devuelve datetimes sin zona; los normalizamos a UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- link secreto

def rotar_token() -> str:
    """Crea un link nuevo, invalida el anterior y cierra todas las sesiones. Devuelve el token en claro (única vez)."""
    token = secrets.token_hex(32)
    db.session.merge(Ajuste(clave=TOKEN_KEY, valor=_sha256(token)))
    db.session.execute(delete(Sesion))
    db.session.commit()
    return token


def token_valido(token: str | None) -> bool:
    if not _es_hex64(token):
        return False
    guardado = db.session.get(Ajuste, TOKEN_KEY)
    # compare_digest: comparación en tiempo constante (no filtra info por timing).
    return bool(guardado) and hmac.compare_digest(guardado.valor, _sha256(token))


# ---------------------------------------------------------------- sesiones

def _set_cookie(resp: Response, sid: str, vence: datetime) -> None:
    resp.set_cookie(
        cookie_name(), sid, expires=vence, path="/",
        secure=current_app.config["COOKIE_SECURE"], httponly=True,
        samesite="Lax",  # Lax (no Strict) para que funcione al abrir el link desde WhatsApp
    )


def crear_sesion(resp: Response) -> Sesion:
    sid = secrets.token_hex(32)
    vence = utcnow() + timedelta(days=current_app.config["SESSION_DAYS"])
    sesion = Sesion(id_hash=_sha256(sid), csrf=secrets.token_hex(32), vence=vence,
                    user_agent=(request.user_agent.string or "")[:200])
    db.session.add(sesion)
    db.session.commit()
    _set_cookie(resp, sid, vence)
    return sesion


def sesion_actual() -> Sesion | None:
    """Devuelve la sesión válida del request (o None). La cachea en g."""
    if "sesion" in g:
        return g.sesion
    sid = request.cookies.get(cookie_name())
    sesion = None
    if _es_hex64(sid):
        sesion = db.session.get(Sesion, _sha256(sid))
        if sesion and _aware(sesion.vence) <= utcnow():
            db.session.delete(sesion)
            db.session.commit()
            sesion = None
    g.sesion, g.sid = sesion, sid
    return sesion


def renovar_si_hace_falta(resp: Response) -> None:
    """Vencimiento deslizante: si la usa seguido, la sesión no se le vence nunca."""
    sesion, sid = g.get("sesion"), g.get("sid")
    if not sesion or not sid:
        return
    dias = current_app.config["SESSION_DAYS"]
    if _aware(sesion.vence) - utcnow() < timedelta(days=dias - 7):
        sesion.vence = utcnow() + timedelta(days=dias)
        db.session.commit()
        _set_cookie(resp, sid, sesion.vence)


def limpiar_sesiones_vencidas() -> int:
    r = db.session.execute(delete(Sesion).where(Sesion.vence < utcnow()))
    db.session.commit()
    return r.rowcount or 0


# ---------------------------------------------------------------- protección de la API

def _origen_propio() -> bool:
    origin = request.headers.get("Origin")
    if not origin:  # algunos navegadores no lo mandan en same-origin; el CSRF token igual protege
        return True
    o = urlsplit(origin)
    return f"{o.scheme}://{o.netloc}" == request.host_url.rstrip("/")


def requiere_sesion(fn: Callable) -> Callable:
    """Decorador para endpoints de la API: sesión obligatoria y CSRF en métodos que escriben."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        sesion = sesion_actual()
        if not sesion:
            return jsonify(error="Sesión vencida. Abrí de nuevo tu link."), 401
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            enviado = request.headers.get("X-CSRF-Token", "")
            if not _origen_propio() or not hmac.compare_digest(sesion.csrf, enviado):
                return jsonify(error="Solicitud rechazada. Recargá la página."), 403
        return fn(*args, **kwargs)
    return wrapper

