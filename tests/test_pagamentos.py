"""Pagamento mock — plano de testes: T09, T10, T14 (idempotência), T15 (gateway indisponível)
e o fluxo crítico completo: Pedido → Pagamento → Atualização de status."""
import uuid

import pytest
from sqlalchemy import select

from app.api.deps import get_gateway_pagamento
from app.domain.enums import StatusPagamento
from app.domain.pagamentos import RespostaGateway
from app.infrastructure.db.models import Estoque, Pagamento
from app.infrastructure.db.session import SessionLocal
from app.main import app
from tests.conftest import assert_erro_padrao

CLIENTE, CLIENTE2 = "cliente@raizes.com", "cliente2@raizes.com"
ATENDENTE_REC, ATENDENTE_FOR = "atendente.recife@raizes.com", "atendente.fortaleza@raizes.com"
COZINHA_REC, GERENTE_REC = "cozinha.recife@raizes.com", "gerente.recife@raizes.com"


def saldo(unidade_id: int, produto_id: int) -> int:
    with SessionLocal() as db:
        return db.scalar(select(Estoque.quantidade).where(Estoque.unidade_id == unidade_id,
                                                          Estoque.produto_id == produto_id))


def chave() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def pedido(client, auth):
    """Cria um pedido AGUARDANDO_PAGAMENTO e devolve o JSON."""
    def _criar(email=CLIENTE, unidade=3, itens=((1, 2), (6, 1)), canal="APP"):
        r = client.post("/pedidos", headers=auth(email), json={
            "unidadeId": unidade, "canalPedido": canal,
            "itens": [{"produtoId": p, "quantidade": q} for p, q in itens]})
        assert r.status_code == 201, r.text
        return r.json()
    return _criar


@pytest.fixture
def pagar(client, auth):
    def _pagar(pedido_id, token="tok_aprovado", email=CLIENTE, key=None):
        headers = {**auth(email), "Idempotency-Key": key or chave()}
        return client.post("/pagamentos", headers=headers, json={"pedidoId": pedido_id, "tokenPagamento": token})
    return _pagar


# --- T09 / T10 --------------------------------------------------------------------------

def test_t09_pagamento_aprovado_pedido_vira_pago(client, auth, pedido, pagar):
    p = pedido()
    r = pagar(p["id"], "tok_aprovado")

    assert r.status_code == 201, r.text
    corpo = r.json()
    assert corpo["status"] == "APROVADO"
    assert corpo["statusPedido"] == "PAGO"
    assert corpo["valor"] == p["total"]                       # cobra o total do pedido (RN10)
    assert corpo["gatewayTransacaoId"].startswith("mock_")
    assert corpo["mensagem"] == "Pagamento aprovado."
    assert client.get(f"/pedidos/{p['id']}", headers=auth(CLIENTE)).json()["status"] == "PAGO"


def test_t10_pagamento_recusado_status_e_mensagem_coerentes(client, auth, pedido, pagar):
    p = pedido()
    r = pagar(p["id"], "tok_recusado")

    assert r.status_code == 201
    corpo = r.json()
    assert corpo["status"] == "RECUSADO"
    assert corpo["motivoRecusa"] == "Saldo insuficiente"
    assert corpo["statusPedido"] == "AGUARDANDO_PAGAMENTO"   # pode tentar de novo
    assert corpo["tentativasRestantes"] == 2
    assert "Você pode tentar novamente" in corpo["mensagem"]


def test_token_desconhecido_e_recusado(pedido, pagar):
    corpo = pagar(pedido()["id"], "tok_qualquer").json()
    assert corpo["status"] == "RECUSADO" and corpo["motivoRecusa"] == "Token de pagamento inválido"


def test_recusa_depois_aprovacao(pedido, pagar):
    p = pedido()
    assert pagar(p["id"], "tok_recusado").json()["statusPedido"] == "AGUARDANDO_PAGAMENTO"
    corpo = pagar(p["id"], "tok_aprovado").json()
    assert corpo["status"] == "APROVADO" and corpo["statusPedido"] == "PAGO"


def test_terceira_recusa_cancela_pedido_e_devolve_estoque(client, auth, pedido, pagar):
    antes = saldo(3, 3)
    p = pedido(itens=((3, 4),))
    assert saldo(3, 3) == antes - 4

    pagar(p["id"], "tok_recusado")
    pagar(p["id"], "tok_recusado")
    terceira = pagar(p["id"], "tok_recusado").json()

    assert terceira["statusPedido"] == "CANCELADO"
    assert terceira["tentativasRestantes"] == 0
    assert "Limite de tentativas atingido" in terceira["mensagem"]
    assert saldo(3, 3) == antes                                         # estoque devolvido

    acoes = {a["acao"]: a for a in client.get(f"/auditoria?entidade=pedido&entidadeId={p['id']}",
                                              headers=auth(GERENTE_REC)).json()["items"]}
    assert acoes["PEDIDO_CANCELADO"]["usuarioId"] is None               # ação do sistema
    assert "Limite de 3" in acoes["PEDIDO_CANCELADO"]["dadosDepois"]["motivo"]

    # e depois disso não dá para pagar
    assert_erro_padrao(pagar(p["id"], "tok_aprovado"), 409, "PEDIDO_NAO_AGUARDA_PAGAMENTO")


# --- T14: idempotência ------------------------------------------------------------------

def test_t14_mesma_chave_devolve_o_mesmo_pagamento_sem_nova_cobranca(pedido, pagar):
    p, key = pedido(), chave()
    primeira = pagar(p["id"], "tok_aprovado", key=key)
    segunda = pagar(p["id"], "tok_aprovado", key=key)

    assert primeira.status_code == 201
    assert segunda.status_code == 200                                    # repetição
    assert segunda.json()["id"] == primeira.json()["id"]
    with SessionLocal() as db:
        assert db.query(Pagamento).filter(Pagamento.pedido_id == p["id"]).count() == 1


def test_mesma_chave_em_outro_pedido_409(pedido, pagar):
    key = chave()
    pagar(pedido()["id"], key=key)
    assert_erro_padrao(pagar(pedido()["id"], key=key), 409, "IDEMPOTENCY_KEY_CONFLITO")


def test_pagar_pedido_ja_pago_com_chave_nova_409(pedido, pagar):
    p = pedido()
    pagar(p["id"])
    assert_erro_padrao(pagar(p["id"]), 409, "PEDIDO_NAO_AGUARDA_PAGAMENTO")


# --- T15: gateway indisponível ----------------------------------------------------------

def test_t15_timeout_502_pedido_intacto_e_repeticao_com_a_mesma_chave(client, auth, pedido, pagar):
    p, key = pedido(), chave()
    r = pagar(p["id"], "tok_timeout", key=key)

    corpo = assert_erro_padrao(r, 502, "GATEWAY_INDISPONIVEL")
    assert "mesma Idempotency-Key" in corpo["message"]
    assert client.get(f"/pedidos/{p['id']}", headers=auth(CLIENTE)).json()["status"] == "AGUARDANDO_PAGAMENTO"
    with SessionLocal() as db:
        assert db.scalar(select(Pagamento.status).where(Pagamento.idempotency_key == key)) == StatusPagamento.ERRO

    # O resultado anterior era desconhecido: a mesma chave é reprocessada, no MESMO registro.
    nova = pagar(p["id"], "tok_aprovado", key=key)
    assert nova.status_code == 201 and nova.json()["statusPedido"] == "PAGO"
    with SessionLocal() as db:
        assert db.query(Pagamento).filter(Pagamento.pedido_id == p["id"]).count() == 1


# --- validação e permissões ----------------------------------------------------------------

def test_sem_idempotency_key_422(client, auth, pedido):
    r = client.post("/pagamentos", headers=auth(CLIENTE), json={"pedidoId": pedido()["id"], "tokenPagamento": "tok_aprovado"})
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "Idempotency-Key"


def test_sem_token_pagamento_422(client, auth, pedido):
    r = client.post("/pagamentos", headers={**auth(CLIENTE), "Idempotency-Key": chave()},
                    json={"pedidoId": pedido()["id"]})
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert {"field": "tokenPagamento", "issue": "Campo obrigatório"} in corpo["details"]


def test_pedido_inexistente_404(pagar):
    assert_erro_padrao(pagar(999999), 404, "PEDIDO_NAO_ENCONTRADO")


def test_pagar_pedido_de_outro_cliente_403(pedido, pagar):
    assert_erro_padrao(pagar(pedido(CLIENTE)["id"], email=CLIENTE2), 403, "ACESSO_NEGADO")


def test_atendente_paga_pedido_de_balcao_da_propria_unidade(pedido, pagar):
    p = pedido(ATENDENTE_REC, unidade=1, itens=((2, 1),), canal="BALCAO")
    assert pagar(p["id"], email=ATENDENTE_REC).json()["statusPedido"] == "PAGO"
    p2 = pedido(ATENDENTE_REC, unidade=1, itens=((2, 1),), canal="BALCAO")
    assert_erro_padrao(pagar(p2["id"], email=ATENDENTE_FOR), 403, "ACESSO_NEGADO")


def test_cozinha_nao_solicita_pagamento_403(pedido, pagar):
    p = pedido(ATENDENTE_REC, unidade=1, itens=((2, 1),), canal="BALCAO")
    assert_erro_padrao(pagar(p["id"], email=COZINHA_REC), 403, "ACESSO_NEGADO")


# --- consultas -------------------------------------------------------------------------

def test_consultas_de_pagamento_sem_payload_do_gateway(client, auth, pedido, pagar):
    p = pedido()
    pagar(p["id"], "tok_recusado")
    pago = pagar(p["id"], "tok_aprovado").json()

    lista = client.get(f"/pedidos/{p['id']}/pagamentos", headers=auth(CLIENTE)).json()
    assert [x["status"] for x in lista] == ["RECUSADO", "APROVADO"]

    detalhe = client.get(f"/pagamentos/{pago['id']}", headers=auth(CLIENTE))
    assert detalhe.status_code == 200
    assert not {"payloadEnviado", "payloadRecebido", "idempotencyKey"} & set(detalhe.json())
    assert_erro_padrao(client.get(f"/pagamentos/{pago['id']}", headers=auth(CLIENTE2)), 403, "ACESSO_NEGADO")


def test_tentativa_registrada_com_payloads_no_banco(pedido, pagar):
    p, key = pedido(), chave()
    pagar(p["id"], "tok_recusado", key=key)
    with SessionLocal() as db:
        pg = db.scalar(select(Pagamento).where(Pagamento.idempotency_key == key))
    assert pg.payload_enviado["valor"] == str(pg.valor)
    assert pg.payload_recebido["status"] == "RECUSADO"


def test_pagamentos_geram_auditoria(client, auth, pedido, pagar):
    p = pedido()
    pagar(p["id"], "tok_recusado")
    pago = pagar(p["id"], "tok_aprovado").json()

    acoes = [a["acao"] for a in client.get("/auditoria?entidade=pagamento&limit=100",
                                           headers=auth(GERENTE_REC)).json()["items"]
             if a["dadosDepois"]["pedidoId"] == p["id"]]
    assert "PAGAMENTO_RECUSADO" in acoes and "PAGAMENTO_APROVADO" in acoes
    status = client.get(f"/auditoria?entidade=pedido&entidadeId={p['id']}&acao=STATUS_ALTERADO",
                        headers=auth(GERENTE_REC)).json()["items"]
    assert status[0]["dadosAntes"] == {"status": "AGUARDANDO_PAGAMENTO"}
    assert status[0]["dadosDepois"]["status"] == "PAGO"
    assert pago["statusPedido"] == "PAGO"


# --- desacoplamento: trocar o gateway sem mudar o caso de uso -----------------------------

def test_gateway_pode_ser_trocado_sem_mudar_o_caso_de_uso(pedido, pagar):
    chamadas = []

    class GatewayFalso:
        def cobrar(self, solicitacao):
            chamadas.append(solicitacao)
            return RespostaGateway(status=StatusPagamento.APROVADO, transacao_id="outro_gw_123",
                                   payload={"gateway": "outro"})

    app.dependency_overrides[get_gateway_pagamento] = GatewayFalso
    try:
        p = pedido()
        corpo = pagar(p["id"], "qualquer-token").json()
    finally:
        app.dependency_overrides.pop(get_gateway_pagamento)

    assert corpo["gatewayTransacaoId"] == "outro_gw_123" and corpo["statusPedido"] == "PAGO"
    assert len(chamadas) == 1 and str(chamadas[0].valor) == f"{p['total']:.2f}"


# --- FLUXO CRÍTICO COMPLETO, SEM ATALHOS -------------------------------------------------

def test_fluxo_critico_completo_pedido_pagamento_preparo_entrega(client, auth, pagar):
    # 1. Atendente registra o pedido no balcão
    r = client.post("/pedidos", headers=auth(ATENDENTE_REC), json={
        "unidadeId": 1, "canalPedido": "BALCAO", "itens": [{"produtoId": 1, "quantidade": 1},
                                                           {"produtoId": 8, "quantidade": 2}]})
    assert r.status_code == 201
    p = r.json()
    assert p["status"] == "AGUARDANDO_PAGAMENTO" and p["total"] == 24.9   # 15,90 + 2 × 4,50

    # 2. Pagamento aprovado pelo gateway mock
    assert pagar(p["id"], "tok_aprovado", email=ATENDENTE_REC).json()["statusPedido"] == "PAGO"

    # 3. Cozinha prepara; 4. Atendente entrega
    for email, destino in [(COZINHA_REC, "EM_PREPARO"), (COZINHA_REC, "PRONTO"), (ATENDENTE_REC, "ENTREGUE")]:
        r = client.patch(f"/pedidos/{p['id']}/status", headers=auth(email), json={"status": destino})
        assert r.status_code == 200 and r.json()["status"] == destino

    # 5. A auditoria conta a história inteira do pedido
    historia = client.get(f"/auditoria?entidade=pedido&entidadeId={p['id']}&limit=100",
                          headers=auth(GERENTE_REC)).json()["items"]
    status_na_ordem = [a["dadosDepois"]["status"] for a in reversed(historia)]
    assert status_na_ordem == ["AGUARDANDO_PAGAMENTO", "PAGO", "EM_PREPARO", "PRONTO", "ENTREGUE"]
