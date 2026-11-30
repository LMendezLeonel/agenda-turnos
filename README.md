# Agenda de Turnos

**English** · [Español](README.es.md)

**Appointment book for beauty professionals, built for the phone.** Tap a time slot to book it, long-press to add the client's details, and switch to *capture mode* to share your availability on Instagram Stories without exposing client names.

![Screens: weekly agenda, booking sheet, capture mode, bookings list, color settings, dark mode](docs/preview.png)

> UI and code comments are in Spanish: the app is built for the Argentine market.

## Features

| | |
|---|---|
| **One-tap booking** | Tap a slot to mark it booked or free, with undo. Long-press opens the booking sheet: client, phone, service, price, deposit, payment method, notes. |
| **Capture mode** | Hides every control and every client name so a screenshot can be posted as-is. Week filters make a week fit in one screen. |
| **Bookings list** | Grouped by day, with a WhatsApp deep link per client, a one-tap deposit toggle, search, and totals (cash / bank transfer / deposits collected / pending). |
| **Custom branding** | Business name, tagline, Instagram handle, working hours and month. 8 color presets or any two custom colors; the full palette and the dark theme are derived from them, with automatic text contrast. |
| **Guided tour** | A 9-step spotlight walkthrough runs the first time the app opens, so the owner needs no explanation. |
| **Closed days** | Mark holidays as closed from the day header. |
| **Backups** | Automatic daily SQLite backup on the server, plus JSON export/import from the app. |

## Architecture

```
agenda/
├── __init__.py        app factory: create_app()
├── config.py          12-factor config from environment variables
├── models.py          SQLAlchemy 2.0 models
├── schemas.py         Pydantic v2 input validation (extra="forbid")
├── services/          business logic, no HTTP — testable and reusable
├── routes/            web.py (HTML) and api.py (REST JSON)
├── security/          access.py · headers.py · ratelimit.py
├── cli.py             admin commands: nuevo-link, respaldo, limpiar
├── templates/  static/
tests/                 pytest: auth, CSRF, validation, end-to-end flows
deploy/                Nginx, systemd service, daily backup timer
```

Layers only depend downward: **routes → services → models**. Routes never touch the database and services know nothing about HTTP.

**Stack:** Python 3.12 · Flask 3 · SQLAlchemy 2 · Pydantic 2 · SQLite (WAL) · Gunicorn · Nginx · systemd · vanilla JS (no build step, no framework).

### REST API

| Method | Endpoint | |
|---|---|---|
| `GET` | `/api/estado?mes=YYYY-MM` | settings, bookings and closed days for a month, plus the CSRF token |
| `PUT` | `/api/turnos/<date>/<time>` | create or update a booking (idempotent upsert) |
| `DELETE` | `/api/turnos/<date>/<time>` | free a slot |
| `PUT` | `/api/dias/<date>` | `{"cerrado": true}` |
| `PATCH` | `/api/ajustes` | partial settings update |
| `DELETE` | `/api/meses/<YYYY-MM>` | clear a month |
| `GET` / `POST` | `/api/respaldo` | export / import everything as JSON |
| `POST` | `/api/link` | rotate the access link, revoking all other sessions |

The front end updates **optimistically** and rolls back with an error toast if the server rejects the change.

## Security

The app has a single user and **no login screen**: access works through a secret link (capability URL), hardened as follows.

| Threat | Mitigation |
|---|---|
| Guessing the link | 256-bit random token; only its SHA-256 is stored; constant-time comparison. |
| Brute force | 10 failures per IP per 15 min → `429`, plus a random delay on each failure. Stored in the DB so it holds across Gunicorn workers. Nginx adds a global rate limit. |
| Link leaking via history or screenshots | After login the token is stripped from the URL with a redirect; `Referrer-Policy: no-referrer`. |
| Leaked link | One tap rotates it: the old link dies and every other session is revoked. |
| Session theft | `__Host-` cookie, `HttpOnly`, `Secure`, `SameSite=Lax`; server-side sessions stored hashed and revocable. |
| CSRF | Per-session token in `X-CSRF-Token` + `Origin` check on every write. |
| XSS | Strict CSP with no `unsafe-inline`; all user text escaped before rendering. |
| Bad input | Pydantic types, lengths and formats; unknown fields rejected (`422`); `CHECK` / `UNIQUE` constraints in the DB. |
| SQL injection | Parameterized SQLAlchemy queries only. |
| Discovery | Without a valid link every page returns `404`; `noindex` headers and `robots.txt`. |
| Server compromise | Runs as an unprivileged user under systemd with `ProtectSystem=strict`; writable path limited to the data directory. |

## Run locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env    # set SECRET_KEY, COOKIE_SECURE=false, PROXY_COUNT=0, DATA_DIR=./data
pytest -q               # 16 tests
flask --app wsgi nuevo-link --url http://127.0.0.1:5000   # prints the access link
flask --app wsgi run
```

## Deploy (Ubuntu + Nginx)

```bash
# 1. User, code, virtualenv
sudo apt install -y python3-venv nginx certbot python3-certbot-nginx
sudo useradd --system --home /opt/agenda --shell /usr/sbin/nologin agenda
sudo mkdir -p /opt/agenda/data
sudo git clone https://github.com/<you>/agenda-turnos /opt/agenda/app
sudo python3 -m venv /opt/agenda/venv
sudo /opt/agenda/venv/bin/pip install -r /opt/agenda/app/requirements.txt

# 2. Secrets (SECRET_KEY: python3 -c "import secrets; print(secrets.token_hex(32))")
sudo cp /opt/agenda/app/.env.example /opt/agenda/app/.env && sudo nano /opt/agenda/app/.env
sudo chown -R agenda:agenda /opt/agenda && sudo chmod 600 /opt/agenda/app/.env

# 3. Service + daily backup
sudo cp /opt/agenda/app/deploy/agenda.service /opt/agenda/app/deploy/agenda-respaldo.* /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now agenda agenda-respaldo.timer

# 4. Nginx + HTTPS (edit server_name in deploy/nginx.conf first)
sudo cp /opt/agenda/app/deploy/nginx.conf /etc/nginx/sites-available/agenda
sudo ln -s /etc/nginx/sites-available/agenda /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d agenda.example.com --redirect

# 5. Access link
cd /opt/agenda/app && sudo -u agenda /opt/agenda/venv/bin/flask --app wsgi nuevo-link --url https://agenda.example.com
```

**Update:** `cd /opt/agenda/app && sudo -u agenda git pull && sudo systemctl restart agenda`
**Logs:** `journalctl -u agenda -f` · **Backups:** `/opt/agenda/data/backups`

## Scaling path

- **More load:** raise Gunicorn `--workers`; SQLite in WAL mode serves a single business comfortably.
- **PostgreSQL:** change `DATABASE_URL`; no code changes.
- **Multi-tenant SaaS:** add a `salones` table, a `salon_id` foreign key and one access link per business; the service layer is already isolated for it.
- **Schema changes:** introduce Flask-Migrate (Alembic) when existing tables need altering.

## License

MIT
