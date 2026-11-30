# Agenda de Turnos

[English](README.md) · **Español**

**Agenda de turnos para profesionales de belleza, pensada para el celular.** Tocás un horario y queda agendado; mantenés apretado para cargar los datos de la clienta; y con el *modo captura* compartís tu disponibilidad en historias de Instagram sin mostrar ningún nombre.

![Pantallas: agenda semanal, ficha del turno, modo captura, lista de turnos, colores y modo oscuro](docs/preview.png)

## Funciones

| | |
|---|---|
| **Agendar de un toque** | Tocás un horario y se marca ocupado o libre, con opción de deshacer. Si lo mantenés apretado se abre la ficha: clienta, celular, servicio, precio, seña, forma de pago y notas. |
| **Modo captura** | Esconde todos los botones y los nombres de las clientas, para sacar la captura y subirla tal cual. Con los filtros por semana, una semana entra en una sola pantalla. |
| **Lista de turnos** | Agrupada por día, con enlace directo a WhatsApp de cada clienta, seña que se marca con un toque, buscador y totales (efectivo, transferencia, señas cobradas y pendientes). |
| **Marca propia** | Nombre del local, frase, Instagram, horarios y mes. 8 paletas listas o dos colores a elección: a partir de ellos se calculan toda la paleta y el modo oscuro, con contraste de texto automático. |
| **Recorrido guiado** | La primera vez que se abre, un recorrido de 9 pasos va señalando cada parte de la pantalla, así nadie tiene que explicar cómo se usa. |
| **Días cerrados** | Los feriados se marcan como cerrados desde la cabecera del día. |
| **Respaldos** | Respaldo diario automático de SQLite en el servidor, y exportación/importación en JSON desde la app. |

## Arquitectura

```
agenda/
├── __init__.py        factory de la app: create_app()
├── config.py          configuración por variables de entorno (12-factor)
├── models.py          modelos SQLAlchemy 2.0
├── schemas.py         validación de entrada con Pydantic v2 (extra="forbid")
├── services/          lógica de negocio, sin HTTP: testeable y reutilizable
├── routes/            web.py (HTML) y api.py (REST JSON)
├── security/          access.py · headers.py · ratelimit.py
├── cli.py             comandos de administración: nuevo-link, respaldo, limpiar
├── templates/  static/
tests/                 pytest: acceso, CSRF, validación, flujos completos
deploy/                Nginx, servicio de systemd, timer de respaldo diario
```

Las capas dependen en un solo sentido: **routes → services → models**. Las rutas nunca tocan la base y los servicios no saben nada de HTTP.

**Stack:** Python 3.12 · Flask 3 · SQLAlchemy 2 · Pydantic 2 · SQLite (WAL) · Gunicorn · Nginx · systemd · JavaScript puro (sin framework y sin build).

### API REST

| Método | Endpoint | |
|---|---|---|
| `GET` | `/api/estado?mes=AAAA-MM` | ajustes, turnos y días cerrados del mes, más el token CSRF |
| `PUT` | `/api/turnos/<fecha>/<hora>` | crea o actualiza un turno (upsert idempotente) |
| `DELETE` | `/api/turnos/<fecha>/<hora>` | libera el horario |
| `PUT` | `/api/dias/<fecha>` | `{"cerrado": true}` |
| `PATCH` | `/api/ajustes` | actualización parcial de ajustes |
| `DELETE` | `/api/meses/<AAAA-MM>` | vacía un mes |
| `GET` / `POST` | `/api/respaldo` | exporta / importa todo en JSON |
| `POST` | `/api/link` | genera un link de acceso nuevo y cierra las demás sesiones |

El front actualiza la pantalla al instante (**actualización optimista**) y, si el servidor rechaza el cambio, vuelve atrás y muestra un aviso de error.

## Seguridad

La app tiene una sola usuaria y **no tiene pantalla de login**: se entra con un link secreto (capability URL), reforzado así:

| Riesgo | Medida |
|---|---|
| Adivinar el link | Token aleatorio de 256 bits. Se guarda solo su SHA-256 y se compara en tiempo constante. |
| Fuerza bruta | 10 fallos por IP cada 15 minutos → `429`, más una demora aleatoria en cada fallo. Se guarda en la base, así funciona con varios workers de Gunicorn. Nginx suma un rate limit general. |
| El link queda en el historial o en una captura | Después de entrar, una redirección saca el token de la URL; `Referrer-Policy: no-referrer`. |
| Se filtra el link | Con un toque se genera uno nuevo: el viejo deja de funcionar y se cierran todas las demás sesiones. |
| Robo de sesión | Cookie `__Host-`, `HttpOnly`, `Secure`, `SameSite=Lax`. Sesiones del lado del servidor, guardadas hasheadas y revocables. |
| CSRF | Token por sesión en `X-CSRF-Token` + control de `Origin` en toda escritura. |
| XSS | CSP estricta sin `unsafe-inline`; todo texto del usuario se escapa antes de mostrarse. |
| Datos inválidos | Pydantic controla tipos, largos y formatos; los campos desconocidos se rechazan (`422`). Restricciones `CHECK` / `UNIQUE` en la base. |
| Inyección SQL | Solo consultas parametrizadas de SQLAlchemy. |
| Descubrimiento | Sin un link válido, todas las páginas devuelven `404`; cabeceras `noindex` y `robots.txt`. |
| Servidor comprometido | Corre con un usuario sin privilegios, bajo systemd con `ProtectSystem=strict`; solo puede escribir en la carpeta de datos. |

## Correrla local

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env    # completar SECRET_KEY, COOKIE_SECURE=false, PROXY_COUNT=0, DATA_DIR=./data
pytest -q               # 16 tests
flask --app wsgi nuevo-link --url http://127.0.0.1:5000   # muestra el link de acceso
flask --app wsgi run
```

## Deploy (Ubuntu + Nginx)

```bash
# 1. Usuario, código y entorno virtual
sudo apt install -y python3-venv nginx certbot python3-certbot-nginx
sudo useradd --system --home /opt/agenda --shell /usr/sbin/nologin agenda
sudo mkdir -p /opt/agenda/data
sudo git clone https://github.com/<tu-usuario>/agenda-turnos /opt/agenda/app
sudo python3 -m venv /opt/agenda/venv
sudo /opt/agenda/venv/bin/pip install -r /opt/agenda/app/requirements.txt

# 2. Secretos (SECRET_KEY: python3 -c "import secrets; print(secrets.token_hex(32))")
sudo cp /opt/agenda/app/.env.example /opt/agenda/app/.env && sudo nano /opt/agenda/app/.env
sudo chown -R agenda:agenda /opt/agenda && sudo chmod 600 /opt/agenda/app/.env

# 3. Servicio + respaldo diario
sudo cp /opt/agenda/app/deploy/agenda.service /opt/agenda/app/deploy/agenda-respaldo.* /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now agenda agenda-respaldo.timer

# 4. Nginx + HTTPS (antes, cambiá server_name en deploy/nginx.conf)
sudo cp /opt/agenda/app/deploy/nginx.conf /etc/nginx/sites-available/agenda
sudo ln -s /etc/nginx/sites-available/agenda /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d agenda.example.com --redirect

# 5. Link de acceso
cd /opt/agenda/app && sudo -u agenda /opt/agenda/venv/bin/flask --app wsgi nuevo-link --url https://agenda.example.com
```

**Actualizar:** `cd /opt/agenda/app && sudo -u agenda git pull && sudo systemctl restart agenda`
**Logs:** `journalctl -u agenda -f` · **Respaldos:** `/opt/agenda/data/backups`

## Cómo escalar

- **Más carga:** subir `--workers` de Gunicorn. SQLite en modo WAL alcanza de sobra para un negocio.
- **PostgreSQL:** cambiar `DATABASE_URL`, sin tocar código.
- **SaaS multi-salón:** agregar una tabla `salones`, una clave foránea `salon_id` y un link de acceso por negocio. La capa de servicios ya está aislada para eso.
- **Cambios de esquema:** sumar Flask-Migrate (Alembic) cuando haya que modificar tablas existentes.

## Licencia

MIT
