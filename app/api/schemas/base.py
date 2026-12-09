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
    field: str | None
    issue: str


class ErroResponse(BaseModel):
    """Formato único de erro de toda a API (contrato, seção 4)."""
    error: str = Field(description="Código estável do erro, para tratamento por programa")
    message: str = Field(description="Mensagem legível em português")
    details: list[ErroDetalhe] = Field(default_factory=list, description="Problemas por campo (pode ser vazia)")
    timestamp: datetime = Field(description="Momento do erro, em UTC")
    path: str = Field(description="Rota chamada")
    requestId: str | None = Field(default=None, description="Mesmo valor do cabeçalho X-Request-Id")


# --- Exemplos de erro para o Swagger ---------------------------------------------------
# Cada status tem um exemplo coerente. Um endpoint pode trocar o exemplo de um status
# para mostrar o código específico dele (ex.: 409 EMAIL_JA_CADASTRADO no cadastro).

DESCRICOES = {
    400: "Requisição malformada (JSON inválido)",
    401: "Não autenticado: token ausente, inválido ou expirado",
    403: "Sem permissão para esta ação",
    404: "Recurso não encontrado",
    405: "Método não permitido",
    409: "Conflito com regra de negócio",
    422: "Erro de validação dos campos",
    502: "Gateway de pagamento indisponível",
}

EXEMPLOS_PADRAO: dict[int, dict] = {
    400: {"error": "REQUISICAO_MALFORMADA", "message": "O corpo da requisição não é um JSON válido."},
    401: {"error": "NAO_AUTENTICADO",
          "message": "Token de acesso ausente. Faça login e envie o cabeçalho Authorization."},
    403: {"error": "ACESSO_NEGADO", "message": "Esta ação exige o perfil ADMIN."},
    404: {"error": "RECURSO_NAO_ENCONTRADO", "message": "Recurso não encontrado."},
    409: {"error": "CONFLITO", "message": "A operação viola uma regra de negócio."},
    422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
          "details": [{"field": "nome", "issue": "Campo obrigatório"}]},
    502: {"error": "GATEWAY_INDISPONIVEL", "message": "O serviço de pagamento não respondeu. Tente novamente."},
}


def _exemplo(status: int, rota: str, sobrescrita: dict | None) -> dict:
    base = {**EXEMPLOS_PADRAO.get(status, {"error": "ERRO", "message": "Erro."}), **(sobrescrita or {})}
    return {
        "error": base["error"],
        "message": base["message"],
        "details": base.get("details", []),
        "timestamp": "2026-12-08T14:20:00Z",
        "path": rota,
        "requestId": "7f3c2a9e-5b1d-4c8e-9a2f-1d6e8b4c3a10",
    }


def respostas_erro(*codigos: int, rota: str, exemplos: dict[int, dict] | None = None) -> dict[int | str, dict]:
    """Documenta no Swagger os erros de um endpoint, com o schema padrão e um exemplo por status.

    Uso: responses=respostas_erro(401, 409, rota="/usuarios",
                                  exemplos={409: {"error": "EMAIL_JA_CADASTRADO", "message": "..."}})
    """
    exemplos = exemplos or {}
    return {
        c: {
            "model": ErroResponse,
            "description": DESCRICOES.get(c, "Erro"),
            "content": {"application/json": {"example": _exemplo(c, rota, exemplos.get(c))}},
        }
        for c in codigos
    }
