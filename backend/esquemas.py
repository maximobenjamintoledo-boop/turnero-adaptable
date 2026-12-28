"""Validación de los cuerpos JSON (Pydantic)."""
from datetime import date, time
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import (AfterValidator, BaseModel, ConfigDict, EmailStr, Field, HttpUrl, SecretStr,
                      StringConstraints, field_validator, model_validator)


def _imprimible(v: str) -> str:
    if not v.isprintable():
        raise ValueError("contiene caracteres no permitidos")
    return v


def _telefono(v: str) -> str:
    digitos = "".join(c for c in v if c.isdigit())
    if not 8 <= len(digitos) <= 15:
        raise ValueError("teléfono inválido")
    return digitos


def _documento(v: str) -> str:
    limpio = "".join(c for c in v if c.isalnum()).upper()
    if not 6 <= len(limpio) <= 15:
        raise ValueError("documento inválido")
    return limpio


def _hora(v: time) -> time:
    if v.tzinfo or v.second or v.microsecond:
        raise ValueError("usar formato HH:MM")
    return v


def Texto(maximo: int, minimo: int = 1):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=minimo, max_length=maximo),
                     AfterValidator(_imprimible)]


Email = Annotated[EmailStr, AfterValidator(str.lower)]
Telefono = Annotated[str, AfterValidator(_telefono)]
Documento = Annotated[str, AfterValidator(_documento)]
Hora = Annotated[time, AfterValidator(_hora)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Tipo = Literal["F5", "F7", "F11"]
Precio = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Password = Annotated[SecretStr, Field(min_length=10, max_length=128)]


class Esquema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EsquemaParcial(Esquema):
    """Para PATCH: se puede omitir un campo, pero null solo donde tiene sentido."""
    _anulables: frozenset[str] = frozenset()

    @model_validator(mode="after")
    def _sin_nulos(self):
        for campo in self.model_fields_set - self._anulables:
            if getattr(self, campo) is None:
                raise ValueError(f"{campo} no puede ser null")
        return self


class Login(Esquema):
    slug: str
    email: Email
    password: SecretStr


class NuevoUsuario(Esquema):
    email: Email
    nombre: Texto(80, 2)
    password: Password
    rol: Literal["dueno", "empleado"] = "empleado"


class NuevaReserva(Esquema):
    cancha_id: UUID
    fecha: date
    hora_inicio: Hora
    nombre: Texto(80, 3)
    telefono: Telefono
    email: Email
    documento: Documento
    metodo_pago: Literal["pasarela", "efectivo"]


class ReservaManual(Esquema):
    cancha_id: UUID
    fecha: date
    hora_inicio: Hora
    bloqueo: bool = False
    nombre: Texto(80)  # cliente, o motivo del bloqueo
    telefono: Telefono | None = None
    email: Email | None = None
    documento: Documento | None = None
    sena_recibida: bool = False


class Aprobacion(Esquema):
    condicion: Literal["sena_recibida", "paga_al_llegar"]


class Cancelacion(Esquema):
    motivo: Texto(300) = "El complejo canceló el turno."
    reembolsar: bool = False


class Reprogramacion(Esquema):
    fecha: date
    hora_inicio: Hora
    cancha_id: UUID | None = None


class NuevoMensaje(Esquema):
    texto: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    tipo: Literal["texto", "cancelacion", "reprogramacion"] = "texto"


class NuevaCancha(Esquema):
    nombre: Texto(60)
    tipo: Tipo
    superficie: Texto(60, 0) = ""
    techada: bool = False
    precio_base: Precio


class CambiosCancha(EsquemaParcial):
    nombre: Texto(60) | None = None
    tipo: Tipo | None = None
    superficie: Texto(60, 0) | None = None
    techada: bool | None = None
    precio_base: Precio | None = None
    activa: bool | None = None


class NuevaTarifa(Esquema):
    nombre: Texto(60)
    cancha_id: UUID | None = None
    tipo_cancha: Tipo | None = None
    dias_semana: Annotated[list[Annotated[int, Field(ge=0, le=6)]], Field(min_length=1, max_length=7)] | None = None
    fecha: date | None = None
    hora_desde: Hora | None = None
    hora_hasta: Hora | None = None
    tipo_ajuste: Literal["porcentaje", "monto", "precio_fijo"]
    valor: Annotated[Decimal, Field(max_digits=10, decimal_places=2)]
    prioridad: Annotated[int, Field(ge=0, le=100)] = 0

    @model_validator(mode="after")
    def _coherente(self):
        if (self.hora_desde is None) != (self.hora_hasta is None):
            raise ValueError("hora_desde y hora_hasta van juntas")
        if self.tipo_ajuste == "precio_fijo" and self.valor < 0:
            raise ValueError("un precio fijo no puede ser negativo")
        return self


class NuevoDiaBloqueado(Esquema):
    fecha: date
    motivo: Texto(120, 0) = ""


class NuevoTurnoFijo(Esquema):
    cancha_id: UUID
    dia_semana: Annotated[int, Field(ge=0, le=6)]
    hora_inicio: Hora
    equipo: Texto(80)
    nombre: Texto(80)
    telefono: Telefono
    email: Email | None = None
    precio_por_turno: Precio | None = None
    fecha_desde: date | None = None


class Ausencia(Esquema):
    fecha: date


class CredencialesMP(Esquema):
    access_token: Annotated[SecretStr, Field(min_length=20, max_length=300)]
    webhook_secret: Annotated[SecretStr, Field(min_length=16, max_length=300)]


class CambiosComplejo(EsquemaParcial):
    _anulables = frozenset({"logo_url", "email_contacto"})

    nombre: Texto(80) | None = None
    descripcion: Texto(200, 0) | None = None
    direccion: Texto(160, 0) | None = None
    telefono: Texto(40, 0) | None = None
    email_contacto: Email | None = None
    servicios: Annotated[list[Texto(40)], Field(max_length=20)] | None = None
    logo_url: Annotated[HttpUrl, Field(max_length=500)] | None = None
    color_primario: Color | None = None
    color_secundario: Color | None = None
    tema: Literal["light", "dark"] | None = None
    zona_horaria: str | None = None
    hora_apertura: Hora | None = None
    hora_cierre: Hora | None = None
    duracion_turno_min: Annotated[int, Field(ge=30, le=180)] | None = None
    dias_anticipacion_max: Annotated[int, Field(ge=1, le=56)] | None = None
    acepta_pasarela: bool | None = None
    acepta_efectivo: bool | None = None
    horas_aviso_fijos: Annotated[int, Field(ge=0, le=336)] | None = None

    @field_validator("zona_horaria")
    @classmethod
    def _zona(cls, v):
        if v is not None and v not in available_timezones():
            raise ValueError("zona horaria desconocida")
        return v

    @field_validator("logo_url", mode="after")
    @classmethod
    def _logo_texto(cls, v):
        return str(v) if v is not None else None
