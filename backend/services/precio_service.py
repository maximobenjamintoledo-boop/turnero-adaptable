"""Precio de un turno según las tarifas dinámicas del complejo.

Los recargos se SUMAN (nocturno 20% + fin de semana 15% = 35%), igual que
computeSlotPrice() en el frontend. El total se redondea a $100 y la seña es
exactamente la mitad.
"""
from datetime import date, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from ..models import Cancha, TarifaDinamica

CIEN = Decimal(100)


def dia_semana(fecha: date) -> int:
    """0=domingo ... 6=sábado, como JavaScript y EXTRACT(DOW) de PostgreSQL."""
    return (fecha.weekday() + 1) % 7


def _aplica(t: TarifaDinamica, cancha: Cancha, fecha: date, hora: time) -> bool:
    if t.cancha_id and t.cancha_id != cancha.id:
        return False
    if t.tipo_cancha and t.tipo_cancha != cancha.tipo:
        return False
    if t.fecha and t.fecha != fecha:
        return False
    if t.dias_semana and dia_semana(fecha) not in t.dias_semana:
        return False
    if t.hora_desde is not None:
        if t.hora_desde < t.hora_hasta:
            return t.hora_desde <= hora < t.hora_hasta
        return hora >= t.hora_desde or hora < t.hora_hasta  # cruza medianoche
    return True


def sena_de(total: Decimal) -> Decimal:
    return (total / 2).quantize(Decimal("0.01"), ROUND_HALF_UP)


def calcular_precio(cancha: Cancha, tarifas: Iterable[TarifaDinamica], fecha: date, hora: time) -> Decimal:
    aplicables = [t for t in tarifas if _aplica(t, cancha, fecha, hora)]
    fijos = [t for t in aplicables if t.tipo_ajuste == "precio_fijo"]
    base = max(fijos, key=lambda t: t.prioridad).valor if fijos else cancha.precio_base
    porcentaje = sum((t.valor for t in aplicables if t.tipo_ajuste == "porcentaje"), Decimal(0))
    monto = sum((t.valor for t in aplicables if t.tipo_ajuste == "monto"), Decimal(0))
    total = base * (1 + porcentaje / CIEN) + monto
    return max((total / CIEN).quantize(Decimal(1), ROUND_HALF_UP) * CIEN, Decimal(0))
