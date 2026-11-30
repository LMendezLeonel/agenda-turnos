"""
Modelos de la base de datos (SQLAlchemy 2.0).

Tablas:
- turnos          un turno por fecha+hora (restricción única)
- dias_cerrados   días en que no atiende (ej. 25/12)
- ajustes         clave/valor: configuración del cartel, colores, horarios, hash del link
- sesiones        sesiones activas (se pueden revocar todas de un saque)
- intentos        intentos fallidos de entrar con un link inválido (anti fuerza bruta)
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import CheckConstraint, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Turno(db.Model):
    __tablename__ = "turnos"
    __table_args__ = (
        UniqueConstraint("fecha", "hora", name="uq_turno_fecha_hora"),
        CheckConstraint("precio >= 0", name="ck_precio_positivo"),
        CheckConstraint("sena_monto >= 0", name="ck_sena_positiva"),
        CheckConstraint("pago IN ('efectivo', 'transferencia')", name="ck_pago"),
        Index("ix_turnos_fecha", "fecha"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date]
    hora: Mapped[str] = mapped_column(String(5))              # "HH:MM", ordena bien como texto
    nombre: Mapped[str] = mapped_column(String(60), default="")
    celular: Mapped[str] = mapped_column(String(25), default="")
    servicio: Mapped[str] = mapped_column(String(80), default="")
    precio: Mapped[int] = mapped_column(default=0)            # pesos enteros: sin errores de redondeo
    sena: Mapped[bool] = mapped_column(default=False)
    sena_monto: Mapped[int] = mapped_column(default=0)
    pago: Mapped[str] = mapped_column(String(13), default="efectivo")
    notas: Mapped[str] = mapped_column(String(120), default="")
    creado: Mapped[datetime] = mapped_column(default=utcnow)
    actualizado: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict:
        """Forma en la que el front consume un turno."""
        return {
            "fecha": self.fecha.isoformat(), "hora": self.hora,
            "nom": self.nombre, "cel": self.celular, "serv": self.servicio,
            "pre": self.precio, "sena": self.sena, "senaM": self.sena_monto,
            "pago": self.pago, "notas": self.notas,
        }


class DiaCerrado(db.Model):
    __tablename__ = "dias_cerrados"
    fecha: Mapped[date] = mapped_column(primary_key=True)


class Ajuste(db.Model):
    __tablename__ = "ajustes"
    clave: Mapped[str] = mapped_column(String(40), primary_key=True)
    valor: Mapped[str] = mapped_column(Text)


class Sesion(db.Model):
    __tablename__ = "sesiones"
    # Guardamos el SHA-256 del id de sesión, nunca el id en claro:
    # si alguien se roba la base, no puede usar las sesiones.
    id_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    csrf: Mapped[str] = mapped_column(String(64))
    creada: Mapped[datetime] = mapped_column(default=utcnow)
    vence: Mapped[datetime]
    user_agent: Mapped[str] = mapped_column(String(200), default="")


class Intento(db.Model):
    __tablename__ = "intentos"
    __table_args__ = (Index("ix_intentos_ip_ts", "ip_hash", "ts"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ip_hash: Mapped[str] = mapped_column(String(64))
    ts: Mapped[datetime] = mapped_column(default=utcnow)
