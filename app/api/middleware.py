"""X-Request-Id: identifica cada requisição na resposta, nos erros e (depois) na auditoria."""
import re
import uuid

from fastapi import FastAPI, Request

_ID_VALIDO = re.compile(r"^[A-Za-z0-9\-_.]{1,64}$")


def registrar_middlewares(app: FastAPI) -> None:

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        recebido = request.headers.get("X-Request-Id", "")
        # Aceita o id do cliente só se for seguro e curto; senão gera um novo.
        request.state.request_id = recebido if _ID_VALIDO.match(recebido) else str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-Id"] = request.state.request_id
        return response
