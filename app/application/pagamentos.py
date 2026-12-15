"""Caso de uso UC05: solicitar pagamento ao gateway externo (mock) e atualizar o pedido.

Fluxo (docs/casos-de-uso.md, seção 3.2):
  1. trava o pedido (FOR UPDATE) e confere o acesso;
  2. idempotência: chave já usada com resultado final → devolve o mesmo pagamento, sem nova cobrança;
  3. pedido precisa estar AGUARDANDO_PAGAMENTO;
  4. registra a tentativa (PENDENTE) e chama o gateway com o TOTAL DO PEDIDO;
  5. APROVADO → pedido PAGO | RECUSADO → conta a recusa; na 3ª, cancela e devolve o estoque |
     falha do gateway → pagamento ERRO, pedido intacto, 502;
  6. auditoria de tudo, na mesma transação.
"""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.application.pedidos import cancelar_e_devolver_estoque, verificar_acesso
from app.domain.enums import StatusPagamento, StatusPedido
from app.domain.exceptions import Detalhe, GatewayIndisponivel, NaoEncontrado, RegraDeNegocio
from app.domain.pagamentos import LIMITE_RECUSAS, FalhaGateway, PaymentGateway, SolicitacaoPagamento
from app.infrastructure.audit import auditoria
from app.infrastructure.db.models import Pagamento, Pedido, Usuario
from app.infrastructure.db.repositories import pagamentos as repo
from app.infrastructure.db.repositories import pedidos as repo_pedidos

FINAIS = {StatusPagamento.APROVADO, StatusPagamento.RECUSADO}


@dataclass
class ResultadoPagamento:
    pagamento: Pagamento
    pedido: Pedido
    repetido: bool            # True = repetição idempotente (nenhuma cobrança nova)
    mensagem: str

    @property
    def tentativas_restantes(self) -> int:
        return max(0, LIMITE_RECUSAS - self.pedido.tentativas_recusadas)


def _mensagem(pagamento: Pagamento, pedido: Pedido) -> str:
    if pagamento.status == StatusPagamento.APROVADO:
        return "Pagamento aprovado."
    if pedido.status == StatusPedido.CANCELADO:
        return "Pagamento recusado. Limite de tentativas atingido; o pedido foi cancelado."
    return f"Pagamento recusado: {(pagamento.motivo_recusa or 'motivo não informado').lower()}. " \
           f"Você pode tentar novamente."


def solicitar_pagamento(db: Session, gateway: PaymentGateway, usuario: Usuario, pedido_id: int,
                        token_pagamento: str, idempotency_key: str,
                        request_id: str | None = None) -> ResultadoPagamento:
    # 1. Trava o pedido: pagamentos simultâneos do mesmo pedido são processados um de cada vez.
    pedido = repo_pedidos.buscar_pedido(db, pedido_id, travar=True)
    if pedido is None:
        raise NaoEncontrado("PEDIDO_NAO_ENCONTRADO", f"Pedido {pedido_id} não encontrado.",
                            [Detalhe("pedidoId", f"Pedido {pedido_id} não existe")])
    verificar_acesso(usuario, pedido)

    # 2. Idempotência (RN08)
    pagamento = repo.buscar_por_chave(db, idempotency_key)
    if pagamento is not None:
        if pagamento.pedido_id != pedido.id:
            raise RegraDeNegocio("IDEMPOTENCY_KEY_CONFLITO",
                                 "Esta Idempotency-Key já foi usada para outro pedido.",
                                 [Detalhe("Idempotency-Key", "Gere uma nova chave para cada pagamento")])
        if pagamento.status in FINAIS:
            db.rollback()  # nada a gravar: libera a trava
            return ResultadoPagamento(pagamento, pedido, repetido=True, mensagem=_mensagem(pagamento, pedido))
        # ERRO ou PENDENTE: o resultado anterior é desconhecido, então a tentativa é reprocessada.

    # 3. Estado do pedido
    if pedido.status != StatusPedido.AGUARDANDO_PAGAMENTO:
        raise RegraDeNegocio("PEDIDO_NAO_AGUARDA_PAGAMENTO",
                             f"O pedido está {pedido.status.value} e não aguarda pagamento.")

    # 4. Registra a tentativa e chama o gateway com o total calculado pela API (RN10)
    solicitacao = SolicitacaoPagamento(pedido.id, pedido.total, token_pagamento, idempotency_key)
    if pagamento is None:
        pagamento = Pagamento(pedido_id=pedido.id, idempotency_key=idempotency_key, valor=pedido.total,
                              status=StatusPagamento.PENDENTE, payload_enviado=solicitacao.como_payload())
        db.add(pagamento)
    else:
        pagamento.status, pagamento.payload_enviado = StatusPagamento.PENDENTE, solicitacao.como_payload()
    db.flush()

    try:
        resposta = gateway.cobrar(solicitacao)
    except FalhaGateway as falha:
        # 5c. Resultado desconhecido: registra o erro, NÃO mexe no pedido e permite repetir com a mesma chave.
        pagamento.status = StatusPagamento.ERRO
        pagamento.payload_recebido = {"erro": str(falha)}
        auditoria.registrar(db, acao="PAGAMENTO_ERRO", entidade="pagamento", entidade_id=pagamento.id,
                            usuario_id=usuario.id, depois={"pedidoId": pedido.id, "erro": str(falha)},
                            request_id=request_id)
        db.commit()
        raise GatewayIndisponivel(
            "GATEWAY_INDISPONIVEL",
            "O serviço de pagamento não respondeu. O pedido continua aguardando pagamento; "
            "tente novamente com a mesma Idempotency-Key.",
        ) from None

    pagamento.status = resposta.status
    pagamento.gateway_transacao_id = resposta.transacao_id
    pagamento.motivo_recusa = resposta.motivo_recusa
    pagamento.payload_recebido = resposta.payload
    dados_pagamento = {"pedidoId": pedido.id, "valor": str(pagamento.valor),
                       "status": resposta.status.value, "transacaoId": resposta.transacao_id}

    if resposta.status == StatusPagamento.APROVADO:
        # 5a. Aprovado → pedido PAGO
        auditoria.registrar(db, acao="PAGAMENTO_APROVADO", entidade="pagamento", entidade_id=pagamento.id,
                            usuario_id=usuario.id, depois=dados_pagamento, request_id=request_id)
        auditoria.registrar(db, acao="STATUS_ALTERADO", entidade="pedido", entidade_id=pedido.id,
                            usuario_id=usuario.id, antes={"status": pedido.status.value},
                            depois={"status": StatusPedido.PAGO.value, "origem": "pagamento aprovado"},
                            request_id=request_id)
        pedido.status = StatusPedido.PAGO
        # Fidelidade (crédito de pontos): documentada como proposta nesta entrega.
    else:
        # 5b. Recusado → conta a tentativa; na 3ª, o sistema cancela e devolve o estoque (RN07)
        pedido.tentativas_recusadas += 1
        auditoria.registrar(db, acao="PAGAMENTO_RECUSADO", entidade="pagamento", entidade_id=pagamento.id,
                            usuario_id=usuario.id,
                            depois={**dados_pagamento, "motivo": resposta.motivo_recusa,
                                    "tentativa": pedido.tentativas_recusadas},
                            request_id=request_id)
        if pedido.tentativas_recusadas >= LIMITE_RECUSAS:
            cancelar_e_devolver_estoque(db, pedido, usuario_id=None,
                                        motivo=f"Limite de {LIMITE_RECUSAS} pagamentos recusados",
                                        request_id=request_id)

    db.commit()
    db.refresh(pagamento)
    db.refresh(pedido)
    return ResultadoPagamento(pagamento, pedido, repetido=False, mensagem=_mensagem(pagamento, pedido))


def obter_pagamento(db: Session, usuario: Usuario, pagamento_id: int) -> Pagamento:
    pagamento = repo.buscar_por_id(db, pagamento_id)
    if pagamento is None:
        raise NaoEncontrado("RECURSO_NAO_ENCONTRADO", f"Pagamento {pagamento_id} não encontrado.")
    verificar_acesso(usuario, pagamento.pedido)
    return pagamento


def listar_pagamentos_do_pedido(db: Session, usuario: Usuario, pedido_id: int) -> list[Pagamento]:
    pedido = repo_pedidos.buscar_pedido(db, pedido_id)
    if pedido is None:
        raise NaoEncontrado("PEDIDO_NAO_ENCONTRADO", f"Pedido {pedido_id} não encontrado.")
    verificar_acesso(usuario, pedido)
    return repo.listar_do_pedido(db, pedido_id)
