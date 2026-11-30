"""
Validación de todo lo que entra por la API (Pydantic v2).

Regla: el backend nunca confía en el front. Cada campo tiene tipo, largo máximo
y formato; lo que no cumple se rechaza con 422 antes de tocar la base.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

HORA_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MES_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def limpiar(texto: str) -> str:
    """Saca caracteres de control y espacios sobrantes."""
    return _CONTROL.sub(" ", texto).strip()


def Texto(n: int):  # noqa: N802 - se usa como tipo
    """Texto opcional con largo máximo n."""
    return Annotated[str, Field(default="", max_length=n)]


Pesos = Annotated[int, Field(default=0, ge=0, le=100_000_000)]


def validar_hora(v: str) -> str:
    if not HORA_RE.match(v):
        raise ValueError("Hora inválida, usá HH:MM")
    return v


def validar_mes(v: str) -> str:
    if not MES_RE.match(v):
        raise ValueError("Mes inválido, usá AAAA-MM")
    return v


class Estricto(BaseModel):
    # extra="forbid": un campo que no esperamos es un error, no se ignora en silencio.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TurnoIn(Estricto):
    """Datos de un turno. Fecha y hora vienen en la URL, no en el cuerpo."""
    nom: Texto(60)
    cel: Texto(25)
    serv: Texto(80)
    pre: Pesos
    sena: bool = False
    senaM: Pesos
    pago: Literal["efectivo", "transferencia"] = "efectivo"
    notas: Texto(120)

    @field_validator("nom", "cel", "serv", "notas")
    @classmethod
    def _limpiar(cls, v: str) -> str:
        return limpiar(v)

    @field_validator("cel")
    @classmethod
    def _celular(cls, v: str) -> str:
        if v and not re.fullmatch(r"[\d\s+()\-]{6,25}", v):
            raise ValueError("Celular inválido")
        return v


class TurnoRespaldo(TurnoIn):
    """Un turno dentro de un archivo de respaldo: además lleva su fecha y hora."""
    fecha: date
    hora: str

    @field_validator("hora")
    @classmethod
    def _hora(cls, v: str) -> str:
        return validar_hora(v)


class DiaIn(Estricto):
    cerrado: bool


class AjustesIn(Estricto):
    """PATCH parcial: solo se cambian los campos que llegan."""
    brand: Annotated[str, Field(min_length=1, max_length=40)] | None = None
    sub: Annotated[str, Field(max_length=60)] | None = None
    ig: Annotated[str, Field(max_length=40)] | None = None
    loc: Annotated[str, Field(max_length=50)] | None = None
    mes: str | None = None
    horas: Annotated[list[str], Field(min_length=1, max_length=24)] | None = None
    acento: str | None = None
    detalle: str | None = None
    tour: bool | None = None

    @field_validator("brand", "sub", "ig", "loc")
    @classmethod
    def _limpiar(cls, v: str | None) -> str | None:
        return None if v is None else limpiar(v)

    @field_validator("mes")
    @classmethod
    def _mes(cls, v: str | None) -> str | None:
        return None if v is None else validar_mes(v)

    @field_validator("horas")
    @classmethod
    def _horas(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else sorted({validar_hora(h) for h in v})

    @field_validator("acento", "detalle")
    @classmethod
    def _color(cls, v: str | None) -> str | None:
        if v is not None and not COLOR_RE.match(v):
            raise ValueError("Color inválido, usá #RRGGBB")
        return None if v is None else v.lower()


class RespaldoIn(Estricto):
    app: Literal["agenda-turnos"]
    version: int = 1
    exportado: str | None = None
    cfg: dict | None = None
    turnos: Annotated[list[TurnoRespaldo], Field(max_length=20_000)]
    cerrados: list[date] = []
