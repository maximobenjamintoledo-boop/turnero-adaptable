"""Panel: configuración del complejo, canchas, tarifas y días bloqueados."""
from sqlalchemy import select

from ..esquemas import (CambiosCancha, CambiosComplejo, CredencialesMP, NuevaCancha, NuevaTarifa,
                        NuevoDiaBloqueado)
from ..models import ESTADOS_VIVOS, Cancha, Complejo, CredencialesGmail, CredencialesPago, DiaBloqueado, Reserva, TarifaDinamica
from ..services.errores import ErrorNegocio, no_encontrado
from ..services.reserva_service import dia_bloqueado
from ..services.seguridad import cifrar
from . import complejo_admin, id_de_ruta, leer, privada
from . import serializadores as s


def propio(request, modelo, que: str):
    """Busca por id SOLO dentro del complejo de la sesión."""
    fila = request.db.scalar(select(modelo).where(
        modelo.id == id_de_ruta(request), modelo.complejo_id == request.identity.complejo_id))
    if fila is None:
        raise no_encontrado(que)
    return fila


def _complejo(request, c: Complejo) -> dict:
    gmail = request.db.get(CredencialesGmail, c.id)
    return s.complejo(c) | s.campos(c, "email_contacto", "acepta_pasarela") | {
        "mercado_pago_configurado": request.db.get(CredencialesPago, c.id) is not None,
        "gmail_conectado": gmail is not None,
        "gmail_email": gmail.email if gmail else None,
        "webhook_mercado_pago": f"{request.cfg.api_url}/api/webhooks/mercadopago/{c.id}"}


@privada("admin_complejo")
def ver_complejo(request):
    return _complejo(request, complejo_admin(request))


@privada("admin_complejo", "PATCH", permiso="dueno")
def editar_complejo(request):
    c = complejo_admin(request)
    for campo, valor in leer(request, CambiosComplejo).model_dump(exclude_unset=True).items():
        setattr(c, campo, valor)
    if c.hora_cierre.hour + c.hora_cierre.minute and c.hora_cierre <= c.hora_apertura:
        raise ErrorNegocio("horario_invalido", "El cierre debe ser posterior a la apertura", 422)
    request.db.flush()
    return _complejo(request, c)


@privada("admin_credenciales", "PUT", permiso="dueno")
def guardar_credenciales(request):
    d = leer(request, CredencialesMP)
    clave = request.cfg.clave_cifrado
    request.db.merge(CredencialesPago(
        complejo_id=request.identity.complejo_id,
        mp_access_token_cifrado=cifrar(clave, d.access_token.get_secret_value()),
        mp_webhook_secret_cifrado=cifrar(clave, d.webhook_secret.get_secret_value())))
    return {"ok": True}


# ----------------------------------------------------------------- canchas --
@privada("admin_canchas")
def listar_canchas(request):
    return [s.cancha(c) for c in request.db.scalars(
        select(Cancha).where(Cancha.complejo_id == request.identity.complejo_id).order_by(Cancha.nombre))]


def _nombre_libre(request, nombre: str) -> None:
    if request.db.scalar(select(Cancha.id).where(
            Cancha.complejo_id == request.identity.complejo_id, Cancha.nombre == nombre)):
        raise ErrorNegocio("duplicado", "Ya hay una cancha con ese nombre")


@privada("admin_canchas", "POST")
def crear_cancha(request):
    d = leer(request, NuevaCancha)
    _nombre_libre(request, d.nombre)
    c = Cancha(complejo_id=request.identity.complejo_id, **d.model_dump())
    request.db.add(c)
    request.db.flush()
    request.response.status = 201
    return s.cancha(c)


@privada("admin_cancha", "PATCH")
def editar_cancha(request):
    c = propio(request, Cancha, "Cancha")
    cambios = leer(request, CambiosCancha).model_dump(exclude_unset=True)
    if cambios.get("nombre", c.nombre) != c.nombre:
        _nombre_libre(request, cambios["nombre"])
    for campo, valor in cambios.items():
        setattr(c, campo, valor)
    request.db.flush()
    return s.cancha(c)


# ----------------------------------------------------------------- tarifas --
@privada("admin_tarifas")
def listar_tarifas(request):
    return [s.tarifa(t) for t in request.db.scalars(
        select(TarifaDinamica).where(TarifaDinamica.complejo_id == request.identity.complejo_id,
                                     TarifaDinamica.activa).order_by(TarifaDinamica.nombre))]


@privada("admin_tarifas", "POST")
def crear_tarifa(request):
    d, cid = leer(request, NuevaTarifa), request.identity.complejo_id
    if d.cancha_id and request.db.scalar(
            select(Cancha.id).where(Cancha.id == d.cancha_id, Cancha.complejo_id == cid)) is None:
        raise no_encontrado("Cancha")
    t = TarifaDinamica(complejo_id=cid, **d.model_dump())
    request.db.add(t)
    request.db.flush()
    request.response.status = 201
    return s.tarifa(t)


@privada("admin_tarifa", "DELETE")
def borrar_tarifa(request):
    request.db.delete(propio(request, TarifaDinamica, "Tarifa"))
    return {"ok": True}


# --------------------------------------------------------- días bloqueados --
@privada("admin_dias")
def listar_dias(request):
    return [s.campos(d, "id", "fecha", "motivo") for d in request.db.scalars(
        select(DiaBloqueado).where(DiaBloqueado.complejo_id == request.identity.complejo_id)
        .order_by(DiaBloqueado.fecha))]


@privada("admin_dias", "POST")
def bloquear_dia(request):
    """No cancela lo ya reservado: lo devuelve para que el dueño lo resuelva."""
    d, cid = leer(request, NuevoDiaBloqueado), request.identity.complejo_id
    if dia_bloqueado(request.db, cid, d.fecha):
        raise ErrorNegocio("duplicado", "Ese día ya está bloqueado")
    dia = DiaBloqueado(complejo_id=cid, **d.model_dump())
    request.db.add(dia)
    request.db.flush()
    afectadas = request.db.scalars(select(Reserva).where(
        Reserva.complejo_id == cid, Reserva.fecha == d.fecha, Reserva.estado.in_(ESTADOS_VIVOS)))
    request.response.status = 201
    return s.campos(dia, "id", "fecha", "motivo") | {"reservas_afectadas": [s.reserva_admin(r) for r in afectadas]}


@privada("admin_dia", "DELETE")
def desbloquear_dia(request):
    request.db.delete(propio(request, DiaBloqueado, "Día bloqueado"))
    return {"ok": True}
