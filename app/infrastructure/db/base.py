"""Base declarativa dos models e tipos de coluna reutilizáveis."""
from datetime import datetime
from decimal import Decimal
from enum import Enum as PyEnum

from sqlalchemy import BigInteger, DateTime, Enum, MetaData, Numeric, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Nomes previsíveis para constraints e índices: as migrations ficam estáveis
# e os erros do banco apontam exatamente qual regra foi violada.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# --- Tipos reutilizáveis -------------------------------------------------------

Dinheiro = Numeric(10, 2)


def pg_enum(enum_cls: type[PyEnum], nome: str) -> Enum:
    """ENUM nativo do PostgreSQL a partir de um enum do domínio (valores = nomes)."""
    return Enum(enum_cls, name=nome, values_callable=lambda e: [m.value for m in e])


def pk() -> Mapped[int]:
    return mapped_column(BigInteger, primary_key=True)


def criado_em() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def atualizado_em() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


__all__ = ["Base", "Dinheiro", "pg_enum", "pk", "criado_em", "atualizado_em", "Decimal"]
