"""Cabeceras de seguridad que acompañan TODAS las respuestas."""
from flask import Flask, Response

# CSP estricta: solo scripts y estilos propios (+ Google Fonts). Sin inline, sin eval.
# Si alguien lograra meter HTML en un nombre de clienta, el navegador no lo ejecuta igual.
CSP = "; ".join([
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self' https://fonts.googleapis.com",
    "font-src https://fonts.gstatic.com",
    "img-src 'self' data:",
    "connect-src 'self'",
    "manifest-src 'self'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])

HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",           # el link secreto nunca sale como Referer
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Robots-Tag": "noindex, nofollow, noarchive",  # que Google nunca la indexe
}


def init_app(app: Flask) -> None:
    @app.after_request
    def _aplicar(resp: Response) -> Response:
        for k, v in HEADERS.items():
            resp.headers.setdefault(k, v)
        if app.config["COOKIE_SECURE"]:
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        # Las páginas y la API nunca se cachean; los estáticos sí (los cachea Nginx).
        if not resp.headers.get("Cache-Control") and not (resp.mimetype or "").startswith(("text/css", "application/javascript", "image/")):
            resp.headers["Cache-Control"] = "no-store"
        return resp
