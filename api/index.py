"""Entrypoint WSGI para Vercel (https://vercel.com/docs/functions/runtimes/python)."""
from urllib.parse import urlsplit

from backend.app import crear_app

_app = crear_app()


def app(environ, start_response):
    """Normaliza PATH_INFO/SCRIPT_NAME y registra los headers de ruta en Vercel."""
    print(
        "WSGI_ROUTE:",
        {
            "PATH_INFO": environ.get("PATH_INFO"),
            "SCRIPT_NAME": environ.get("SCRIPT_NAME"),
            "HTTP_X_VERCEL_ORIGINAL_URL": environ.get("HTTP_X_VERCEL_ORIGINAL_URL"),
            "HTTP_X_MATCHED_PATH": environ.get("HTTP_X_MATCHED_PATH"),
            "HTTP_X_FORWARDED_URI": environ.get("HTTP_X_FORWARDED_URI"),
            "REQUEST_URI": environ.get("REQUEST_URI"),
        },
    )

    original = (
        environ.get("HTTP_X_VERCEL_ORIGINAL_URL")
        or environ.get("HTTP_X_FORWARDED_URI")
        or environ.get("HTTP_X_MATCHED_PATH")
        or environ.get("REQUEST_URI")
        or environ.get("RAW_URI")
    )
    path = environ.get("PATH_INFO", "")
    script = environ.get("SCRIPT_NAME", "")

    if original and path in ("/api/index.py", "/index.py", "/index", ""):
        partes = urlsplit(original)
        if partes.path:
            environ["PATH_INFO"] = partes.path
        if partes.query and not environ.get("QUERY_STRING"):
            environ["QUERY_STRING"] = partes.query
    elif script == "/api" and not path.startswith("/api/"):
        environ["SCRIPT_NAME"] = ""
        environ["PATH_INFO"] = "/api" + (path if path.startswith("/") else "/" + path)

    return _app(environ, start_response)
