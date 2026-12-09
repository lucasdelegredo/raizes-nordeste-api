"""Contratos de pedidos (contrato da API, seção 5.7)."""
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.api.schemas.base import CamelModel
from app.api.schemas.paginacao import Dinheiro
from app.domain.enums import CanalPedido, StatusPedido


class ItemPedidoIn(CamelModel):
    produto_id: int = Field(gt=0, examples=[1])
    quantidade: int = Field(ge=1, le=99, examples=[2])


class PedidoCreate(CamelModel):
    """`total`, preços e qualquer outro campo enviado são ignorados: o back-end calcula (RN05)."""
    unidade_id: int = Field(gt=0, examples=[1])
    canal_pedido: CanalPedido = Field(description="Obrigatório (RN01). CLIENTE: APP, WEB, TOTEM, PICKUP. "
                                                  "ATENDENTE: BALCAO.", examples=["TOTEM"])
    itens: list[ItemPedidoIn] = Field(min_length=1, max_length=50)
    cliente_id: int | None = Field(default=None, gt=0, description="Opcional, só para ATENDENTE (RN04). "
                                                                   "Para CLIENTE é ignorado.", examples=[None])
    forma_pagamento: Literal["MOCK"] = Field(default="MOCK", examples=["MOCK"])

    model_config = CamelModel.model_config | {
        "json_schema_extra": {"examples": [{
            "unidadeId": 1, "canalPedido": "TOTEM",
            "itens": [{"produtoId": 1, "quantidade": 2}, {"produtoId": 6, "quantidade": 1}],
            "formaPagamento": "MOCK",
        }]}
    }


class ItemPedidoOut(CamelModel):
    produto_id: int = Field(examples=[1])
    nome: str = Field(examples=["Tapioca de carne de sol"])
    quantidade: int = Field(examples=[2])
    preco_unitario: Dinheiro = Field(examples=[15.9])
    subtotal: Dinheiro = Field(examples=[31.8])


class PedidoOut(CamelModel):
    id: int = Field(examples=[42])
    unidade_id: int = Field(examples=[1])
    cliente_id: int | None = Field(examples=[7])
    canal_pedido: CanalPedido = Field(examples=["TOTEM"])
    status: StatusPedido = Field(examples=["AGUARDANDO_PAGAMENTO"])
    itens: list[ItemPedidoOut]
    total: Dinheiro = Field(examples=[39.3])
    criado_em: datetime
    atualizado_em: datetime


class PedidoResumo(CamelModel):
    id: int = Field(examples=[42])
    unidade_id: int = Field(examples=[1])
    canal_pedido: CanalPedido = Field(examples=["TOTEM"])
    status: StatusPedido = Field(examples=["AGUARDANDO_PAGAMENTO"])
    total: Dinheiro = Field(examples=[39.3])
    quantidade_itens: int = Field(examples=[3])
    criado_em: datetime


class StatusUpdate(CamelModel):
    status: StatusPedido = Field(description="PAGO → EM_PREPARO e EM_PREPARO → PRONTO: COZINHA. "
                                             "PRONTO → ENTREGUE: ATENDENTE.", examples=["EM_PREPARO"])


class CancelamentoIn(CamelModel):
    motivo: str = Field(min_length=3, max_length=255, examples=["Cliente desistiu"])
