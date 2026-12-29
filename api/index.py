"""Entrypoint WSGI para Vercel (https://vercel.com/docs/functions/runtimes/python)."""
from urllib.parse import urlsplit

from backend.app import crear_app

_app = crear_app()


def app(environ, start_response):
    """Restaura PATH_INFO y QUERY_STRING cuando Vercel reescribe hacia /api/index.py."""
    original = (
        environ.get("HTTP_X_VERCEL_ORIGINAL_URL")
        or environ.get("REQUEST_URI")
        or environ.get("RAW_URI")
    )
    if original and environ.get("PATH_INFO") in ("/api/index.py", "/index.py", ""):
        partes = urlsplit(original)
        if partes.path:
            environ["PATH_INFO"] = partes.path
        if partes.query and not environ.get("QUERY_STRING"):
            environ["QUERY_STRING"] = partes.query
    return _app(environ, start_response)
