"""Tabla de rutas. Las vistas exigen sesión por defecto; las públicas lo declaran."""
from uuid import UUID

from pydantic import ValidationError
from pyramid.httpexceptions import HTTPNotFound
from pyramid.security import NO_PERMISSION_REQUIRED
from pyramid.view import view_config
from sqlalchemy import select

from ..models import Complejo
from ..services.errores import ErrorNegocio, no_encontrado

RUTAS = {
    "salud": "/api/salud",
    # Cliente (sin cuenta): la reserva se accede con el header X-Reserva-Token
    "complejos": "/api/complejos",
    "complejo": "/api/c/{slug}",
    "disponibilidad": "/api/c/{slug}/disponibilidad",
    "reservas": "/api/c/{slug}/reservas",
    "reserva": "/api/c/{slug}/reservas/{id}",
    "reserva_cancelar": "/api/c/{slug}/reservas/{id}/cancelar",
    "reserva_pago": "/api/c/{slug}/reservas/{id}/pago",
    "reserva_pago_verificar": "/api/c/{slug}/reservas/{id}/pago/verificar",
    "reserva_mensajes": "/api/c/{slug}/reservas/{id}/mensajes",
    "fijo_ausencias": "/api/c/{slug}/turnos-fijos/{id}/ausencias",
    # Máquinas
    "webhook_mp": "/api/webhooks/mercadopago/{complejo_id}",
    "tareas_limpieza": "/api/tareas/limpieza",
    # OAuth Google (callback público; el state va firmado con JWT)
    "google_oauth_callback": "/api/auth/google/callback",
    # Panel: el complejo sale SIEMPRE del JWT, nunca de la URL
    "login": "/api/auth/login",
    "yo": "/api/auth/yo",
    "admin_complejo": "/api/admin/complejo",
    "admin_credenciales": "/api/admin/complejo/credenciales-pago",
    "admin_gmail_estado": "/api/admin/complejo/gmail/estado",
    "admin_gmail_conectar": "/api/admin/complejo/gmail/conectar",
    "admin_gmail_desconectar": "/api/admin/complejo/gmail",
    "admin_usuarios": "/api/admin/usuarios",
    "admin_canchas": "/api/admin/canchas",
    "admin_cancha": "/api/admin/canchas/{id}",
    "admin_tarifas": "/api/admin/tarifas",
    "admin_tarifa": "/api/admin/tarifas/{id}",
    "admin_dias": "/api/admin/dias-bloqueados",
    "admin_dia": "/api/admin/dias-bloqueados/{id}",
    "admin_reservas": "/api/admin/reservas",
    "admin_reserva_aprobar": "/api/admin/reservas/{id}/aprobar",
    "admin_reserva_cancelar": "/api/admin/reservas/{id}/cancelar",
    "admin_reserva_reprogramar": "/api/admin/reservas/{id}/reprogramar",
    "admin_reserva_mensajes": "/api/admin/reservas/{id}/mensajes",
    "admin_chats": "/api/admin/chats",
    "admin_pagos": "/api/admin/pagos",
    "admin_fijos": "/api/admin/turnos-fijos",
    "admin_fijo": "/api/admin/turnos-fijos/{id}",
    "admin_fijo_ausencias": "/api/admin/turnos-fijos/{id}/ausencias",
}


def publica(ruta: str, metodo: str = "GET"):
    return view_config(route_name=ruta, request_method=metodo, renderer="json", permission=NO_PERMISSION_REQUIRED)


def privada(ruta: str, metodo: str = "GET", permiso: str = "gestionar"):
    return view_config(route_name=ruta, request_method=metodo, renderer="json", permission=permiso)


def leer(request, esquema):
    try:
        return esquema.model_validate_json(request.body or b"{}")
    except ValidationError as e:
        error = ErrorNegocio("datos_invalidos", "Revisá los datos enviados", 422)
        error.campos = [{"campo": ".".join(map(str, x["loc"])), "mensaje": x["msg"]} for x in e.errors()]
        raise error from None


def id_de_ruta(request, clave: str = "id") -> UUID:
    try:
        return UUID(request.matchdict[clave])
    except ValueError:
        raise HTTPNotFound() from None


def complejo_publico(request) -> Complejo:
    complejo = request.db.scalar(select(Complejo).where(
        Complejo.slug == request.matchdict["slug"], Complejo.activo))
    if complejo is None:
        raise no_encontrado("Complejo")
    return complejo


def complejo_admin(request) -> Complejo:
    return request.db.get(Complejo, request.identity.complejo_id)


def includeme(config):
    for nombre, patron in RUTAS.items():
        config.add_route(nombre, patron)
