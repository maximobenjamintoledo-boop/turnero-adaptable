"""Reglas de las reservas: disponibilidad, bloqueo de 20 minutos y estados.

Concurrencia: toda operación que ocupa un horario toma primero un lock sobre la
fila de la cancha (las compite de a una) y después sobre la reserva. La
constraint `reservas_sin_superposicion` es la garantía final en la base.
"""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.orm import Session

from ..models import (ESTADOS_VIVOS, Cancha, Complejo, CredencialesPago, DiaBloqueado, MensajeChat,
                      Reserva, TarifaDinamica)
from .errores import ErrorNegocio, horario_ocupado, no_encontrado
from .precio_service import calcular_precio, sena_de

MINUTOS_BLOQUEO = 20
MAX_PENDIENTES_POR_CLIENTE = 2
HORIZONTE_DIAS = 56  # hasta dónde se generan los turnos fijos


# ------------------------------------------------------------------ agenda --
def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def ahora_local(complejo: Complejo) -> datetime:
    return datetime.now(ZoneInfo(complejo.zona_horaria))


def inicio_local(complejo: Complejo, fecha: date, hora: time) -> datetime:
    return datetime.combine(fecha, hora, ZoneInfo(complejo.zona_horaria))


def periodo(fecha: date, inicio: time, fin: time) -> Range[datetime]:
    dia_fin = fecha + timedelta(days=1) if fin <= inicio else fecha
    return Range(datetime.combine(fecha, inicio), datetime.combine(dia_fin, fin))


def franjas(complejo: Complejo) -> list[tuple[time, time]]:
    """Turnos posibles de un día según apertura, cierre y duración."""
    def minutos(h: time) -> int:
        return h.hour * 60 + h.minute

    def hora(m: int) -> time:
        return time(m // 60 % 24, m % 60)

    cierre, paso = minutos(complejo.hora_cierre) or 1440, complejo.duracion_turno_min
    return [(hora(m), hora(m + paso)) for m in range(minutos(complejo.hora_apertura), cierre - paso + 1, paso)]


def fin_de_franja(complejo: Complejo, inicio: time) -> time:
    for desde, hasta in franjas(complejo):
        if desde == inicio:
            return hasta
    raise ErrorNegocio("horario_invalido", "Ese horario no corresponde a un turno del complejo", 422)


def tarifas_de(db: Session, complejo_id: UUID) -> list[TarifaDinamica]:
    return list(db.scalars(select(TarifaDinamica).where(
        TarifaDinamica.complejo_id == complejo_id, TarifaDinamica.activa)))


def dia_bloqueado(db: Session, complejo_id: UUID, fecha: date) -> DiaBloqueado | None:
    return db.scalar(select(DiaBloqueado).where(
        DiaBloqueado.complejo_id == complejo_id, DiaBloqueado.fecha == fecha))


def disponibilidad(db: Session, complejo: Complejo, fecha: date, tipo: str | None = None) -> dict:
    """Grilla pública del día. No expone datos de quién reservó."""
    bloqueo = dia_bloqueado(db, complejo.id, fecha)
    respuesta = {"fecha": fecha, "cerrado": bloqueo is not None,
                 "motivo": bloqueo.motivo if bloqueo else None, "canchas": []}
    if bloqueo:
        return respuesta
    consulta = select(Cancha).where(Cancha.complejo_id == complejo.id, Cancha.activa).order_by(Cancha.nombre)
    if tipo:
        consulta = consulta.where(Cancha.tipo == tipo)
    dia = Range(datetime.combine(fecha, time.min), datetime.combine(fecha + timedelta(days=1), time.min))
    ocupadas: dict[UUID, list[tuple]] = {}
    for r in db.execute(
        select(Reserva.cancha_id, Reserva.periodo, Reserva.estado, Reserva.origen, Reserva.expira_en).where(
            Reserva.complejo_id == complejo.id, Reserva.periodo.op("&&")(dia),
            # Un bloqueo vencido se muestra libre aunque la limpieza no haya corrido
            or_(Reserva.estado == "confirmado",
                (Reserva.estado == "pendiente_pago") & (Reserva.expira_en > func.now())))
    ):
        ocupadas.setdefault(r.cancha_id, []).append(r)

    tarifas, ahora = tarifas_de(db, complejo.id), ahora_local(complejo)
    for cancha in db.scalars(consulta):
        turnos = []
        for inicio, fin in franjas(complejo):
            rango = periodo(fecha, inicio, fin)
            choque = next((r for r in ocupadas.get(cancha.id, []) if r.periodo.overlaps(rango)), None)
            estado, expira = "disponible", None
            if choque is not None and choque.estado == "pendiente_pago":
                estado, expira = "en_espera", choque.expira_en
            elif choque is not None:
                estado = {"fijo": "turno_fijo", "bloqueo": "bloqueado"}.get(choque.origen, "confirmado")
            elif inicio_local(complejo, fecha, inicio) <= ahora:
                estado = "pasado"
            total = calcular_precio(cancha, tarifas, fecha, inicio)
            turnos.append({"hora_inicio": inicio, "hora_fin": fin, "estado": estado, "expira_en": expira,
                           "precio_total": total, "sena_monto": sena_de(total)})
        respuesta["canchas"].append({"id": cancha.id, "nombre": cancha.nombre, "tipo": cancha.tipo,
                                     "superficie": cancha.superficie, "techada": cancha.techada,
                                     "turnos": turnos})
    return respuesta


# ------------------------------------------------------------------- locks --
def bloquear_cancha(db: Session, complejo_id: UUID, cancha_id: UUID) -> Cancha:
    cancha = db.scalar(
        select(Cancha).where(Cancha.id == cancha_id, Cancha.complejo_id == complejo_id)
        .with_for_update(key_share=True).execution_options(populate_existing=True))
    if cancha is None:
        raise no_encontrado("Cancha")
    return cancha


def obtener_reserva(db: Session, complejo_id: UUID, reserva_id: UUID) -> Reserva:
    reserva = db.scalar(select(Reserva).where(Reserva.id == reserva_id, Reserva.complejo_id == complejo_id))
    if reserva is None:
        raise no_encontrado("Reserva")
    return reserva


def bloquear_reserva(db: Session, complejo_id: UUID, reserva_id: UUID, *otras_canchas: UUID) -> Reserva:
    """Lock de cancha(s) y reserva, siempre en el mismo orden para evitar deadlocks."""
    canchas = {obtener_reserva(db, complejo_id, reserva_id).cancha_id, *otras_canchas}
    for cancha_id in sorted(canchas):
        bloquear_cancha(db, complejo_id, cancha_id)
    reserva = db.scalar(select(Reserva).where(Reserva.id == reserva_id, Reserva.complejo_id == complejo_id)
                        .with_for_update().execution_options(populate_existing=True))
    if reserva.cancha_id not in canchas:  # la movieron mientras esperábamos el lock
        raise ErrorNegocio("conflicto", "La reserva cambió recién. Volvé a intentar")
    return reserva


def horario_libre(db: Session, cancha_id: UUID, rango: Range[datetime], excepto: UUID | None = None) -> bool:
    consulta = select(Reserva.id).where(Reserva.cancha_id == cancha_id, Reserva.estado.in_(ESTADOS_VIVOS),
                                        Reserva.periodo.op("&&")(rango))
    if excepto:
        consulta = consulta.where(Reserva.id != excepto)
    return db.scalar(consulta.limit(1)) is None


# ----------------------------------------------------------------- estados --
def mensaje_sistema(db: Session, reserva: Reserva, texto: str) -> None:
    db.add(MensajeChat(complejo_id=reserva.complejo_id, reserva_id=reserva.id, remitente="sistema", texto=texto))


def expirar_vencidas(db: Session, cancha_id: UUID | None = None) -> int:
    """pendiente_pago -> expirado si pasaron los 20 minutos. Libera el horario."""
    return db.execute(text("""
        with vencidas as (
            select id from reservas
            where estado = 'pendiente_pago' and expira_en <= now()
              and (cast(:cancha as uuid) is null or cancha_id = cast(:cancha as uuid))
            for update skip locked
        ), liberadas as (
            update reservas r set estado = 'expirado' from vencidas v where r.id = v.id
            returning r.id, r.complejo_id
        )
        insert into mensajes_chat (complejo_id, reserva_id, remitente, texto)
        select complejo_id, id, 'sistema', 'Pasaron los 20 minutos sin confirmación y el horario se liberó.'
        from liberadas
    """), {"cancha": cancha_id}).rowcount


def marcar_confirmada(reserva: Reserva, abonado: Decimal) -> None:
    reserva.estado = "confirmado"
    reserva.expira_en = None
    reserva.confirmado_en = ahora_utc()
    reserva.monto_abonado = abonado
    encolar_email(reserva)


def encolar_email(reserva: Reserva) -> None:
    if reserva.cliente_email:
        reserva.email_estado = "pendiente"
        reserva.email_intentos = 0
        reserva.email_proximo_intento = ahora_utc()


def _validar_fecha(db: Session, complejo: Complejo, fecha: date, inicio: time, max_dias: int) -> time:
    fin = fin_de_franja(complejo, inicio)
    ahora = ahora_local(complejo)
    if inicio_local(complejo, fecha, inicio) <= ahora:
        raise ErrorNegocio("horario_pasado", "Ese horario ya pasó", 422)
    if fecha > ahora.date() + timedelta(days=max_dias):
        raise ErrorNegocio("fecha_lejana", f"Se puede reservar con hasta {max_dias} días de anticipación", 422)
    if dia_bloqueado(db, complejo.id, fecha):
        raise ErrorNegocio("dia_bloqueado", "El complejo está cerrado ese día")
    return fin


def crear_reserva(db: Session, complejo: Complejo, *, cancha_id: UUID, fecha: date, hora_inicio: time,
                  cliente: dict, metodo_pago: str, token_hash: str) -> Reserva:
    """Reserva online: queda en pendiente_pago durante 20 minutos."""
    if metodo_pago == "efectivo" and not complejo.acepta_efectivo:
        raise ErrorNegocio("metodo_no_disponible", "El complejo no acepta efectivo")
    if metodo_pago == "pasarela" and not (
            complejo.acepta_pasarela and db.get(CredencialesPago, complejo.id)):
        raise ErrorNegocio("metodo_no_disponible", "El complejo no tiene Mercado Pago habilitado")
    fin = _validar_fecha(db, complejo, fecha, hora_inicio, complejo.dias_anticipacion_max)

    cancha = bloquear_cancha(db, complejo.id, cancha_id)
    if not cancha.activa:
        raise no_encontrado("Cancha")
    expirar_vencidas(db, cancha.id)
    if not horario_libre(db, cancha.id, periodo(fecha, hora_inicio, fin)):
        raise horario_ocupado()

    # Evita que una persona retenga toda la grilla sin pagar
    pendientes = db.scalar(select(func.count()).select_from(Reserva).where(
        Reserva.complejo_id == complejo.id, Reserva.estado == "pendiente_pago", Reserva.expira_en > func.now(),
        or_(Reserva.cliente_email == cliente["cliente_email"],
            Reserva.cliente_telefono == cliente["cliente_telefono"],
            Reserva.cliente_documento == cliente["cliente_documento"])))
    if pendientes >= MAX_PENDIENTES_POR_CLIENTE:
        raise ErrorNegocio("demasiadas_pendientes",
                           "Ya tenés reservas esperando pago. Completalas o cancelalas primero", 429)

    total = calcular_precio(cancha, tarifas_de(db, complejo.id), fecha, hora_inicio)
    reserva = Reserva(
        complejo_id=complejo.id, cancha_id=cancha.id, origen="online", fecha=fecha, hora_inicio=hora_inicio,
        hora_fin=fin, precio_total=total, sena_monto=sena_de(total), metodo_pago=metodo_pago,
        estado="pendiente_pago", expira_en=func.now() + timedelta(minutes=MINUTOS_BLOQUEO),
        token_hash=token_hash, **cliente)
    db.add(reserva)
    db.flush()
    mensaje_sistema(db, reserva, (
        f"Turno retenido por {MINUTOS_BLOQUEO} minutos. " + (
            "Acordá la seña en efectivo con el complejo para confirmarlo." if metodo_pago == "efectivo"
            else f"Falta pagar la seña del 50% (${reserva.sena_monto:.2f}) por Mercado Pago.")))
    return reserva


def crear_manual(db: Session, complejo: Complejo, *, cancha_id: UUID, fecha: date, hora_inicio: time,
                 bloqueo: bool, sena_recibida: bool, cliente: dict) -> Reserva:
    """Turno cargado por el complejo, o bloqueo puntual de un horario."""
    fin = _validar_fecha(db, complejo, fecha, hora_inicio, HORIZONTE_DIAS)
    cancha = bloquear_cancha(db, complejo.id, cancha_id)
    expirar_vencidas(db, cancha.id)
    if not horario_libre(db, cancha.id, periodo(fecha, hora_inicio, fin)):
        raise horario_ocupado()
    total = Decimal(0) if bloqueo else calcular_precio(cancha, tarifas_de(db, complejo.id), fecha, hora_inicio)
    reserva = Reserva(
        complejo_id=complejo.id, cancha_id=cancha.id, origen="bloqueo" if bloqueo else "manual", fecha=fecha,
        hora_inicio=hora_inicio, hora_fin=fin, precio_total=total, sena_monto=sena_de(total),
        metodo_pago=None if bloqueo else "efectivo", **cliente)
    marcar_confirmada(reserva, reserva.sena_monto if sena_recibida and not bloqueo else Decimal(0))
    if bloqueo:
        reserva.email_estado = "no_aplica"
    db.add(reserva)
    db.flush()
    return reserva


def aprobar(db: Session, complejo: Complejo, reserva_id: UUID, sena_recibida: bool) -> Reserva:
    """El dueño aprueba: con seña ya cobrada o con pago total al llegar.

    Una reserva vencida también puede aprobarse si nadie tomó el horario.
    """
    reserva = bloquear_reserva(db, complejo.id, reserva_id)
    if reserva.estado not in ("pendiente_pago", "expirado"):
        raise ErrorNegocio("estado_invalido", f"La reserva está en estado {reserva.estado}")
    if inicio_local(complejo, reserva.fecha, reserva.hora_inicio) <= ahora_local(complejo):
        raise ErrorNegocio("horario_pasado", "Ese horario ya pasó")
    rango = periodo(reserva.fecha, reserva.hora_inicio, reserva.hora_fin)
    if reserva.estado == "expirado":
        expirar_vencidas(db, reserva.cancha_id)
        if not horario_libre(db, reserva.cancha_id, rango, reserva.id):
            raise horario_ocupado()
    marcar_confirmada(reserva, reserva.sena_monto if sena_recibida else Decimal(0))
    mensaje_sistema(db, reserva, "El complejo recibió la seña. ¡Turno confirmado!" if sena_recibida
                    else "El complejo aprobó el turno con pago al llegar. ¡Turno confirmado!")
    return reserva


def cancelar(db: Session, reserva: Reserva, texto: str) -> None:
    if reserva.estado not in ESTADOS_VIVOS:
        raise ErrorNegocio("estado_invalido", f"La reserva está en estado {reserva.estado}")
    reserva.estado = "cancelado"
    reserva.expira_en = None
    if reserva.email_estado == "pendiente":
        reserva.email_estado = "no_aplica"
    mensaje_sistema(db, reserva, texto)


def reprogramar(db: Session, complejo: Complejo, reserva_id: UUID, *, cancha_id: UUID | None, fecha: date,
                hora_inicio: time) -> Reserva:
    destino = cancha_id or obtener_reserva(db, complejo.id, reserva_id).cancha_id
    reserva = bloquear_reserva(db, complejo.id, reserva_id, destino)
    if reserva.estado not in ESTADOS_VIVOS:
        raise ErrorNegocio("estado_invalido", f"La reserva está en estado {reserva.estado}")
    if reserva.estado == "pendiente_pago" and reserva.metodo_pago == "pasarela":
        # El link de pago ya emitido quedaría con el importe anterior
        raise ErrorNegocio("pago_en_curso", "Primero tiene que acreditarse o vencer el pago en curso")
    fin = _validar_fecha(db, complejo, fecha, hora_inicio, HORIZONTE_DIAS)
    expirar_vencidas(db, destino)
    if not horario_libre(db, destino, periodo(fecha, hora_inicio, fin), reserva.id):
        raise horario_ocupado()
    reserva.cancha_id, reserva.fecha = destino, fecha
    reserva.hora_inicio, reserva.hora_fin = hora_inicio, fin
    if reserva.origen != "bloqueo":
        cancha = db.get(Cancha, destino)
        reserva.precio_total = calcular_precio(cancha, tarifas_de(db, complejo.id), fecha, hora_inicio)
        reserva.sena_monto = sena_de(reserva.precio_total)
        if reserva.estado == "confirmado":
            encolar_email(reserva)
    mensaje_sistema(db, reserva, f"Turno reprogramado para el {fecha:%d/%m/%Y} a las {hora_inicio:%H:%M} hs.")
    db.flush()
    return reserva
