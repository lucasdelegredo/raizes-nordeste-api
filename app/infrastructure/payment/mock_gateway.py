"""Gateway de pagamento simulado (mock), com respostas determinísticas (RN09).

Imita os "tokens de teste" dos gateways reais, para que cada cenário possa ser reproduzido:

    tok_aprovado  → APROVADO
    tok_recusado  → RECUSADO (saldo insuficiente)
    tok_timeout   → falha do gateway (o resultado é desconhecido)
    outro valor   → RECUSADO (token inválido)

Trocar por um gateway real = escrever outra classe com o mesmo método `cobrar`
e mudar uma linha em app/api/deps.py. Nenhum caso de uso muda.
"""
import uuid

from app.domain.enums import StatusPagamento
from app.domain.pagamentos import FalhaGateway, RespostaGateway, SolicitacaoPagamento

TOKEN_APROVADO = "tok_aprovado"
TOKEN_RECUSADO = "tok_recusado"
TOKEN_TIMEOUT = "tok_timeout"


class MockPaymentGateway:
    nome = "mock"

    def cobrar(self, solicitacao: SolicitacaoPagamento) -> RespostaGateway:
        token = solicitacao.token_pagamento
        if token == TOKEN_TIMEOUT:
            raise FalhaGateway("Tempo de resposta do gateway esgotado (simulado).")

        transacao_id = f"mock_{uuid.uuid4().hex[:8]}"
        if token == TOKEN_APROVADO:
            status, motivo = StatusPagamento.APROVADO, None
        elif token == TOKEN_RECUSADO:
            status, motivo = StatusPagamento.RECUSADO, "Saldo insuficiente"
        else:
            status, motivo = StatusPagamento.RECUSADO, "Token de pagamento inválido"

        return RespostaGateway(
            status=status, transacao_id=transacao_id, motivo_recusa=motivo,
            payload={"gateway": self.nome, "transacaoId": transacao_id, "status": status.value,
                     "motivo": motivo, "valor": str(solicitacao.valor)},
        )
