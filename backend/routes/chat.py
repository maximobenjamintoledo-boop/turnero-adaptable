"""Lógica de chat compartida por cliente y dueño."""
from sqlalchemy import select, update

from ..esquemas import NuevoMensaje
from ..models import MensajeChat, Reserva
from ..services.errores import ErrorNegocio
from . import leer
from .serializadores import mensaje


def leer_hilo(request, reserva: Reserva, lector: str) -> list[dict]:
    """Devuelve el hilo y marca como leídos los mensajes ajenos.

    Con ?desde_id=N trae solo lo posterior, para consultar periódicamente.
    """
    try:
        desde = int(request.params.get("desde_id", 0))
    except ValueError:
        raise ErrorNegocio("datos_invalidos", "desde_id debe ser un número", 422) from None
    filas = [mensaje(m) for m in request.db.scalars(
        select(MensajeChat).where(MensajeChat.reserva_id == reserva.id, MensajeChat.id > desde)
        .order_by(MensajeChat.id).limit(500))]
    request.db.execute(
        update(MensajeChat).where(MensajeChat.reserva_id == reserva.id, ~MensajeChat.leido,
                                  MensajeChat.remitente == ("dueno" if lector == "cliente" else "cliente"))
        .values(leido=True).execution_options(synchronize_session=False))
    return filas


def escribir(request, reserva: Reserva, remitente: str) -> dict:
    datos = leer(request, NuevoMensaje)
    nuevo = MensajeChat(complejo_id=reserva.complejo_id, reserva_id=reserva.id, remitente=remitente,
                        tipo=datos.tipo, texto=datos.texto)
    request.db.add(nuevo)
    request.db.flush()
    request.response.status = 201
    return mensaje(nuevo)
