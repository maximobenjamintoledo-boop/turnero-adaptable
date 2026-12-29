"""Entrypoint WSGI para Vercel (https://vercel.com/docs/functions/runtimes/python)."""
from backend.app import crear_app

_app = crear_app()


def app(environ, start_response):
    """Entrypoint WSGI directo para Vercel."""
    print("WSGI_PATH:", environ.get("PATH_INFO"), "SCRIPT:", environ.get("SCRIPT_NAME"))
    return _app(environ, start_response)
