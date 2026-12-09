"""Cadastro de usuários (inclui T05: formato inválido) e proteção de dados sensíveis."""
from sqlalchemy import select

from app.infrastructure.db.models import Usuario
from app.infrastructure.db.session import SessionLocal
from tests.conftest import assert_erro_padrao


def test_cadastro_cliente_201_sem_dados_sensiveis(client, email_unico):
    r = client.post("/usuarios", json={"nome": "Ana Teste", "email": email_unico, "senha": "Senha1234"})
    assert r.status_code == 201
    corpo = r.json()
    assert corpo["perfil"] == "CLIENTE"
    assert corpo["unidadeId"] is None
    assert corpo["criadoEm"].endswith("Z")
    assert not {"senha", "senhaHash", "senha_hash"} & set(corpo)  # nada de senha na resposta


def test_cadastro_publico_ignora_tentativa_de_virar_admin(client, email_unico):
    r = client.post("/usuarios", json={"nome": "Esperto", "email": email_unico, "senha": "Senha1234",
                                       "perfil": "ADMIN"})
    assert r.status_code == 201
    assert r.json()["perfil"] == "CLIENTE"


def test_senha_guardada_somente_como_hash_argon2(client, email_unico):
    client.post("/usuarios", json={"nome": "Hash Teste", "email": email_unico, "senha": "Senha1234"})
    with SessionLocal() as db:
        usuario = db.scalar(select(Usuario).where(Usuario.email == email_unico))
    assert usuario.senha_hash.startswith("$argon2id$")
    assert "Senha1234" not in usuario.senha_hash


def test_t05_email_invalido_422(client):
    r = client.post("/usuarios", json={"nome": "Ana", "email": "ana-sem-arroba", "senha": "Senha1234"})
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert {"field": "email", "issue": "E-mail inválido"} in corpo["details"]


def test_campo_obrigatorio_ausente_422(client, email_unico):
    r = client.post("/usuarios", json={"email": email_unico, "senha": "Senha1234"})
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert {"field": "nome", "issue": "Campo obrigatório"} in corpo["details"]


def test_senha_fraca_422(client, email_unico):
    r = client.post("/usuarios", json={"nome": "Ana", "email": email_unico, "senha": "somenteletras"})
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "senha"
    assert "letra e um número" in corpo["details"][0]["issue"]


def test_email_duplicado_409_ignora_maiusculas(client):
    r = client.post("/usuarios", json={"nome": "Outra Maria", "email": "CLIENTE@raizes.com", "senha": "Senha1234"})
    assert_erro_padrao(r, 409, "EMAIL_JA_CADASTRADO")


def test_admin_cadastra_funcionario_201(client, auth, email_unico):
    r = client.post("/usuarios/funcionarios", headers=auth("admin@raizes.com"), json={
        "nome": "Cozinha Salvador", "email": email_unico, "senha": "Senha1234", "perfil": "COZINHA", "unidadeId": 3,
    })
    assert r.status_code == 201
    assert r.json()["perfil"] == "COZINHA" and r.json()["unidadeId"] == 3


def test_funcionario_de_loja_sem_unidade_422(client, auth, email_unico):
    r = client.post("/usuarios/funcionarios", headers=auth("admin@raizes.com"), json={
        "nome": "Sem Unidade", "email": email_unico, "senha": "Senha1234", "perfil": "ATENDENTE",
    })
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "unidadeId"


def test_funcionario_em_unidade_inexistente_404(client, auth, email_unico):
    r = client.post("/usuarios/funcionarios", headers=auth("admin@raizes.com"), json={
        "nome": "Unidade Fantasma", "email": email_unico, "senha": "Senha1234", "perfil": "GERENTE",
        "unidadeId": 9999,
    })
    assert_erro_padrao(r, 404, "UNIDADE_NAO_ENCONTRADA")


def test_perfil_fora_do_enum_422_lista_valores_aceitos(client, auth, email_unico):
    r = client.post("/usuarios/funcionarios", headers=auth("admin@raizes.com"), json={
        "nome": "Perfil Errado", "email": email_unico, "senha": "Senha1234", "perfil": "CHEF", "unidadeId": 1,
    })
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "perfil"
    assert "ATENDENTE" in corpo["details"][0]["issue"]
