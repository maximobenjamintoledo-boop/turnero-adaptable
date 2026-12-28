"""Punto de entrada de la API.

Desarrollo:  python -m backend.app
Producción:  waitress-serve --call --port=6543 backend.app:crear_app
"""
import logging
import threading
from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

import pyramid_tm
from pyramid.config import Configurator
from pyramid.renderers import JSON
from pyramid.response import Response

from .config import Config, cargar_config
from .services.email_service import enviar_pendientes
from .services.seguridad import PoliticaJWT
from .services.tareas_service import iniciar_en_segundo_plano

log = logging.getLogger(__name__)


def _render_json() -> JSON:
    render = JSON(ensure_ascii=False)
    render.add_adapter(Decimal, lambda v, _: float(v))
    render.add_adapter(UUID, lambda v, _: str(v))
    render.add_adapter(datetime, lambda v, _: v.isoformat())
    render.add_adapter(date, lambda v, _: v.isoformat())
    render.add_adapter(time, lambda v, _: v.strftime("%H:%M"))
    return render


def cors_tween(handler, registry):
    permitidos = registry.cfg.cors_origenes

    def tween(request):
        origen = request.headers.get("Origin")
        preflight = request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers
        respuesta = Response(status=204) if preflight else handler(request)
        respuesta.vary = (*(respuesta.vary or ()), "Origin")
        if origen in permitidos:
            respuesta.headers["Access-Control-Allow-Origin"] = origen
            if preflight:
                respuesta.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE"
                respuesta.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-Reserva-Token"
                respuesta.headers["Access-Control-Max-Age"] = "3600"
        return respuesta

    return tween


def enviar_correo_al_confirmar(request, reserva) -> None:
    """Dispara el correo cuando la transacción ya quedó guardada, sin demorar la respuesta."""
    if reserva.email_estado != "pendiente":
        return
    fabrica, cfg, reserva_id = request.registry.fabrica_sesiones, request.cfg, reserva.id

    def tarea():
        try:
            enviar_pendientes(fabrica, cfg, reserva_id)
        except Exception:  # queda pendiente: lo reintenta la tarea periódica
            log.exception("No se pudo enviar el correo")

    def despues_del_commit(exito):
        if exito:
            threading.Thread(target=tarea, daemon=True).start()

    request.tm.get().addAfterCommitHook(despues_del_commit)


def crear_app(cfg: Config | None = None):
    cfg = cfg or cargar_config()
    config = Configurator(settings={"tm.manager_hook": pyramid_tm.explicit_manager})
    config.registry.cfg = cfg
    config.add_request_method(lambda r: r.registry.cfg, "cfg", property=True)
    config.add_request_method(enviar_correo_al_confirmar)
    config.set_security_policy(PoliticaJWT(cfg.jwt_secret))
    config.set_default_permission("gestionar")  # una vista nueva nace protegida
    config.add_renderer("json", _render_json())
    config.include("pyramid_tm")
    config.include("backend.database.connection")
    config.include("backend.routes")
    config.scan("backend.routes")
    config.add_tween("backend.app.cors_tween")
    app = config.make_wsgi_app()
    if cfg.tareas_en_proceso:
        iniciar_en_segundo_plano(config.registry.fabrica_sesiones, cfg)
    return app


if __name__ == "__main__":
    from waitress import serve

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    configuracion = cargar_config()
    if not configuracion.smtp_configurado and not configuracion.google_oauth_configurado:
        log.warning("SMTP y Google OAuth sin configurar: los correos quedan pendientes")
    # max_request_body_size: la API solo recibe JSON chicos
    serve(crear_app(configuracion), host="127.0.0.1", port=6543, max_request_body_size=1_000_000)
