"""Reservas: lado cliente (con token) y lado panel (con JWT)."""
from datetime import date, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import aliased

from ..esquemas import Aprobacion, Cancelacion, NuevaReserva, Reprogramacion, ReservaManual
from ..models import Complejo, MensajeChat, Pago, Reserva
from ..services import reserva_service as servicio
from ..services.errores import ErrorNegocio, no_encontrado
from ..services.seguridad import nuevo_token, token_valido
from . import chat, complejo_admin, complejo_publico, id_de_ruta, leer, privada, publica
from . import serializadores as s


# ----------------------------------------------------------------- cliente --
def reserva_del_cliente(request) -> tuple[Complejo, Reserva]:
    c = complejo_publico(request)
    r = servicio.obtener_reserva(request.db, c.id, id_de_ruta(request))
    # Mismo 404 que si no existiera: no revela qué reservas hay
    if not token_valido(request.headers.get("X-Reserva-Token"), r.token_hash):
        raise no_encontrado("Reserva")
    return c, r


@publica("reservas", "POST")
def crear(request):
    c = complejo_publico(request)
    d = leer(request, NuevaReserva)
    token, hash_ = nuevo_token()
    r = servicio.crear_reserva(
        request.db, c, cancha_id=d.cancha_id, fecha=d.fecha, hora_inicio=d.hora_inicio, metodo_pago=d.metodo_pago,
        token_hash=hash_, cliente={"cliente_nombre": d.nombre, "cliente_telefono": d.telefono,
                                   "cliente_email": d.email, "cliente_documento": d.documento})
    request.response.status = 201
    return s.reserva_cliente(r) | {"token": token}  # se entrega una única vez


@publica("reserva")
def ver(request):
    return s.reserva_cliente(reserva_del_cliente(request)[1])


@publica("reserva_cancelar", "POST")
def cancelar_cliente(request):
    c, r = reserva_del_cliente(request)
    r = servicio.bloquear_reserva(request.db, c.id, r.id)
    if r.estado != "pendiente_pago":
        raise ErrorNegocio("estado_invalido", "Un turno confirmado se cancela por el chat con el complejo")
    servicio.cancelar(request.db, r, "El cliente canceló la reserva.")
    return s.reserva_cliente(r)


@publica("reserva_mensajes")
def hilo_cliente(request):
    return chat.leer_hilo(request, reserva_del_cliente(request)[1], "cliente")


@publica("reserva_mensajes", "POST")
def escribir_cliente(request):
    return chat.escribir(request, reserva_del_cliente(request)[1], "cliente")


# ------------------------------------------------------------------- panel --
@privada("admin_reservas")
def listar(request):
    c = complejo_admin(request)
    hoy = servicio.ahora_local(c).date()
    try:
        desde = date.fromisoformat(request.params.get("desde") or hoy.isoformat())
        hasta = date.fromisoformat(request.params.get("hasta") or (desde + timedelta(days=6)).isoformat())
    except ValueError:
        raise ErrorNegocio("datos_invalidos", "Las fechas van como AAAA-MM-DD", 422) from None
    if not 0 <= (hasta - desde).days <= 92:
        raise ErrorNegocio("datos_invalidos", "El rango va de 0 a 92 días", 422)
    consulta = select(Reserva).where(Reserva.complejo_id == c.id, Reserva.fecha.between(desde, hasta))
    if estado := request.params.get("estado"):
        consulta = consulta.where(Reserva.estado == estado)
    return [s.reserva_admin(r) for r in request.db.scalars(consulta.order_by(Reserva.fecha, Reserva.hora_inicio))]


@privada("admin_reservas", "POST")
def crear_manual(request):
    d = leer(request, ReservaManual)
    r = servicio.crear_manual(
        request.db, complejo_admin(request), cancha_id=d.cancha_id, fecha=d.fecha, hora_inicio=d.hora_inicio,
        bloqueo=d.bloqueo, sena_recibida=d.sena_recibida,
        cliente={"cliente_nombre": d.nombre, "cliente_telefono": d.telefono or "", "cliente_email": d.email,
                 "cliente_documento": d.documento})
    request.enviar_correo_al_confirmar(r)
    request.response.status = 201
    return s.reserva_admin(r)


@privada("admin_reserva_aprobar", "POST")
def aprobar(request):
    d = leer(request, Aprobacion)
    r = servicio.aprobar(request.db, complejo_admin(request), id_de_ruta(request), d.condicion == "sena_recibida")
    request.enviar_correo_al_confirmar(r)
    return s.reserva_admin(r)


@privada("admin_reserva_cancelar", "POST")
def cancelar(request):
    d = leer(request, Cancelacion)
    r = servicio.bloquear_reserva(request.db, request.identity.complejo_id, id_de_ruta(request))
    servicio.cancelar(request.db, r, d.motivo)
    if d.reembolsar:  # queda en la lista de reembolsos; el dinero lo devuelve el dueño en Mercado Pago
        request.db.execute(update(Pago).where(Pago.reserva_id == r.id, Pago.estado == "acreditado")
                           .values(estado="a_reembolsar", detalle="Turno cancelado por el complejo"))
    return s.reserva_admin(r)


@privada("admin_reserva_reprogramar", "POST")
def reprogramar(request):
    d = leer(request, Reprogramacion)
    r = servicio.reprogramar(request.db, complejo_admin(request), id_de_ruta(request), cancha_id=d.cancha_id,
                             fecha=d.fecha, hora_inicio=d.hora_inicio)
    request.enviar_correo_al_confirmar(r)
    return s.reserva_admin(r)


@privada("admin_reserva_mensajes")
def hilo(request):
    r = servicio.obtener_reserva(request.db, request.identity.complejo_id, id_de_ruta(request))
    return chat.leer_hilo(request, r, "dueno")


@privada("admin_reserva_mensajes", "POST")
def escribir(request):
    r = servicio.obtener_reserva(request.db, request.identity.complejo_id, id_de_ruta(request))
    return chat.escribir(request, r, "dueno")


@privada("admin_chats")
def bandeja(request):
    """Reservas donde escribió alguien, o en efectivo esperando aprobación."""
    cid = request.identity.complejo_id
    resumen = (
        select(MensajeChat.reserva_id, func.max(MensajeChat.id).label("ultimo"),
               func.count().filter(MensajeChat.remitente == "cliente", ~MensajeChat.leido).label("sin_leer"),
               func.count().filter(MensajeChat.remitente != "sistema").label("humanos"),
               func.max(MensajeChat.id).filter(MensajeChat.tipo != "texto").label("pedido"))
        .where(MensajeChat.complejo_id == cid).group_by(MensajeChat.reserva_id).subquery())
    pedido = aliased(MensajeChat)  # último mensaje que pide cancelar o reprogramar
    filas = request.db.execute(
        select(Reserva, MensajeChat, resumen.c.sin_leer, pedido.tipo)
        .join(resumen, resumen.c.reserva_id == Reserva.id)
        .join(MensajeChat, MensajeChat.id == resumen.c.ultimo)
        .outerjoin(pedido, pedido.id == resumen.c.pedido)
        .where(Reserva.complejo_id == cid,
               (resumen.c.humanos > 0) | ((Reserva.metodo_pago == "efectivo") & (Reserva.estado == "pendiente_pago")))
        .order_by(resumen.c.ultimo.desc()).limit(200))
    return [{"reserva": s.reserva_admin(r), "ultimo_mensaje": s.mensaje(m), "sin_leer": n, "pedido": tipo}
            for r, m, n, tipo in filas]
