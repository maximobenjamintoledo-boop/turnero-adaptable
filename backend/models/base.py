from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Numeric, func
from sqlalchemy.orm import DeclarativeBase, mapped_column

UUIDpk = Annotated[UUID, mapped_column(primary_key=True, default=uuid4)]
Dinero = Annotated[Decimal, mapped_column(Numeric(12, 2))]
Creado = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.now())]


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}
