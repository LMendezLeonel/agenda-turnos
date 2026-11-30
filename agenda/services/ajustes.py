"""Configuración editable desde la app por la usuaria (cartel, horarios, colores, recorrido visto)."""
from __future__ import annotations

import json

from ..extensions import db
from ..models import Ajuste
from ..schemas import AjustesIn

CLAVE = "cfg"

DEFAULTS: dict = {
    "brand": "Nails Studio",
    "sub": "Turnos de fin de año",
    "ig": "",
    "loc": "",
    "mes": "2026-12",
    "horas": ["08:00", "10:00", "12:30", "14:00", "15:00", "16:30", "18:30", "20:30"],
    "acento": "#b77a7c",   # color principal (cabeceras, casilleros marcados)
    "detalle": "#b8925a",  # color de detalles (bordes del día de hoy, guirnalda)
    "tour": False,         # ¿ya vio el recorrido guiado?
}


def obtener() -> dict:
    fila = db.session.get(Ajuste, CLAVE)
    guardado = json.loads(fila.valor) if fila else {}
    # Merge con defaults: si en el futuro agregás un ajuste nuevo, nadie se rompe.
    return {**DEFAULTS, **{k: v for k, v in guardado.items() if k in DEFAULTS}}


def actualizar(cambios: AjustesIn) -> dict:
    cfg = obtener()
    cfg.update(cambios.model_dump(exclude_none=True))
    db.session.merge(Ajuste(clave=CLAVE, valor=json.dumps(cfg, ensure_ascii=False)))
    db.session.commit()
    return cfg
