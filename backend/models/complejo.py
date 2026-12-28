from datetime import date, datetime, time
from uuid import UUID

from sqlalchemy import ForeignKey, SmallInteger, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Creado, UUIDpk


class Complejo(Base):
    __tablename__ = "complejos"

    id: Mapped[UUIDpk]
    slug: Mapped[str]
    nombre: Mapped[str]
    descripcion: Mapped[str] = mapped_column(default="")
    direccion: Mapped[str] = mapped_column(default="")
    telefono: Mapped[str] = mapped_column(default="")
    email_contacto: Mapped[str | None]
    servicios: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    logo_url: Mapped[str | None]
    color_primario: Mapped[str] = mapped_column(default="#0f9d6e")
    color_secundario: Mapped[str] = mapped_column(default="#0f2922")
    tema: Mapped[str] = mapped_column(default="light")
    zona_horaria: Mapped[str] = mapped_column(default="America/Argentina/Buenos_Aires")
    hora_apertura: Mapped[time] = mapped_column(default=time(14))
    hora_cierre: Mapped[time] = mapped_column(default=time(23))
    duracion_turno_min: Mapped[int] = mapped_column(SmallInteger, default=60)
    dias_anticipacion_max: Mapped[int] = mapped_column(SmallInteger, default=30)
    acepta_pasarela: Mapped[bool] = mapped_column(default=True)
    acepta_efectivo: Mapped[bool] = mapped_column(default=True)
    horas_aviso_fijos: Mapped[int] = mapped_column(SmallInteger, default=48)
    activo: Mapped[bool] = mapped_column(default=True)
    creado_en: Mapped[Creado]


class CredencialesPago(Base):
    """Credenciales de Mercado Pago del complejo, cifradas. Nunca se serializan."""

    __tablename__ = "credenciales_pago"

    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"), primary_key=True)
    mp_access_token_cifrado: Mapped[str]
    mp_webhook_secret_cifrado: Mapped[str]
    actualizado_en: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class CredencialesGmail(Base):
    """Credenciales OAuth 2.0 de Gmail por complejo. El refresh_token va cifrado."""

    __tablename__ = "credenciales_gmail"

    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"), primary_key=True)
    email: Mapped[str]
    refresh_token_cifrado: Mapped[str]
    actualizado_en: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class DiaBloqueado(Base):
    __tablename__ = "dias_bloqueados"

    id: Mapped[UUIDpk]
    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"))
    fecha: Mapped[date]
    motivo: Mapped[str] = mapped_column(default="")
