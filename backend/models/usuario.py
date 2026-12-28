from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Creado, UUIDpk


class UsuarioAdmin(Base):
    __tablename__ = "usuarios_admin"

    id: Mapped[UUIDpk]
    complejo_id: Mapped[UUID] = mapped_column(ForeignKey("complejos.id"))
    email: Mapped[str]
    nombre: Mapped[str]
    password_hash: Mapped[str]
    rol: Mapped[str] = mapped_column(default="empleado")
    activo: Mapped[bool] = mapped_column(default=True)
    creado_en: Mapped[Creado]
