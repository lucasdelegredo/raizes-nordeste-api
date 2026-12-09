def test_health_com_banco_real(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "version": "0.1.0"}


def test_openapi_documenta_rotas(client):
    paths = client.get("/openapi.json").json()["paths"]
    for rota in ("/health", "/auth/login", "/usuarios", "/usuarios/me", "/usuarios/funcionarios"):
        assert rota in paths
