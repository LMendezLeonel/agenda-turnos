"""
Tests de punta a punta: acceso, seguridad y API.
Correr con:  pytest -q
"""
from __future__ import annotations

import pytest

from agenda import create_app
from agenda.config import TestConfig
from agenda.extensions import db
from agenda.security import access


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    yield app
    with app.app_context():
        db.drop_all()


@pytest.fixture()
def token(app):
    with app.app_context():
        return access.rotar_token()


@pytest.fixture()
def client(app, token):
    """Cliente ya autenticado con el link; devuelve (client, csrf)."""
    c = app.test_client()
    r = c.get(f"/?k={token}")
    assert r.status_code == 303
    csrf = c.get("/api/estado").get_json()["csrf"]
    return c, {"X-CSRF-Token": csrf}


# ------------------------------------------------------------ acceso

def test_sin_link_no_se_ve_nada(app):
    c = app.test_client()
    assert c.get("/").status_code == 404
    assert c.get("/api/estado").status_code == 401


def test_link_invalido_y_fuerza_bruta(app, token):
    c = app.test_client()
    for _ in range(TestConfig.MAX_FAILED_ATTEMPTS):
        assert c.get("/?k=" + "0" * 64).status_code == 404
    # Superado el límite, ni siquiera el link correcto entra (desde esa IP, por 15 min)
    assert c.get(f"/?k={token}").status_code == 429


def test_link_valido_crea_sesion_y_limpia_url(app, token):
    c = app.test_client()
    r = c.get(f"/?k={token}")
    assert r.status_code == 303 and r.headers["Location"].endswith("/")
    cookie = r.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert c.get("/").status_code == 200


def test_cabeceras_de_seguridad(client):
    c, _ = client
    h = c.get("/").headers
    assert "script-src 'self'" in h["Content-Security-Policy"]
    assert h["X-Frame-Options"] == "DENY"
    assert h["Referrer-Policy"] == "no-referrer"
    assert h["Cache-Control"] == "no-store"


def test_rotar_link_cierra_otras_sesiones(app, client, token):
    c, csrf = client
    otro = app.test_client()
    otro.get(f"/?k={token}")
    r = c.post("/api/link", headers=csrf)
    assert r.status_code == 200
    nuevo = r.get_json()
    assert otro.get("/api/estado").status_code == 401             # el otro celular quedó afuera
    assert c.get("/api/estado").status_code == 200                # este sigue adentro
    assert app.test_client().get(f"/?k={token}").status_code == 404  # el link viejo murió
    assert "?k=" in nuevo["link"]


# ------------------------------------------------------------ CSRF

def test_escritura_sin_csrf_rechazada(client):
    c, _ = client
    r = c.put("/api/turnos/2026-12-03/10:00", json={"nom": "X"})
    assert r.status_code == 403


def test_origen_ajeno_rechazado(client):
    c, csrf = client
    r = c.put("/api/turnos/2026-12-03/10:00", json={}, headers={**csrf, "Origin": "https://malo.com"})
    assert r.status_code == 403


# ------------------------------------------------------------ turnos

def test_ciclo_completo_de_un_turno(client):
    c, csrf = client
    datos = {"nom": "Lucía Gómez", "cel": "11 5555 0101", "serv": "Esculpidas", "pre": 25000, "senaM": 5000, "pago": "transferencia"}
    r = c.put("/api/turnos/2026-12-03/10:00", json=datos, headers=csrf)
    assert r.status_code == 200
    t = r.get_json()["turno"]
    assert t["sena"] is True  # cargó monto de seña -> queda señado

    estado = c.get("/api/estado?mes=2026-12").get_json()
    assert len(estado["turnos"]) == 1 and estado["turnos"][0]["nom"] == "Lucía Gómez"

    assert c.delete("/api/turnos/2026-12-03/10:00", headers=csrf).status_code == 204
    assert c.get("/api/estado?mes=2026-12").get_json()["turnos"] == []


@pytest.mark.parametrize("url,body", [
    ("/api/turnos/2026-13-40/10:00", {}),                  # fecha imposible
    ("/api/turnos/2026-12-03/25:00", {}),                  # hora imposible
    ("/api/turnos/2026-12-03/10:00", {"pre": -5}),         # precio negativo
    ("/api/turnos/2026-12-03/10:00", {"nom": "x" * 61}),   # nombre largo
    ("/api/turnos/2026-12-03/10:00", {"admin": True}),     # campo desconocido
    ("/api/turnos/2026-12-03/10:00", {"cel": "<script>"}), # celular con basura
])
def test_validacion(client, url, body):
    c, csrf = client
    assert c.put(url, json=body, headers=csrf).status_code == 422


def test_html_en_nombre_se_guarda_como_texto(client):
    """El backend guarda el texto tal cual; el front lo escapa y la CSP bloquea scripts."""
    c, csrf = client
    c.put("/api/turnos/2026-12-04/10:00", json={"nom": "<img src=x onerror=alert(1)>"}, headers=csrf)
    assert c.get("/api/estado?mes=2026-12").get_json()["turnos"][0]["nom"].startswith("<img")


def test_dias_ajustes_y_respaldo(client):
    c, csrf = client
    assert c.put("/api/dias/2026-12-25", json={"cerrado": True}, headers=csrf).status_code == 204
    r = c.patch("/api/ajustes", json={"acento": "#C2407A", "horas": ["9:00", "10:00"]}, headers=csrf)
    assert r.status_code == 422  # "9:00" no es HH:MM
    r = c.patch("/api/ajustes", json={"acento": "#C2407A", "horas": ["10:00", "09:00"], "tour": True}, headers=csrf)
    cfg = r.get_json()["cfg"]
    assert cfg["acento"] == "#c2407a" and cfg["horas"] == ["09:00", "10:00"] and cfg["tour"] is True

    c.put("/api/turnos/2026-12-05/09:00", json={"nom": "Carla"}, headers=csrf)
    respaldo = c.get("/api/respaldo").get_json()
    assert respaldo["cerrados"] == ["2026-12-25"]

    c.delete("/api/meses/2026-12", headers=csrf)
    assert c.get("/api/estado?mes=2026-12").get_json()["turnos"] == []

    r = c.post("/api/respaldo", json=respaldo, headers=csrf)
    assert r.get_json()["turnos"] == 1
    estado = c.get("/api/estado?mes=2026-12").get_json()
    assert estado["turnos"][0]["nom"] == "Carla" and estado["cerrados"] == ["2026-12-25"]
