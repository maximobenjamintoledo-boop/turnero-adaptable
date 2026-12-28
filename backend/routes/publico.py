"""Página pública del complejo."""
from datetime import date

from sqlalchemy import select

from ..esquemas import Ausencia
from ..models import Cancha, Complejo, CredencialesPago
from ..services import reserva_service, turno_fijo_service
from ..services.errores import ErrorNegocio, no_encontrado
from ..services.seguridad import token_valido
from . import complejo_publico, id_de_ruta, leer, publica
from . import serializadores as s


@publica("salud")
def salud(request):
    request.db.execute(select(1))
    return {"ok": True}


@publica("complejos")
def listar(request):
    return [s.complejo(c) for c in request.db.scalars(
        select(Complejo).where(Complejo.activo).order_by(Complejo.nombre))]


@publica("complejo")
def detalle(request):
    c = complejo_publico(request)
    canchas = request.db.scalars(select(Cancha).where(Cancha.complejo_id == c.id, Cancha.activa)
                                 .order_by(Cancha.nombre))
    con_mp = c.acepta_pasarela and request.db.get(CredencialesPago, c.id) is not None
    return s.complejo(c) | {"acepta_pasarela": con_mp, "canchas": [s.cancha(x) for x in canchas]}


@publica("disponibilidad")
def disponibilidad(request):
    c = complejo_publico(request)
    try:
        fecha = date.fromisoformat(request.params.get("fecha", ""))
    except ValueError:
        raise ErrorNegocio("datos_invalidos", "fecha debe tener formato AAAA-MM-DD", 422) from None
    tipo = request.params.get("tipo")
    if tipo not in (None, "F5", "F7", "F11"):
        raise ErrorNegocio("datos_invalidos", "tipo debe ser F5, F7 o F11", 422)
    return reserva_service.disponibilidad(request.db, c, fecha, tipo)


@publica("fijo_ausencias", "POST")
def avisar_ausencia(request):
    """El equipo de un turno fijo avisa que no va (regla de 48 h)."""
    c = complejo_publico(request)
    datos = leer(request, Ausencia)
    fijo = turno_fijo_service.obtener_fijo(request.db, c.id, id_de_ruta(request))
    if not token_valido(request.headers.get("X-Reserva-Token"), fijo.token_hash):
        raise no_encontrado("Turno fijo")
    r = turno_fijo_service.avisar_ausencia(request.db, c, fijo, datos.fecha)
    return {"fecha": r.fecha, "estado": r.estado, "fuera_de_termino": r.cancelacion_fuera_de_termino}
