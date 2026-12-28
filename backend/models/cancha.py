from datetime import date, time
from uuid import UUID

from sqlalchemy import ForeignKey, SmallInteger
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Creado, Dinero, UUIDpk


class Cancha(Base):
    __tablename__ = "canchas"

    id: Mapped[UUIDpk]
    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"))
    nombre: Mapped[str]
    tipo: Mapped[str]
    superficie: Mapped[str] = mapped_column(default="")
    techada: Mapped[bool] = mapped_column(default=False)
    precio_base: Mapped[Dinero]
    activa: Mapped[bool] = mapped_column(default=True)
    creado_en: Mapped[Creado]


class TarifaDinamica(Base):
    __tablename__ = "tarifas_dinamicas"

    id: Mapped[UUIDpk]
    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"))
    cancha_id: Mapped[UUID | None] = mapped_column(ForeignKey("canchas.id"))
    tipo_cancha: Mapped[str | None]
    nombre: Mapped[str]
    dias_semana: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))
    fecha: Mapped[date | None]
    hora_desde: Mapped[time | None]
    hora_hasta: Mapped[time | None]
    tipo_ajuste: Mapped[str]
    valor: Mapped[Dinero]
    prioridad: Mapped[int] = mapped_column(SmallInteger, default=0)
    activa: Mapped[bool] = mapped_column(default=True)
