"""Turnos fijos: se materializan como reservas para compartir la misma
protección anti-superposición que el resto."""
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models import ESTADOS_VIVOS, Cancha, Complejo, DiaBloqueado, Reserva, TurnoFijo
from .errores import ErrorNegocio, no_encontrado
from .precio_service import calcular_precio, dia_semana, sena_de
from .reserva_service import (HORIZONTE_DIAS, ahora_local, bloquear_cancha, bloquear_reserva, cancelar,
                              expirar_vencidas, inicio_local, tarifas_de)


def fechas_de(complejo: Complejo, fijo: TurnoFijo) -> list[date]:
    ahora = ahora_local(complejo)
    primera = max(fijo.fecha_desde, ahora.date())
    primera += timedelta(days=(fijo.dia_semana - dia_semana(primera)) % 7)
    limite = ahora.date() + timedelta(days=HORIZONTE_DIAS)
    fechas = [primera + timedelta(weeks=i) for i in range(HORIZONTE_DIAS // 7 + 1)]
    return [f for f in fechas if f <= limite and inicio_local(complejo, f, fijo.hora_inicio) > ahora]


def generar_reservas(db: Session, complejo: Complejo, fijo: TurnoFijo) -> list[date]:
    """Crea las reservas que falten. Devuelve las fechas en conflicto.

    Es idempotente: UNIQUE (turno_fijo_id, fecha_turno_fijo) evita duplicados y
    no "revive" una fecha en la que el equipo avisó que no va.
    """
    cancha = bloquear_cancha(db, complejo.id, fijo.cancha_id)
    expirar_vencidas(db, cancha.id)
    tarifas = tarifas_de(db, complejo.id)
    ya_generadas = set(db.scalars(select(Reserva.fecha_turno_fijo).where(Reserva.turno_fijo_id == fijo.id)))
    cerrados = set(db.scalars(select(DiaBloqueado.fecha).where(DiaBloqueado.complejo_id == complejo.id)))
    conflictos = []
    for fecha in fechas_de(complejo, fijo):
        if fecha in ya_generadas or fecha in cerrados:
            continue
        total = fijo.precio_por_turno
        if total is None:
            total = calcular_precio(cancha, tarifas, fecha, fijo.hora_inicio)
        creada = db.execute(insert(Reserva).values(
            complejo_id=complejo.id, cancha_id=cancha.id, origen="fijo", turno_fijo_id=fijo.id,
            fecha_turno_fijo=fecha, cliente_nombre=fijo.equipo, cliente_telefono=fijo.cliente_telefono,
            cliente_email=fijo.cliente_email, fecha=fecha, hora_inicio=fijo.hora_inicio, hora_fin=fijo.hora_fin,
            precio_total=total, sena_monto=sena_de(total), metodo_pago="efectivo", estado="confirmado",
            confirmado_en=func.now(), token_hash=fijo.token_hash,
        ).on_conflict_do_nothing().returning(Reserva.id)).first()
        if creada is None:
            conflictos.append(fecha)
    return conflictos


def obtener_fijo(db: Session, complejo_id: UUID, fijo_id: UUID) -> TurnoFijo:
    fijo = db.scalar(select(TurnoFijo).where(TurnoFijo.id == fijo_id, TurnoFijo.complejo_id == complejo_id))
    if fijo is None:
        raise no_encontrado("Turno fijo")
    return fijo


def _en_termino(complejo: Complejo, reserva: Reserva) -> bool:
    falta = inicio_local(complejo, reserva.fecha, reserva.hora_inicio) - ahora_local(complejo)
    return falta >= timedelta(hours=complejo.horas_aviso_fijos)


def avisar_ausencia(db: Session, complejo: Complejo, fijo: TurnoFijo, fecha: date) -> Reserva:
    """Libera UNA fecha. Con menos de 48 h queda fuera de término (se retiene la seña)."""
    reserva_id = db.scalar(select(Reserva.id).where(
        Reserva.turno_fijo_id == fijo.id, Reserva.complejo_id == complejo.id, Reserva.fecha == fecha,
        Reserva.estado.in_(ESTADOS_VIVOS)))
    if reserva_id is None:
        raise no_encontrado("Fecha del turno fijo")
    reserva = bloquear_reserva(db, complejo.id, reserva_id)
    if inicio_local(complejo, reserva.fecha, reserva.hora_inicio) <= ahora_local(complejo):
        raise ErrorNegocio("horario_pasado", "Ese turno ya se jugó")
    en_termino = _en_termino(complejo, reserva)
    cancelar(db, reserva, "El equipo avisó que no asiste. " + (
        "Aviso en término." if en_termino
        else f"Aviso con menos de {complejo.horas_aviso_fijos} h: corresponde retener la seña."))
    reserva.cancelacion_fuera_de_termino = not en_termino
    return reserva


def dar_de_baja(db: Session, complejo: Complejo, fijo: TurnoFijo) -> dict:
    fijo.activo = False
    canceladas = fuera_de_termino = 0
    ids = list(db.scalars(select(Reserva.id).where(
        Reserva.turno_fijo_id == fijo.id, Reserva.estado.in_(ESTADOS_VIVOS),
        Reserva.fecha >= ahora_local(complejo).date()).order_by(Reserva.fecha)))
    for reserva_id in ids:
        reserva = bloquear_reserva(db, complejo.id, reserva_id)
        if (reserva.estado not in ESTADOS_VIVOS
                or inicio_local(complejo, reserva.fecha, reserva.hora_inicio) <= ahora_local(complejo)):
            continue
        reserva.cancelacion_fuera_de_termino = not _en_termino(complejo, reserva)
        cancelar(db, reserva, "El turno fijo se dio de baja.")
        canceladas += 1
        fuera_de_termino += reserva.cancelacion_fuera_de_termino
    return {"canceladas": canceladas, "fuera_de_termino": fuera_de_termino}


def generar_todos(db: Session) -> None:
    filas = db.execute(select(TurnoFijo, Complejo).join(Complejo, Complejo.id == TurnoFijo.complejo_id)
                       .where(TurnoFijo.activo, Complejo.activo).order_by(TurnoFijo.cancha_id)).all()
    for fijo, complejo in filas:
        generar_reservas(db, complejo, fijo)
