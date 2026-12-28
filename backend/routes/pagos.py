"""Mercado Pago: creación de la preferencia, webhook y verificación."""
import hmac
import logging

from pyramid.httpexceptions import HTTPUnauthorized
from sqlalchemy import select

from ..models import Complejo, Pago
from ..services import mercadopago_service as mp
from ..services.errores import ErrorNegocio, no_encontrado
from ..services.tareas_service import ejecutar_limpieza
from . import id_de_ruta, privada, publica
from . import serializadores as s
from .reservas import reserva_del_cliente

log = logging.getLogger(__name__)


@publica("reserva_pago", "POST")
def crear_preferencia(request):
    c, r = reserva_del_cliente(request)
    r = mp.crear_preferencia(request.db, request.cfg, c, r.id)
    return {"preferencia_id": r.mp_preferencia_id, "init_point": r.mp_init_point, "monto": r.sena_monto,
            "expira_en": r.expira_en}


@publica("reserva_pago_verificar", "POST")
def verificar(request):
    """Consulta a Mercado Pago si la seña ya se pagó.

    El frontend la llama al volver del checkout. Cubre un webhook demorado y
    permite probar en localhost, donde Mercado Pago no puede llegar.
    """
    c, r = reserva_del_cliente(request)
    if r.metodo_pago != "pasarela":
        raise ErrorNegocio("metodo_invalido", "Esta reserva se paga en efectivo")
    if r.mp_preferencia_id:
        cliente, _ = mp.credenciales(request.db, request.cfg, c.id)
        for datos in cliente.buscar_pagos(str(r.id)):
            mp.procesar_pago(request.db, c, datos)
        request.enviar_correo_al_confirmar(r)
    return s.reserva_cliente(r)


@publica("webhook_mp", "POST")
def webhook(request):
    """Notificación de Mercado Pago.

    1. Se valida la firma con la clave secreta del complejo.
    2. Se IGNORA el contenido: el pago se vuelve a leer de la API.
    3. Responder 200 corta los reintentos; un error 5xx hace que reintente.
    """
    complejo = request.db.get(Complejo, id_de_ruta(request, "complejo_id"))
    if complejo is None:
        raise no_encontrado("Complejo")
    if request.params.get("type") != "payment":
        return {"ok": True, "ignorado": True}
    cliente, secreto = mp.credenciales(request.db, request.cfg, complejo.id)
    pago_id = request.GET.get("data.id")
    if not mp.firma_valida(request.headers.get("x-signature"), request.headers.get("x-request-id"), pago_id, secreto):
        log.warning("Webhook con firma inválida para %s", complejo.slug)
        raise HTTPUnauthorized()
    # isdecimal: el id termina en una URL. El simulador del panel usa ids inexistentes.
    datos = cliente.obtener_pago(pago_id) if pago_id and pago_id.isascii() and pago_id.isdecimal() else None
    if datos:
        r = mp.procesar_pago(request.db, complejo, datos)
        if r is not None:
            request.enviar_correo_al_confirmar(r)
    return {"ok": True}


@privada("admin_pagos")
def listar(request):
    """?estado=a_reembolsar muestra los pagos que el dueño tiene que devolver."""
    consulta = select(Pago).where(Pago.complejo_id == request.identity.complejo_id)
    if estado := request.params.get("estado"):
        consulta = consulta.where(Pago.estado == estado)
    return [s.pago(p) for p in request.db.scalars(consulta.order_by(Pago.creado_en.desc()).limit(200))]


@publica("tareas_limpieza", "POST")
def limpieza(request):
    """Para un cron externo. Con TAREAS_EN_PROCESO=true no hace falta."""
    recibido = request.headers.get("X-Tarea-Token", "")
    if not hmac.compare_digest(recibido.encode(), request.cfg.tareas_token.encode()):
        raise HTTPUnauthorized()
    return ejecutar_limpieza(request.registry.fabrica_sesiones, request.cfg)
