"""Autenticação e autorização (plano de testes: T01, T02, T03)."""
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings
from tests.conftest import SENHA, assert_erro_padrao


# --- T01: login válido ------------------------------------------------------------

def test_t01_login_valido_retorna_token(client):
    r = client.post("/auth/login", json={"email": "cliente@raizes.com", "senha": SENHA})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["tokenType"] == "Bearer"
    assert corpo["expiresIn"] == 3600
    assert corpo["usuario"]["perfil"] == "CLIENTE"
    assert corpo["accessToken"].count(".") == 2  # formato JWT


def test_token_tem_apenas_claims_minimas(token):
    claims = jwt.decode(token("gerente.recife@raizes.com"), options={"verify_signature": False})
    assert claims["perfil"] == "GERENTE"
    assert claims["unidadeId"] == 1
    assert "email" not in claims and "nome" not in claims  # minimização LGPD


def test_login_email_em_maiusculas_funciona(client):
    r = client.post("/auth/login", json={"email": "Cliente@Raizes.COM", "senha": SENHA})
    assert r.status_code == 200


def test_login_senha_errada_401_mensagem_generica(client):
    r = client.post("/auth/login", json={"email": "cliente@raizes.com", "senha": "errada123"})
    corpo = assert_erro_padrao(r, 401, "CREDENCIAIS_INVALIDAS")
    assert corpo["message"] == "E-mail ou senha inválidos."


def test_login_email_inexistente_mesma_resposta_que_senha_errada(client):
    r = client.post("/auth/login", json={"email": "ninguem@raizes.com", "senha": SENHA})
    corpo = assert_erro_padrao(r, 401, "CREDENCIAIS_INVALIDAS")
    assert corpo["message"] == "E-mail ou senha inválidos."  # não revela se o e-mail existe


def test_login_email_mal_formatado_422(client):
    r = client.post("/auth/login", json={"email": "nao-e-email", "senha": SENHA})
    corpo = assert_erro_padrao(r, 422, "VALIDACAO")
    assert corpo["details"][0]["field"] == "email"


# --- T02: acesso sem token ----------------------------------------------------------

def test_t02_acesso_sem_token_401(client):
    r = client.get("/usuarios/me")
    assert_erro_padrao(r, 401, "NAO_AUTENTICADO")
    assert r.headers["WWW-Authenticate"] == "Bearer"


def test_token_invalido_401(client):
    r = client.get("/usuarios/me", headers={"Authorization": "Bearer token-falso"})
    assert_erro_padrao(r, 401, "NAO_AUTENTICADO")


def test_token_expirado_401(client):
    s = get_settings()
    vencido = jwt.encode(
        {"sub": "1", "perfil": "ADMIN", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        s.JWT_SECRET, algorithm=s.JWT_ALGORITHM,
    )
    r = client.get("/usuarios/me", headers={"Authorization": f"Bearer {vencido}"})
    corpo = assert_erro_padrao(r, 401, "NAO_AUTENTICADO")
    assert "expirado" in corpo["message"]


def test_token_assinado_com_outra_chave_401(client):
    falsificado = jwt.encode({"sub": "1", "perfil": "ADMIN", "exp": datetime.now(UTC) + timedelta(hours=1)},
                             "chave-de-um-atacante-com-mais-de-32-caracteres", algorithm="HS256")
    r = client.get("/usuarios/me", headers={"Authorization": f"Bearer {falsificado}"})
    assert_erro_padrao(r, 401, "NAO_AUTENTICADO")


def test_me_com_token_valido(client, auth):
    r = client.get("/usuarios/me", headers=auth("atendente.recife@raizes.com"))
    assert r.status_code == 200
    assert r.json()["perfil"] == "ATENDENTE"
    assert r.json()["unidadeId"] == 1


# --- T03: perfil sem permissão ------------------------------------------------------

def test_t03_cliente_nao_cadastra_funcionario_403(client, auth, email_unico):
    r = client.post("/usuarios/funcionarios", headers=auth("cliente@raizes.com"), json={
        "nome": "Tentativa", "email": email_unico, "senha": "Senha1234", "perfil": "ADMIN", "unidadeId": None,
    })
    assert_erro_padrao(r, 403, "ACESSO_NEGADO")


def test_gerente_tambem_nao_cadastra_funcionario_403(client, auth, email_unico):
    r = client.post("/usuarios/funcionarios", headers=auth("gerente.recife@raizes.com"), json={
        "nome": "Tentativa", "email": email_unico, "senha": "Senha1234", "perfil": "COZINHA", "unidadeId": 1,
    })
    assert_erro_padrao(r, 403, "ACESSO_NEGADO")
