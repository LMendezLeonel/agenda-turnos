"""
API JSON (REST). Todas las rutas exigen sesión; las que escriben, además CSRF.

GET    /api/estado?mes=AAAA-MM        ajustes + turnos y días cerrados del mes + token CSRF
PUT    /api/turnos/<fecha>/<hora>     crea o actualiza un turno
DELETE /api/turnos/<fecha>/<hora>     libera el horario
PUT    /api/dias/<fecha>              {"cerrado": true|false}
PATCH  /api/ajustes                   cambia solo los campos enviados
DELETE /api/meses/<AAAA-MM>           vacía un mes completo
GET    /api/respaldo                  descarga todo como JSON
POST   /api/respaldo                  restaura desde un JSON
POST   /api/link                      genera un link nuevo y cierra las demás sesiones
"""
from __future__ import annotations

from datetime import date

from flask import Blueprint, abort, g, jsonify, make_response, request, url_for
from pydantic import BaseModel, ValidationError

from ..schemas import AjustesIn, DiaIn, RespaldoIn, TurnoIn, validar_hora, validar_mes
from ..security import access
from ..services import ajustes, turnos

bp = Blueprint("api", __name__, url_prefix="/api")


# ---------------------------------------------------------------- helpers

def _fecha(valor: str) -> date:
    try:
        return date.fromisoformat(valor)
    except ValueError:
        abort(422, description="Fecha inválida, usá AAAA-MM-DD")


def _hora(valor: str) -> str:
    try:
        return validar_hora(valor)
    except ValueError as e:
        abort(422, description=str(e))


def _mes(valor: str) -> str:
    try:
        return validar_mes(valor)
    except ValueError as e:
        abort(422, description=str(e))


def _body(schema: type[BaseModel]) -> BaseModel:
    """Parsea y valida el JSON del request contra un schema. Errores -> 422."""
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        abort(415 if not request.is_json else 400, description="Se esperaba un JSON")
    return schema.model_validate(datos)


@bp.errorhandler(ValidationError)
def _validacion(e: ValidationError):
    primero = e.errors()[0]
    campo = ".".join(str(x) for x in primero.get("loc", ()))
    return jsonify(error=f"Dato inválido en '{campo}': {primero.get('msg')}"), 422


@bp.after_request
def _renovar(resp):
    access.renovar_si_hace_falta(resp)
    return resp


# ---------------------------------------------------------------- endpoints

@bp.get("/estado")
@access.requiere_sesion
def estado():
    cfg = ajustes.obtener()
    mes = _mes(request.args.get("mes", cfg["mes"]))
    return jsonify(cfg=cfg, csrf=g.sesion.csrf, **turnos.estado_mes(mes))


@bp.put("/turnos/<fecha>/<hora>")
@access.requiere_sesion
def guardar_turno(fecha: str, hora: str):
    turno = turnos.guardar(_fecha(fecha), _hora(hora), _body(TurnoIn))
    return jsonify(turno=turno.to_dict())


@bp.delete("/turnos/<fecha>/<hora>")
@access.requiere_sesion
def borrar_turno(fecha: str, hora: str):
    turnos.borrar(_fecha(fecha), _hora(hora))
    return "", 204


@bp.put("/dias/<fecha>")
@access.requiere_sesion
def marcar_dia(fecha: str):
    turnos.marcar_dia(_fecha(fecha), _body(DiaIn).cerrado)
    return "", 204


@bp.patch("/ajustes")
@access.requiere_sesion
def guardar_ajustes():
    return jsonify(cfg=ajustes.actualizar(_body(AjustesIn)))


@bp.delete("/meses/<mes>")
@access.requiere_sesion
def vaciar_mes(mes: str):
    turnos.vaciar_mes(_mes(mes))
    return "", 204


@bp.get("/respaldo")
@access.requiere_sesion
def descargar_respaldo():
    resp = jsonify(turnos.exportar())
    nombre = f"agenda-respaldo-{date.today().isoformat()}.json"
    resp.headers["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return resp


@bp.post("/respaldo")
@access.requiere_sesion
def restaurar_respaldo():
    cantidad = turnos.importar(_body(RespaldoIn))
    return jsonify(ok=True, turnos=cantidad)


@bp.post("/link")
@access.requiere_sesion
def nuevo_link():
    token = access.rotar_token()           # invalida el link viejo y TODAS las sesiones...
    resp = make_response()
    sesion = access.crear_sesion(resp)     # ...y deja abierta solo la de este celular
    g.sesion, g.sid = None, None           # evita que _renovar toque la sesión borrada
    resp.set_data(jsonify(link=url_for("web.inicio", k=token, _external=True), csrf=sesion.csrf).get_data())
    resp.mimetype = "application/json"
    return resp
