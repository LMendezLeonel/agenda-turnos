"""
Lógica de negocio de los turnos.

Las rutas solo traducen HTTP <-> Python; todo lo que "sabe" de turnos está acá.
Eso permite testearlo sin servidor y reutilizarlo (ej. un bot de WhatsApp a futuro).
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, timezone

from sqlalchemy import delete, select

from ..extensions import db
from ..models import DiaCerrado, Turno
from ..schemas import AjustesIn, RespaldoIn, TurnoIn
from . import ajustes


def rango_mes(mes: str) -> tuple[date, date]:
    """'2026-12' -> (2026-12-01, 2026-12-31)."""
    y, m = map(int, mes.split("-"))
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def estado_mes(mes: str) -> dict:
    desde, hasta = rango_mes(mes)
    turnos = db.session.scalars(
        select(Turno).where(Turno.fecha.between(desde, hasta)).order_by(Turno.fecha, Turno.hora)
    ).all()
    cerrados = db.session.scalars(select(DiaCerrado.fecha).where(DiaCerrado.fecha.between(desde, hasta))).all()
    return {
        "mes": mes,
        "turnos": [t.to_dict() for t in turnos],
        "cerrados": [f.isoformat() for f in cerrados],
    }


def guardar(fecha: date, hora: str, datos: TurnoIn) -> Turno:
    """Crea o actualiza (upsert) el turno de esa fecha y hora."""
    turno = db.session.scalar(select(Turno).where(Turno.fecha == fecha, Turno.hora == hora))
    if turno is None:
        turno = Turno(fecha=fecha, hora=hora)
        db.session.add(turno)
    turno.nombre, turno.celular, turno.servicio = datos.nom, datos.cel, datos.serv
    turno.precio, turno.sena_monto = datos.pre, datos.senaM
    # Si cargó un monto de seña, la seña está hecha aunque no haya tildado la casilla.
    turno.sena = datos.sena or datos.senaM > 0
    turno.pago, turno.notas = datos.pago, datos.notas
    db.session.commit()
    return turno


def borrar(fecha: date, hora: str) -> bool:
    r = db.session.execute(delete(Turno).where(Turno.fecha == fecha, Turno.hora == hora))
    db.session.commit()
    return bool(r.rowcount)


def marcar_dia(fecha: date, cerrado: bool) -> None:
    existe = db.session.get(DiaCerrado, fecha)
    if cerrado and not existe:
        db.session.add(DiaCerrado(fecha=fecha))
    elif not cerrado and existe:
        db.session.delete(existe)
    db.session.commit()


def vaciar_mes(mes: str) -> None:
    desde, hasta = rango_mes(mes)
    db.session.execute(delete(Turno).where(Turno.fecha.between(desde, hasta)))
    db.session.execute(delete(DiaCerrado).where(DiaCerrado.fecha.between(desde, hasta)))
    db.session.commit()


def exportar() -> dict:
    turnos = db.session.scalars(select(Turno).order_by(Turno.fecha, Turno.hora)).all()
    cerrados = db.session.scalars(select(DiaCerrado.fecha).order_by(DiaCerrado.fecha)).all()
    return {
        "app": "agenda-turnos", "version": 1,
        "exportado": datetime.now(timezone.utc).isoformat(),
        "cfg": ajustes.obtener(),
        "turnos": [t.to_dict() for t in turnos],
        "cerrados": [f.isoformat() for f in cerrados],
    }


def importar(respaldo: RespaldoIn) -> int:
    """Reemplaza todos los turnos por los del respaldo, en una sola transacción (todo o nada)."""
    try:
        db.session.execute(delete(Turno))
        db.session.execute(delete(DiaCerrado))
        for t in respaldo.turnos:
            datos = TurnoIn.model_validate(t.model_dump(exclude={"fecha", "hora"}))
            db.session.add(Turno(
                fecha=t.fecha, hora=t.hora, nombre=datos.nom, celular=datos.cel, servicio=datos.serv,
                precio=datos.pre, sena=datos.sena or datos.senaM > 0, sena_monto=datos.senaM,
                pago=datos.pago, notas=datos.notas,
            ))
        for f in set(respaldo.cerrados):
            db.session.add(DiaCerrado(fecha=f))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    if respaldo.cfg:
        permitidos = {k: v for k, v in respaldo.cfg.items() if k in AjustesIn.model_fields}
        ajustes.actualizar(AjustesIn.model_validate(permitidos))
    return len(respaldo.turnos)
