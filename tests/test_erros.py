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


# --- Documentação (Swagger) ----------------------------------------------------------

CODIGOS_ESPERADOS_POR_STATUS = {
    400: {"REQUISICAO_MALFORMADA"},
    401: {"NAO_AUTENTICADO", "CREDENCIAIS_INVALIDAS"},
    403: {"ACESSO_NEGADO", "CONSENTIMENTO_NECESSARIO"},
    422: {"VALIDACAO", "CANAL_INVALIDO_PARA_PERFIL"},
    502: {"GATEWAY_INDISPONIVEL"},
}


def _respostas_de_erro_documentadas(client):
    for rota, metodos in client.get("/openapi.json").json()["paths"].items():
        for metodo, operacao in metodos.items():
            for status, resposta in operacao.get("responses", {}).items():
                if int(status) >= 400 and int(status) != 503:
                    yield rota, metodo, int(status), resposta


def test_swagger_todo_erro_usa_schema_padrao_com_exemplo(client):
    for rota, metodo, status, resposta in _respostas_de_erro_documentadas(client):
        conteudo = resposta["content"]["application/json"]
        assert conteudo["schema"] == {"$ref": "#/components/schemas/ErroResponse"}, (rota, metodo, status)
        assert "example" in conteudo, f"{metodo.upper()} {rota} {status} sem exemplo"


def test_swagger_exemplo_coerente_com_status_e_rota(client):
    for rota, metodo, status, resposta in _respostas_de_erro_documentadas(client):
        exemplo = resposta["content"]["application/json"]["example"]
        assert exemplo["path"] == rota, f"{metodo.upper()} {rota} {status}: path do exemplo = {exemplo['path']}"
        esperados = CODIGOS_ESPERADOS_POR_STATUS.get(status)
        if esperados:
            assert exemplo["error"] in esperados, f"{metodo.upper()} {rota} {status}: {exemplo['error']}"


def test_raiz_redireciona_para_swagger(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "/docs"
