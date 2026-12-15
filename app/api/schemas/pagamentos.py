"""Contratos de pagamento (contrato da API, seção 5.8).
Os payloads trocados com o gateway ficam no banco para auditoria e NÃO são expostos ao cliente."""
from datetime import datetime

from pydantic import Field

from app.api.schemas.base import CamelModel
from app.api.schemas.paginacao import Dinheiro
from app.domain.enums import StatusPagamento, StatusPedido


class PagamentoCreate(CamelModel):
    pedido_id: int = Field(gt=0, examples=[1])
    token_pagamento: str = Field(
        min_length=1, max_length=64,
        description="Mock: `tok_aprovado` → aprovado · `tok_recusado` → recusado · "
                    "`tok_timeout` → falha do gateway (502) · outro valor → recusado.",
        examples=["tok_aprovado"],
    )


class PagamentoOut(CamelModel):
    id: int = Field(examples=[7])
    pedido_id: int = Field(examples=[1])
    status: StatusPagamento = Field(examples=["APROVADO"])
    valor: Dinheiro = Field(examples=[39.3])
    gateway_transacao_id: str | None = Field(examples=["mock_9f2c7a1e"])
    motivo_recusa: str | None = Field(examples=[None])
    criado_em: datetime


class PagamentoResultado(PagamentoOut):
    status_pedido: StatusPedido = Field(examples=["PAGO"])
    tentativas_restantes: int = Field(description="Recusas que ainda podem acontecer antes do cancelamento",
                                      examples=[3])
    mensagem: str = Field(examples=["Pagamento aprovado."])
