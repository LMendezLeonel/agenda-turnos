"""
Comandos de administración. Se corren en el servidor con el venv activado:

    flask --app wsgi nuevo-link --url https://agenda.example.com
    flask --app wsgi respaldo
    flask --app wsgi limpiar
"""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import click
from flask import Flask, current_app

from .security import access


def init_app(app: Flask) -> None:

    @app.cli.command("nuevo-link")
    @click.option("--url", required=True, help="URL pública, ej: https://agenda.example.com")
    def nuevo_link(url: str) -> None:
        """Genera el link de acceso. Invalida el anterior y cierra todas las sesiones."""
        token = access.rotar_token()
        click.echo(f"\nLink de acceso (el anterior ya no funciona):\n\n  {url.rstrip('/')}/?k={token}\n")

    @app.cli.command("respaldo")
    @click.option("--dir", "destino", default=None, help="Carpeta destino (por defecto DATA_DIR/backups)")
    @click.option("--conservar", default=30, show_default=True, help="Cantidad de respaldos a conservar")
    def respaldo(destino: str | None, conservar: int) -> None:
        """Copia consistente de la base SQLite (sirve aunque la app esté en uso). Lo corre el timer diario."""
        origen = Path(current_app.config["SQLALCHEMY_DATABASE_URI"].removeprefix("sqlite:///"))
        carpeta = Path(destino) if destino else current_app.config["DATA_DIR"] / "backups"
        carpeta.mkdir(parents=True, exist_ok=True, mode=0o700)
        archivo = carpeta / f"agenda-{date.today().isoformat()}.sqlite"
        with sqlite3.connect(origen) as src, sqlite3.connect(archivo) as dst:
            src.backup(dst)  # API oficial de backup de SQLite: copia atómica
        archivo.chmod(0o600)
        viejos = sorted(carpeta.glob("agenda-*.sqlite"))[:-conservar]
        for v in viejos:
            v.unlink()
        click.echo(f"Respaldo: {archivo} ({len(viejos)} viejos borrados)")

    @app.cli.command("limpiar")
    def limpiar() -> None:
        """Borra sesiones vencidas."""
        click.echo(f"Sesiones vencidas borradas: {access.limpiar_sesiones_vencidas()}")
