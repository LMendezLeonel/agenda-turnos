"""Páginas HTML: la entrada con el link secreto y la app."""
from __future__ import annotations

from flask import Blueprint, make_response, redirect, render_template, request, url_for

from ..security import access
from ..security.ratelimit import demasiados_intentos, registrar_intento_fallido

bp = Blueprint("web", __name__)


def _no_valido(status: int = 404):
    # 404 y no 403: a quien no tiene el link no le confirmamos ni que existe una app acá.
    titulo, texto = (
        ("Demasiados intentos", "Esperá 15 minutos y volvé a abrir el link.") if status == 429 else
        ("Link no válido", "Este link no funciona o ya fue reemplazado. Pedí el link nuevo a quien te lo pasó.")
    )
    return render_template("mensaje.html", titulo=titulo, texto=texto), status


@bp.get("/")
def inicio():
    # 1) Entrada con el link secreto: crea la sesión y limpia el token de la URL.
    if "k" in request.args:
        if demasiados_intentos():
            return _no_valido(429)
        if not access.token_valido(request.args.get("k")):
            registrar_intento_fallido()
            return _no_valido()
        resp = make_response(redirect(url_for("web.inicio"), code=303))
        access.crear_sesion(resp)
        return resp

    # 2) Sin sesión no se muestra nada de la app.
    if not access.sesion_actual():
        return _no_valido()
    resp = make_response(render_template("app.html"))
    access.renovar_si_hace_falta(resp)
    return resp
