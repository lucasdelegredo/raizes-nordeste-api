"""Paginação padrão de todas as listagens (contrato, seção 3)."""
import math
from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel, Field, PlainSerializer

# Valores monetários saem como número JSON (31.8), não como texto ("31.80").
Dinheiro = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float, when_used="json")]


T = TypeVar("T")


class Pagina(BaseModel, Generic[T]):
    items: list[T]
    page: int = Field(examples=[1])
    limit: int = Field(examples=[10])
    totalItems: int = Field(examples=[57])
    totalPages: int = Field(examples=[6])

    @classmethod
    def montar(cls, itens: list, total: int, page: int, limit: int) -> "Pagina[T]":
        return cls(items=itens, page=page, limit=limit, totalItems=total,
                   totalPages=math.ceil(total / limit) if total else 0)


PageParam = Annotated[int, Query(ge=1, description="Página (começa em 1)")]
LimitParam = Annotated[int, Query(ge=1, le=100, description="Itens por página (máx. 100)")]
