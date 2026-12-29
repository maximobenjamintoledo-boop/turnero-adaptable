"""Entrypoint WSGI para Vercel: sirve el frontend (Fronted/) y la API (/api/*)."""
import mimetypes
from pathlib import Path

from backend.app import crear_app

_app = crear_app()

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTED_DIR = ROOT_DIR / "Fronted"
TEMPLATES_DIR = FRONTED_DIR / "templates"
STATIC_DIR = FRONTED_DIR / "static"

HTML_PAGES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/templates/index.html": "index.html",
    "/complejo.html": "complejo.html",
    "/templates/complejo.html": "complejo.html",
    "/admin.html": "admin.html",
    "/templates/admin.html": "admin.html",
}

mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/javascript; charset=utf-8", ".js")
mimetypes.add_type("text/css; charset=utf-8", ".css")


def _servir_archivo(archivo: Path, start_response, solo_headers: bool = False):
    if not archivo.is_file():
        body = b"Not Found"
        start_response("404 Not Found", [("Content-Type", "text/plain; charset=utf-8"), ("Content-Length", str(len(body)))])
        return [b"" if solo_headers else body]

    ctype, _ = mimetypes.guess_type(str(archivo))
    if not ctype:
        ctype = "application/octet-stream"
    if ctype == "text/html":
        ctype = "text/html; charset=utf-8"

    data = archivo.read_bytes()
    start_response("200 OK", [
        ("Content-Type", ctype),
        ("Content-Length", str(len(data))),
        ("Cache-Control", "public, max-age=60"),
    ])
    return [b"" if solo_headers else data]


def app(environ, start_response):
    """Enruta /api/* a Pyramid y sirve el frontend en /, /*.html y /static/*."""
    path = environ.get("PATH_INFO", "/") or "/"
    method = environ.get("REQUEST_METHOD", "GET").upper()

    if not path.startswith("/api/") and method in ("GET", "HEAD"):
        solo_headers = method == "HEAD"

        if path == "/favicon.ico":
            return _servir_archivo(STATIC_DIR / "images" / "logo-canchita.svg", start_response, solo_headers)

        if path in HTML_PAGES:
            return _servir_archivo(TEMPLATES_DIR / HTML_PAGES[path], start_response, solo_headers)

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            try:
                destino = (STATIC_DIR / rel).resolve()
                destino.relative_to(STATIC_DIR.resolve())
            except ValueError:
                destino = None
            if destino is not None:
                return _servir_archivo(destino, start_response, solo_headers)

    return _app(environ, start_response)
