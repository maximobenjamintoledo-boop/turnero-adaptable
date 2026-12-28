from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import BigInteger, FetchedValue, ForeignKey, Identity, SmallInteger, func
from sqlalchemy.dialects.postgresql import TSRANGE, Range
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Creado, Dinero, UUIDpk

ESTADOS_VIVOS = ("pendiente_pago", "confirmado")


class TurnoFijo(Base):
    __tablename__ = "turnos_fijos"

    id: Mapped[UUIDpk]
    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"))
    cancha_id: Mapped[UUID] = mapped_column(ForeignKey("canchas.id"))
    equipo: Mapped[str]
    cliente_nombre: Mapped[str]
    cliente_telefono: Mapped[str]
    cliente_email: Mapped[str | None]
    dia_semana: Mapped[int] = mapped_column(SmallInteger)
    hora_inicio: Mapped[time]
    hora_fin: Mapped[time]
    precio_por_turno: Mapped[Dinero | None]
    fecha_desde: Mapped[date]
    token_hash: Mapped[str]
    activo: Mapped[bool] = mapped_column(default=True)
    creado_en: Mapped[Creado]


class Reserva(Base):
    __tablename__ = "reservas"

    id: Mapped[UUIDpk]
    numero: Mapped[int] = mapped_column(BigInteger, Identity(always=True))
    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"))
    cancha_id: Mapped[UUID] = mapped_column(ForeignKey("canchas.id"))
    origen: Mapped[str] = mapped_column(default="online")
    turno_fijo_id: Mapped[UUID | None] = mapped_column(ForeignKey("turnos_fijos.id"))
    fecha_turno_fijo: Mapped[date | None]
    cliente_nombre: Mapped[str]
    cliente_telefono: Mapped[str] = mapped_column(default="")
    cliente_email: Mapped[str | None]
    cliente_documento: Mapped[str | None]
    fecha: Mapped[date]
    hora_inicio: Mapped[time]
    hora_fin: Mapped[time]
    # La calcula PostgreSQL a partir de fecha y horas
    periodo: Mapped[Range[datetime]] = mapped_column(
        TSRANGE, server_default=FetchedValue(), server_onupdate=FetchedValue(), deferred=True
    )
    precio_total: Mapped[Dinero]
    sena_monto: Mapped[Dinero]
    monto_abonado: Mapped[Dinero] = mapped_column(default=Decimal(0))
    metodo_pago: Mapped[str | None]
    estado: Mapped[str] = mapped_column(default="pendiente_pago")
    expira_en: Mapped[datetime | None]
    confirmado_en: Mapped[datetime | None]
    cancelacion_fuera_de_termino: Mapped[bool] = mapped_column(default=False)
    token_hash: Mapped[str | None]
    mp_preferencia_id: Mapped[str | None]
    mp_init_point: Mapped[str | None]
    email_estado: Mapped[str] = mapped_column(default="no_aplica")
    email_intentos: Mapped[int] = mapped_column(SmallInteger, default=0)
    email_proximo_intento: Mapped[datetime] = mapped_column(server_default=func.now())
    creado_en: Mapped[Creado]

    @property
    def codigo(self) -> str:
        return f"RES-{self.numero}"

    @property
    def saldo_restante(self) -> Decimal:
        return max(self.precio_total - self.monto_abonado, Decimal(0))


class Pago(Base):
    __tablename__ = "pagos"

    id: Mapped[UUIDpk]
    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"))
    reserva_id: Mapped[UUID] = mapped_column(ForeignKey("reservas.id"))
    mp_payment_id: Mapped[str]
    monto: Mapped[Dinero]
    estado: Mapped[str]
    estado_mp: Mapped[str]
    detalle: Mapped[str] = mapped_column(default="")
    creado_en: Mapped[Creado]
    actualizado_en: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class MensajeChat(Base):
    __tablename__ = "mensajes_chat"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"))
    reserva_id: Mapped[UUID] = mapped_column(ForeignKey("reservas.id"))
    remitente: Mapped[str]
    tipo: Mapped[str] = mapped_column(default="texto")
    texto: Mapped[str]
    leido: Mapped[bool] = mapped_column(default=False)
    creado_en: Mapped[Creado]
