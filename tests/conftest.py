"""Configuração dos testes automatizados.

Os testes rodam num banco SEPARADO (raizes_nordeste_test), no mesmo PostgreSQL do Docker,
para nunca apagar os dados de desenvolvimento. A cada execução do pytest, o banco de teste
é recriado pelas migrations (o que também testa as migrations) e populado pelo seed.
"""
import os
import uuid

from sqlalchemy.engine import make_url

# 1) Aponta a aplicação para o banco de teste ANTES de importar qualquer módulo do app.
from app.core.config import get_settings

_url_dev = make_url(get_settings().DATABASE_URL)
URL_TESTE = os.environ.get("TEST_DATABASE_URL") or _url_dev.set(database=f"{_url_dev.database}_test").render_as_string(
    hide_password=False
)
os.environ["DATABASE_URL"] = URL_TESTE
get_settings.cache_clear()

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

SENHA = "Senha@123"


def _criar_banco_de_teste_se_preciso() -> None:
    url = make_url(URL_TESTE)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        existe = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database})
        if not existe:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def banco_de_teste():
    _criar_banco_de_teste_se_preciso()
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.downgrade(cfg, "base")   # zera
    command.upgrade(cfg, "head")     # recria pelas migrations

    from seeds.run import executar
    executar()                       # dados de teste conhecidos
    _repor_estoque_para_testes()
    yield


def _repor_estoque_para_testes() -> None:
    """Reposição grande (com movimentação ENTRADA, mantendo saldo = soma das movimentações),
    para os testes não dependerem da ordem em que rodam. O bolo de Recife (unidade 1,
    produto 5) fica com 2 unidades de propósito, para o teste de estoque insuficiente (T08)."""
    from sqlalchemy import select as _select

    from app.domain.enums import TipoMovimentacaoEstoque
    from app.infrastructure.db.models import Estoque, MovimentacaoEstoque
    from app.infrastructure.db.session import SessionLocal

    with SessionLocal() as db, db.begin():
        for estoque in db.scalars(_select(Estoque)):
            if (estoque.unidade_id, estoque.produto_id) == (1, 5):
                continue
            estoque.quantidade += 10_000
            db.add(MovimentacaoEstoque(estoque_id=estoque.id, tipo=TipoMovimentacaoEstoque.ENTRADA,
                                       quantidade=10_000, motivo="Reposição para testes automatizados"))


@pytest.fixture(scope="session")
def client(banco_de_teste) -> TestClient:
    from app.main import app
    return TestClient(app)


@pytest.fixture(scope="session")
def token(client):
    """token('admin@raizes.com') -> 'eyJ...' (cache por e-mail durante a sessão)."""
    cache: dict[str, str] = {}

    def _token(email: str) -> str:
        if email not in cache:
            r = client.post("/auth/login", json={"email": email, "senha": SENHA})
            assert r.status_code == 200, r.text
            cache[email] = r.json()["accessToken"]
        return cache[email]

    return _token


@pytest.fixture(scope="session")
def auth(token):
    """auth('cliente@raizes.com') -> {'Authorization': 'Bearer ...'}"""
    return lambda email: {"Authorization": f"Bearer {token(email)}"}


@pytest.fixture
def email_unico() -> str:
    return f"teste.{uuid.uuid4().hex[:10]}@exemplo.com"


def assert_erro_padrao(resposta, status: int, codigo: str) -> dict:
    """Confere status, código e o formato completo do erro padrão (contrato, seção 4)."""
    assert resposta.status_code == status, resposta.text
    corpo = resposta.json()
    assert set(corpo) == {"error", "message", "details", "timestamp", "path", "requestId"}, corpo
    assert corpo["error"] == codigo
    assert corpo["message"]
    assert corpo["timestamp"].endswith("Z")
    assert isinstance(corpo["details"], list)
    return corpo
