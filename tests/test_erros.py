"""Padrão de erro único em toda a API, inclusive nos erros gerados pelo framework."""
from tests.conftest import assert_erro_padrao


def test_rota_inexistente_404_no_formato_padrao(client):
    r = client.get("/nao-existe")
    corpo = assert_erro_padrao(r, 404, "RECURSO_NAO_ENCONTRADO")
    assert corpo["path"] == "/nao-existe"


def test_metodo_nao_permitido_405_no_formato_padrao(client):
    assert_erro_padrao(client.delete("/auth/login"), 405, "METODO_NAO_PERMITIDO")


def test_json_malformado_400(client):
    r = client.post("/auth/login", content='{"email": ', headers={"Content-Type": "application/json"})
    assert_erro_padrao(r, 400, "REQUISICAO_MALFORMADA")


def test_request_id_do_cliente_e_devolvido(client):
    r = client.get("/nao-existe", headers={"X-Request-Id": "teste-123"})
    assert r.headers["X-Request-Id"] == "teste-123"
    assert r.json()["requestId"] == "teste-123"


def test_request_id_gerado_quando_ausente(client):
    r = client.get("/health")
    assert len(r.headers["X-Request-Id"]) == 36  # UUID


def test_request_id_malicioso_e_substituido(client):
    r = client.get("/health", headers={"X-Request-Id": "<script>alert(1)</script>"})
    assert r.headers["X-Request-Id"] != "<script>alert(1)</script>"
