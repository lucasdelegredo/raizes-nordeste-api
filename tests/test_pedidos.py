"""Pedidos — plano de testes: T04, T05, T06, T07, T08, T11, T12, T13, T17 e regras do contrato.

IDs do seed: unidades 1 = Recife, 2 = Fortaleza (reduzida), 3 = Salvador.
Produtos: 1 tapioca carne de sol (15,90; 14,90 em Fortaleza), 3 cuscuz c/ ovo, 4 cuscuz c/ charque
(não existe em Fortaleza), 5 bolo (só 2 em Recife), 6 suco de cajá (7,50), 10 pamonha (indisponível).
"""
import threading

import pytest
from sqlalchemy import select

from app.application import pedidos as casos_de_uso
from app.domain.enums import CanalPedido, StatusPedido, TipoMovimentacaoEstoque
from app.domain.exceptions import RegraDeNegocio
from app.infrastructure.db.models import Estoque, MovimentacaoEstoque, Pedido, Usuario
from app.infrastructure.db.session import SessionLocal
from tests.conftest import assert_erro_padrao

CLIENTE, CLIENTE2 = "cliente@raizes.com", "cliente2@raizes.com"
ATENDENTE_REC, ATENDENTE_FOR = "atendente.recife@raizes.com", "atendente.fortaleza@raizes.com"
COZINHA_REC, GERENTE_REC, ADMIN = "cozinha.recife@raizes.com", "gerente.recife@raizes.com", "admin@raizes.com"


# --- utilitários ------------------------------------------------------------------------

def saldo(unidade_id: int, produto_id: int) -> int:
    with SessionLocal() as db:
        return db.scalar(select(Estoque.quantidade).where(Estoque.unidade_id == unidade_id,
                                                          Estoque.produto_id == produto_id))


def forcar_status(pedido_id: int, status: StatusPedido) -> None:
    """Coloca o pedido direto num status, para testar transições sem passar pelo pagamento."""
    with SessionLocal() as db, db.begin():
        db.get(Pedido, pedido_id).status = status


@pytest.fixture
def novo_pedido(client, auth):
    def _criar(email=CLIENTE, unidade=3, itens=((1, 1),), canal="APP", **extra):
        corpo = {"unidadeId": unidade, "canalPedido": canal,
                 "itens": [{"produtoId": p, "quantidade": q} for p, q in itens], **extra}
        return client.post("/pedidos", headers=auth(email), json=corpo)
    return _criar


@pytest.fixture
def pedido_balcao_recife(novo_pedido):
    """Pedido de balcão na unidade 1 (Recife), feito pelo atendente."""
    def _criar():
        r = novo_pedido(ATENDENTE_REC, unidade=1, itens=((3, 1),), canal="BALCAO")
        assert r.status_code == 201, r.text
        return r.json()
    return _criar


# --- T06: pedido válido ---------------------------------------------------------------

def test_t06_pedido_valido_201_total_calculado_e_estoque_reservado(novo_pedido):
    antes_tapioca, antes_suco = saldo(3, 1), saldo(3, 6)
    r = novo_pedido(CLIENTE, unidade=3, itens=((1, 2), (6, 1)), canal="TOTEM", total=1.00)

    assert r.status_code == 201, r.text
    p = r.json()
    assert p["status"] == "AGUARDANDO_PAGAMENTO"
    assert p["canalPedido"] == "TOTEM"
    assert p["total"] == 39.3                      # 2 × 15,90 + 7,50, e não o "total": 1.00 enviado
    assert p["itens"][0] == {"produtoId": 1, "nome": "Tapioca de carne de sol", "quantidade": 2,
                             "precoUnitario": 15.9, "subtotal": 31.8}
    assert p["criadoEm"].endswith("Z")
    assert saldo(3, 1) == antes_tapioca - 2        # reserva na criação (RN06)
    assert saldo(3, 6) == antes_suco - 1

    with SessionLocal() as db:
        movs = db.scalars(select(MovimentacaoEstoque).where(MovimentacaoEstoque.pedido_id == p["id"])).all()
    assert {(m.tipo, m.quantidade) for m in movs} == {(TipoMovimentacaoEstoque.RESERVA, 2),
                                                      (TipoMovimentacaoEstoque.RESERVA, 1)}


def test_cliente_e_sempre_o_dono_mesmo_enviando_outro_clienteId(client, auth, novo_pedido):
    meu_id = client.get("/usuarios/me", headers=auth(CLIENTE)).json()["id"]
    r = novo_pedido(CLIENTE, clienteId=999)
    assert r.status_code == 201
    assert r.json()["clienteId"] == meu_id


def test_preco_regional_vem_do_cardapio_da_unidade(novo_pedido):
    r = novo_pedido(CLIENTE, unidade=2, itens=((1, 1),))
    assert r.status_code == 201
    assert r.json()["total"] == 14.9


def test_produtos_repetidos_sao_somados(novo_pedido):
    r = novo_pedido(CLIENTE, itens=((1, 2), (1, 3)))
    assert r.status_code == 201
    assert [(i["produtoId"], i["quantidade"]) for i in r.json()["itens"]] == [(1, 5)]


def test_atendente_cria_pedido_balcao_anonimo_ou_identificado(client, auth, novo_pedido):
    anonimo = novo_pedido(ATENDENTE_REC, unidade=1, itens=((2, 1),), canal="BALCAO")
    assert anonimo.status_code == 201 and anonimo.json()["clienteId"] is None

    id_cliente2 = client.post("/auth/login", json={"email": CLIENTE2, "senha": "Senha@123"}).json()["usuario"]["id"]
    identificado = novo_pedido(ATENDENTE_REC, unidade=1, itens=((2, 1),), canal="BALCAO", clienteId=id_cliente2)
    assert identificado.status_code == 201 and identificado.json()["clienteId"] == id_cliente2


def test_atendente_com_clienteId_que_nao_e_cliente_422(client, auth, novo_pedido):
    id_admin = client.get("/usuarios/me", headers=auth(ADMIN)).json()["id"]
    r = novo_pedido(ATENDENTE_REC, unidade=1, itens=((2, 1),), canal="BALCAO", clienteId=id_admin)
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "clienteId"


# --- T04 / T05: validação ---------------------------------------------------------------

def test_t04_canal_pedido_ausente_422(client, auth):
    r = client.post("/pedidos", headers=auth(CLIENTE), json={"unidadeId": 3, "itens": [{"produtoId": 1, "quantidade": 1}]})
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert {"field": "canalPedido", "issue": "Campo obrigatório"} in corpo["details"]


def test_canal_fora_do_enum_422(novo_pedido):
    corpo = assert_erro_padrao(novo_pedido(canal="DRIVE"), 422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "canalPedido"
    assert "TOTEM" in corpo["details"][0]["issue"]


def test_t05_quantidade_negativa_422(novo_pedido):
    corpo = assert_erro_padrao(novo_pedido(itens=((1, -1),)), 422, "VALIDACAO")
    assert corpo["details"] == [{"field": "itens[0].quantidade", "issue": "Deve ser maior ou igual a 1"}]


def test_lista_de_itens_vazia_422(client, auth):
    r = client.post("/pedidos", headers=auth(CLIENTE), json={"unidadeId": 3, "canalPedido": "APP", "itens": []})
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "itens"


@pytest.mark.parametrize(("email", "canal"), [(CLIENTE, "BALCAO"), (ATENDENTE_REC, "TOTEM")])
def test_canal_incompativel_com_perfil_422(novo_pedido, email, canal):
    corpo = assert_erro_padrao(novo_pedido(email, unidade=1, canal=canal), 422, "CANAL_INVALIDO_PARA_PERFIL")
    assert corpo["details"][0]["field"] == "canalPedido"


# --- permissões -------------------------------------------------------------------------

def test_atendente_de_outra_unidade_403(novo_pedido):
    assert_erro_padrao(novo_pedido(ATENDENTE_FOR, unidade=1, canal="BALCAO"), 403, "ACESSO_NEGADO")


def test_cozinha_nao_cria_pedido_403(novo_pedido):
    assert_erro_padrao(novo_pedido(COZINHA_REC, unidade=1, canal="BALCAO"), 403, "ACESSO_NEGADO")


def test_criar_pedido_sem_token_401(client):
    assert_erro_padrao(client.post("/pedidos", json={}), 401, "NAO_AUTENTICADO")


# --- T07: inexistentes ------------------------------------------------------------------

def test_t07_produto_inexistente_404(novo_pedido):
    corpo = assert_erro_padrao(novo_pedido(itens=((1, 1), (9999, 1))), 404, "PRODUTO_NAO_ENCONTRADO")
    assert corpo["details"][0]["field"] == "itens[1].produtoId"


def test_t07_unidade_inexistente_404(novo_pedido):
    assert_erro_padrao(novo_pedido(unidade=9999), 404, "UNIDADE_NAO_ENCONTRADA")


def test_produto_fora_do_cardapio_da_unidade_reduzida_404(novo_pedido):
    assert_erro_padrao(novo_pedido(unidade=2, itens=((4, 1),)), 404, "PRODUTO_NAO_ENCONTRADO")


def test_produto_sazonal_indisponivel_409(novo_pedido):
    corpo = assert_erro_padrao(novo_pedido(itens=((10, 1),)), 409, "PRODUTO_INDISPONIVEL")
    assert "Pamonha" in corpo["details"][0]["issue"]


# --- T08: estoque insuficiente -----------------------------------------------------------

def test_t08_estoque_insuficiente_409_e_nada_e_gravado(novo_pedido):
    antes_bolo, antes_cuscuz = saldo(1, 5), saldo(1, 3)
    with SessionLocal() as db:
        pedidos_antes = db.query(Pedido).count()

    r = novo_pedido(ATENDENTE_REC, unidade=1, itens=((3, 1), (5, 5)), canal="BALCAO")

    corpo = assert_erro_padrao(r, 409, "ESTOQUE_INSUFICIENTE")
    assert corpo["details"] == [{"field": "itens[1].quantidade",
                                 "issue": f"Bolo de macaxeira: solicitado 5, disponível {antes_bolo}"}]
    assert saldo(1, 5) == antes_bolo and saldo(1, 3) == antes_cuscuz   # tudo ou nada
    with SessionLocal() as db:
        assert db.query(Pedido).count() == pedidos_antes


def test_concorrencia_dois_pedidos_pela_ultima_unidade_so_um_vende():
    """Com SELECT ... FOR UPDATE, a segunda transação espera a primeira e enxerga o saldo já baixado."""
    with SessionLocal() as db, db.begin():
        db.scalar(select(Estoque).where(Estoque.unidade_id == 3, Estoque.produto_id == 7)).quantidade = 1

    barreira, resultados = threading.Barrier(2), []

    def comprar(email):
        with SessionLocal() as db:
            usuario = db.scalar(select(Usuario).where(Usuario.email == email))
            barreira.wait()
            try:
                casos_de_uso.criar_pedido(db, usuario, casos_de_uso.NovoPedido(3, CanalPedido.APP, [(7, 1)]))
                resultados.append("vendido")
            except RegraDeNegocio as e:
                resultados.append(e.codigo)

    threads = [threading.Thread(target=comprar, args=(e,)) for e in (CLIENTE, CLIENTE2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(resultados) == ["ESTOQUE_INSUFICIENTE", "vendido"]
    assert saldo(3, 7) == 0


# --- T11: listagem e filtros -------------------------------------------------------------

def test_t11_filtro_por_canal_retorna_somente_o_canal(client, auth, novo_pedido):
    novo_pedido(CLIENTE, canal="TOTEM")
    novo_pedido(CLIENTE, canal="WEB")
    r = client.get("/pedidos?canalPedido=TOTEM&limit=100", headers=auth(CLIENTE))
    assert r.status_code == 200
    itens = r.json()["items"]
    assert itens and all(p["canalPedido"] == "TOTEM" for p in itens)


def test_filtro_combinado_canal_e_status(client, auth, novo_pedido):
    novo_pedido(CLIENTE, canal="PICKUP")
    r = client.get("/pedidos?canalPedido=PICKUP&status=AGUARDANDO_PAGAMENTO", headers=auth(CLIENTE))
    assert r.status_code == 200
    assert all(p["canalPedido"] == "PICKUP" and p["status"] == "AGUARDANDO_PAGAMENTO" for p in r.json()["items"])


def test_cliente_so_ve_os_proprios_pedidos(client, auth, novo_pedido):
    meu = novo_pedido(CLIENTE2).json()["id"]
    id_cliente2 = client.get("/usuarios/me", headers=auth(CLIENTE2)).json()["id"]
    ids = {p["id"] for p in client.get("/pedidos?limit=100", headers=auth(CLIENTE2)).json()["items"]}
    assert meu in ids
    with SessionLocal() as db:
        donos = {db.get(Pedido, i).cliente_id for i in ids}
    assert donos == {id_cliente2}


def test_funcionario_so_ve_a_propria_unidade_mesmo_pedindo_outra(client, auth, pedido_balcao_recife):
    pedido_balcao_recife()
    r = client.get("/pedidos?unidadeId=3&limit=100", headers=auth(ATENDENTE_REC))
    assert r.status_code == 200
    assert r.json()["items"] and {p["unidadeId"] for p in r.json()["items"]} == {1}


def test_admin_filtra_por_unidade(client, auth, novo_pedido):
    novo_pedido(CLIENTE, unidade=2)
    r = client.get("/pedidos?unidadeId=2&limit=100", headers=auth(ADMIN))
    assert {p["unidadeId"] for p in r.json()["items"]} == {2}


def test_paginacao(client, auth, novo_pedido):
    for _ in range(3):
        novo_pedido(CLIENTE)
    r = client.get("/pedidos?page=1&limit=2", headers=auth(CLIENTE)).json()
    assert len(r["items"]) == 2 and r["page"] == 1 and r["limit"] == 2
    assert r["totalItems"] >= 3 and r["totalPages"] == -(-r["totalItems"] // 2)
    assert {"quantidadeItens", "total", "canalPedido"} <= set(r["items"][0])


@pytest.mark.parametrize("query", ["limit=101", "page=0", "status=VOANDO", "canalPedido=DRIVE"])
def test_parametros_de_listagem_invalidos_422(client, auth, query):
    assert_erro_padrao(client.get(f"/pedidos?{query}", headers=auth(CLIENTE)), 422, "VALIDACAO")


def test_t02_listar_sem_token_401(client):
    assert_erro_padrao(client.get("/pedidos"), 401, "NAO_AUTENTICADO")


# --- detalhe ------------------------------------------------------------------------------

def test_detalhe_dono_200_outro_cliente_403_outra_unidade_403(client, auth, novo_pedido):
    pid = novo_pedido(CLIENTE, unidade=3).json()["id"]
    assert client.get(f"/pedidos/{pid}", headers=auth(CLIENTE)).status_code == 200
    assert_erro_padrao(client.get(f"/pedidos/{pid}", headers=auth(CLIENTE2)), 403, "ACESSO_NEGADO")
    assert_erro_padrao(client.get(f"/pedidos/{pid}", headers=auth(ATENDENTE_REC)), 403, "ACESSO_NEGADO")
    assert client.get(f"/pedidos/{pid}", headers=auth(ADMIN)).status_code == 200


def test_detalhe_inexistente_404(client, auth):
    assert_erro_padrao(client.get("/pedidos/999999", headers=auth(ADMIN)), 404, "PEDIDO_NAO_ENCONTRADO")


# --- T12: máquina de estados ------------------------------------------------------------

def test_t12_transicao_inexistente_409(client, auth, pedido_balcao_recife):
    pid = pedido_balcao_recife()["id"]
    r = client.patch(f"/pedidos/{pid}/status", headers=auth(COZINHA_REC), json={"status": "PRONTO"})
    assert_erro_padrao(r, 409, "TRANSICAO_INVALIDA")


@pytest.mark.parametrize("destino", ["PAGO", "CANCELADO"])
def test_pago_e_cancelado_nao_vem_pelo_patch_409(client, auth, pedido_balcao_recife, destino):
    pid = pedido_balcao_recife()["id"]
    r = client.patch(f"/pedidos/{pid}/status", headers=auth(GERENTE_REC), json={"status": destino})
    assert_erro_padrao(r, 409, "TRANSICAO_INVALIDA")


def test_fluxo_completo_cozinha_e_atendente(client, auth, pedido_balcao_recife):
    pid = pedido_balcao_recife()["id"]
    forcar_status(pid, StatusPedido.PAGO)  # o pagamento tem testes próprios

    for email, destino in [(COZINHA_REC, "EM_PREPARO"), (COZINHA_REC, "PRONTO"), (ATENDENTE_REC, "ENTREGUE")]:
        r = client.patch(f"/pedidos/{pid}/status", headers=auth(email), json={"status": destino})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == destino


@pytest.mark.parametrize(("status_atual", "email", "destino"), [
    (StatusPedido.PAGO, ATENDENTE_REC, "EM_PREPARO"),     # transição da cozinha
    (StatusPedido.PRONTO, COZINHA_REC, "ENTREGUE"),       # transição do atendente
    (StatusPedido.PAGO, GERENTE_REC, "EM_PREPARO"),
])
def test_transicao_existente_com_perfil_errado_403(client, auth, pedido_balcao_recife, status_atual, email, destino):
    pid = pedido_balcao_recife()["id"]
    forcar_status(pid, status_atual)
    r = client.patch(f"/pedidos/{pid}/status", headers=auth(email), json={"status": destino})
    assert_erro_padrao(r, 403, "ACESSO_NEGADO")


def test_status_de_pedido_de_outra_unidade_403(client, auth, novo_pedido):
    pid = novo_pedido(CLIENTE, unidade=3).json()["id"]
    forcar_status(pid, StatusPedido.PAGO)
    r = client.patch(f"/pedidos/{pid}/status", headers=auth(COZINHA_REC), json={"status": "EM_PREPARO"})
    assert_erro_padrao(r, 403, "ACESSO_NEGADO")


# --- T13: auditoria -----------------------------------------------------------------------

def test_t13_criacao_e_mudanca_de_status_geram_auditoria(client, auth, pedido_balcao_recife):
    pid = pedido_balcao_recife()["id"]
    forcar_status(pid, StatusPedido.PAGO)
    client.patch(f"/pedidos/{pid}/status", headers={**auth(COZINHA_REC), "X-Request-Id": "req-t13"},
                 json={"status": "EM_PREPARO"})

    r = client.get(f"/auditoria?entidade=pedido&entidadeId={pid}", headers=auth(GERENTE_REC))
    assert r.status_code == 200
    registros = {a["acao"]: a for a in r.json()["items"]}
    assert registros["PEDIDO_CRIADO"]["dadosDepois"]["status"] == "AGUARDANDO_PAGAMENTO"
    alteracao = registros["STATUS_ALTERADO"]
    assert alteracao["dadosAntes"] == {"status": "PAGO"}
    assert alteracao["dadosDepois"] == {"status": "EM_PREPARO"}
    assert alteracao["requestId"] == "req-t13"


def test_auditoria_proibida_para_cliente_403(client, auth):
    assert_erro_padrao(client.get("/auditoria", headers=auth(CLIENTE)), 403, "ACESSO_NEGADO")


# --- T17: cancelamento --------------------------------------------------------------------

def test_t17_cancelamento_devolve_estoque_e_audita(client, auth, novo_pedido):
    antes = saldo(3, 3)
    pid = novo_pedido(CLIENTE, unidade=3, itens=((3, 4),)).json()["id"]
    assert saldo(3, 3) == antes - 4

    r = client.post(f"/pedidos/{pid}/cancelamentos", headers=auth(CLIENTE), json={"motivo": "Desisti"})
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELADO"
    assert saldo(3, 3) == antes                                   # estoque devolvido

    acoes = [a["acao"] for a in client.get(f"/auditoria?entidade=pedido&entidadeId={pid}",
                                           headers=auth(ADMIN)).json()["items"]]
    assert "PEDIDO_CANCELADO" in acoes


def test_cancelar_duas_vezes_409(client, auth, novo_pedido):
    pid = novo_pedido(CLIENTE).json()["id"]
    client.post(f"/pedidos/{pid}/cancelamentos", headers=auth(CLIENTE), json={"motivo": "Desisti"})
    r = client.post(f"/pedidos/{pid}/cancelamentos", headers=auth(CLIENTE), json={"motivo": "De novo"})
    assert_erro_padrao(r, 409, "PEDIDO_NAO_CANCELAVEL")


def test_pedido_pago_so_o_gerente_cancela(client, auth, pedido_balcao_recife):
    pid = pedido_balcao_recife()["id"]
    forcar_status(pid, StatusPedido.PAGO)
    assert_erro_padrao(client.post(f"/pedidos/{pid}/cancelamentos", headers=auth(ATENDENTE_REC),
                                   json={"motivo": "Teste"}), 403, "ACESSO_NEGADO")
    r = client.post(f"/pedidos/{pid}/cancelamentos", headers=auth(GERENTE_REC), json={"motivo": "Cliente desistiu"})
    assert r.status_code == 200 and r.json()["status"] == "CANCELADO"


def test_pedido_em_preparo_nao_cancela_409(client, auth, pedido_balcao_recife):
    pid = pedido_balcao_recife()["id"]
    forcar_status(pid, StatusPedido.EM_PREPARO)
    r = client.post(f"/pedidos/{pid}/cancelamentos", headers=auth(GERENTE_REC), json={"motivo": "Teste"})
    assert_erro_padrao(r, 409, "PEDIDO_NAO_CANCELAVEL")


def test_outro_cliente_nao_cancela_403(client, auth, novo_pedido):
    pid = novo_pedido(CLIENTE).json()["id"]
    r = client.post(f"/pedidos/{pid}/cancelamentos", headers=auth(CLIENTE2), json={"motivo": "Teste"})
    assert_erro_padrao(r, 403, "ACESSO_NEGADO")


def test_cancelar_sem_motivo_422(client, auth, novo_pedido):
    pid = novo_pedido(CLIENTE).json()["id"]
    corpo = assert_erro_padrao(client.post(f"/pedidos/{pid}/cancelamentos", headers=auth(CLIENTE), json={}),
                               422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "motivo"
