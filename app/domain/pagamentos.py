"""Pagamento desacoplado: o domínio define o CONTRATO do gateway externo, não a implementação.

A Raízes do Nordeste não processa pagamentos: só solicita, recebe a resposta e registra.
Qualquer gateway real (ou o mock usado no projeto) implementa esta interface, e o caso de uso
não muda ao trocar um pelo outro.
"""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol

from app.domain.enums import StatusPagamento

LIMITE_RECUSAS = 3  # na 3ª recusa o pedido é cancelado e o estoque devolvido (decisão D08)


@dataclass(frozen=True)
class SolicitacaoPagamento:
    pedido_id: int
    valor: Decimal           # sempre o total do pedido (RN10)
    token_pagamento: str
    idempotency_key: str

    def como_payload(self) -> dict[str, Any]:
        """O que é enviado ao gateway (gravado em pagamentos.payload_enviado)."""
        return {"pedidoId": self.pedido_id, "valor": str(self.valor),
                "tokenPagamento": self.token_pagamento, "idempotencyKey": self.idempotency_key}


@dataclass(frozen=True)
class RespostaGateway:
    status: StatusPagamento                   # APROVADO ou RECUSADO
    transacao_id: str
    motivo_recusa: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)  # resposta bruta (payload_recebido)


class FalhaGateway(Exception):
    """Timeout ou indisponibilidade do gateway: o resultado do pagamento é desconhecido."""


class PaymentGateway(Protocol):
    def cobrar(self, solicitacao: SolicitacaoPagamento) -> RespostaGateway:
        """Solicita a cobrança. Lança FalhaGateway em caso de timeout ou indisponibilidade."""
        ...
