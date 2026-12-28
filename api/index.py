"""Entrypoint WSGI para Vercel (https://vercel.com/docs/functions/runtimes/python)."""
from backend.app import crear_app

app = crear_app()
