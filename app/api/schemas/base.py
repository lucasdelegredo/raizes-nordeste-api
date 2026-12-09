"""Bases dos schemas: JSON em camelCase na API, snake_case no Python."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Todo schema da API herda daqui: aceita e devolve campos em camelCase."""
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,  # permite montar a resposta direto do model ORM
    )


class ErroDetalhe(BaseModel):
    field: str | None = Field(examples=["canalPedido"])
    issue: str = Field(examples=["Campo obrigatório"])


class ErroResponse(BaseModel):
    """Formato único de erro de toda a API (contrato, seção 4)."""
    error: str = Field(examples=["VALIDACAO"])
    message: str = Field(examples=["Um ou mais campos são inválidos."])
    details: list[ErroDetalhe] = Field(default_factory=list)
    timestamp: datetime
    path: str = Field(examples=["/pedidos"])
    requestId: str | None = Field(default=None, examples=["7f3c2a9e-5b1d-4c8e-9a2f-1d6e8b4c3a10"])


def respostas_erro(*codigos: int) -> dict[int | str, dict]:
    """Documenta no Swagger os status de erro de um endpoint com o schema padrão."""
    descricoes = {
        400: "Requisição malformada", 401: "Não autenticado", 403: "Sem permissão",
        404: "Não encontrado", 409: "Conflito com regra de negócio", 422: "Erro de validação",
        502: "Gateway de pagamento indisponível",
    }
    return {c: {"model": ErroResponse, "description": descricoes.get(c, "Erro")} for c in codigos}
