"""Extensiones compartidas. Se crean acá y se inicializan en create_app() para evitar imports circulares."""
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


db = SQLAlchemy(model_class=Base)
