"""Panel: turnos fijos semanales."""
from sqlalchemy import func, select

from ..esquemas import Ausencia, NuevoTurnoFijo
from ..models import Reserva, TurnoFijo
from ..services import turno_fijo_service as servicio
from ..services.errores import ErrorNegocio
from ..services.reserva_service import ahora_local, bloquear_cancha, fin_de_franja
from ..services.seguridad import nuevo_token
from . import complejo_admin, id_de_ruta, leer, privada
from . import serializadores as s


@privada("admin_fijos")
def listar(request):
    c = complejo_admin(request)
    proxima = (select(func.min(Reserva.fecha)).where(
        Reserva.turno_fijo_id == TurnoFijo.id, Reserva.estado == "confirmado",
        Reserva.fecha >= ahora_local(c).date()).scalar_subquery())
    return [s.turno_fijo(f) | {"proxima_fecha": fecha} for f, fecha in request.db.execute(
        select(TurnoFijo, proxima).where(TurnoFijo.complejo_id == c.id, TurnoFijo.activo)
        .order_by(TurnoFijo.dia_semana, TurnoFijo.hora_inicio))]


@privada("admin_fijos", "POST")
def crear(request):
    """Reserva las próximas 8 semanas. Las fechas ya ocupadas vuelven en
    `fechas_en_conflicto` y se toman solas si se liberan."""
    c, d = complejo_admin(request), leer(request, NuevoTurnoFijo)
    fin = fin_de_franja(c, d.hora_inicio)
    bloquear_cancha(request.db, c.id, d.cancha_id)
    repetido = request.db.scalar(select(TurnoFijo.id).where(
        TurnoFijo.cancha_id == d.cancha_id, TurnoFijo.dia_semana == d.dia_semana,
        TurnoFijo.hora_inicio == d.hora_inicio, TurnoFijo.activo))
    if repetido:
        raise ErrorNegocio("horario_ocupado", "Ya hay un turno fijo en ese horario")
    token, hash_ = nuevo_token()
    fijo = TurnoFijo(
        complejo_id=c.id, cancha_id=d.cancha_id, dia_semana=d.dia_semana, hora_inicio=d.hora_inicio, hora_fin=fin,
        equipo=d.equipo, cliente_nombre=d.nombre, cliente_telefono=d.telefono, cliente_email=d.email,
        precio_por_turno=d.precio_por_turno, fecha_desde=d.fecha_desde or ahora_local(c).date(), token_hash=hash_)
    request.db.add(fijo)
    request.db.flush()
    conflictos = servicio.generar_reservas(request.db, c, fijo)
    request.response.status = 201
    # El token se le pasa al equipo para que pueda avisar ausencias
    return s.turno_fijo(fijo) | {"fechas_en_conflicto": conflictos, "token": token}


@privada("admin_fijo", "DELETE")
def dar_de_baja(request):
    c = complejo_admin(request)
    return servicio.dar_de_baja(request.db, c, servicio.obtener_fijo(request.db, c.id, id_de_ruta(request)))


@privada("admin_fijo_ausencias", "POST")
def avisar_ausencia(request):
    c, d = complejo_admin(request), leer(request, Ausencia)
    fijo = servicio.obtener_fijo(request.db, c.id, id_de_ruta(request))
    return s.reserva_admin(servicio.avisar_ausencia(request.db, c, fijo, d.fecha))
