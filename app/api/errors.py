"""Handlers globais: TODA falha da API sai no formato padrão do contrato (seção 4),
inclusive os 401/403/404/405/422 que o FastAPI geraria no formato dele ({"detail": ...})."""
import logging
import uuid
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain import exceptions as exc

logger = logging.getLogger("raizes.api")

STATUS_POR_EXCECAO: dict[type[exc.ErroDominio], int] = {
    exc.NaoAutenticado: 401,
    exc.AcessoNegado: 403,
    exc.NaoEncontrado: 404,
    exc.RegraDeNegocio: 409,
    exc.Validacao: 422,
    exc.GatewayIndisponivel: 502,
}

# Erros HTTP gerados pelo próprio framework (rota inexistente, método errado...).
CODIGO_POR_STATUS_HTTP = {
    400: ("REQUISICAO_MALFORMADA", "A requisição não pôde ser interpretada."),
    401: ("NAO_AUTENTICADO", "Autenticação necessária."),
    403: ("ACESSO_NEGADO", "Você não tem permissão para esta ação."),
    404: ("RECURSO_NAO_ENCONTRADO", "Recurso não encontrado."),
    405: ("METODO_NAO_PERMITIDO", "Método HTTP não permitido para esta rota."),
}

# Mensagens do Pydantic traduzidas por tipo de erro.
MENSAGENS_VALIDACAO = {
    "missing": "Campo obrigatório",
    "string_too_short": "Texto menor que o mínimo permitido",
    "string_too_long": "Texto maior que o máximo permitido",
    "int_parsing": "Deve ser um número inteiro",
    "int_type": "Deve ser um número inteiro",
    "int_from_float": "Deve ser um número inteiro",
    "decimal_parsing": "Deve ser um número",
    "float_parsing": "Deve ser um número",
    "bool_parsing": "Deve ser verdadeiro ou falso",
    "greater_than": "Deve ser maior que {gt}",
    "greater_than_equal": "Deve ser maior ou igual a {ge}",
    "less_than_equal": "Deve ser menor ou igual a {le}",
    "too_short": "Deve ter pelo menos {min_length} item(ns)",
    "too_long": "Deve ter no máximo {max_length} item(ns)",
    "enum": "Valor inválido. Aceitos: {expected}",
    "literal_error": "Valor inválido. Aceitos: {expected}",
    "extra_forbidden": "Campo não permitido",
    "model_attributes_type": "Formato inválido",
    "dict_type": "Deve ser um objeto JSON",
    "list_type": "Deve ser uma lista",
    "string_type": "Deve ser um texto",
}


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", None) or str(uuid.uuid4())


def corpo_erro(request: Request, codigo: str, mensagem: str, detalhes: list[dict] | None = None) -> dict:
    return {
        "error": codigo,
        "message": mensagem,
        "details": detalhes or [],
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "path": request.url.path,
        "requestId": _request_id(request),
    }


def _caminho_campo(loc: tuple) -> str | None:
    """('body', 'itens', 0, 'quantidade') -> 'itens[0].quantidade'"""
    partes = [p for p in loc if p not in ("body", "query", "path", "header")]
    caminho = ""
    for p in partes:
        caminho += f"[{p}]" if isinstance(p, int) else (f".{p}" if caminho else str(p))
    return caminho or None


def _mensagem_validacao(erro: dict) -> str:
    if erro["type"] == "value_error":  # validadores customizados e e-mail
        msg = erro.get("msg", "")
        return msg.removeprefix("Value error, ") if "email" not in msg.lower() else "E-mail inválido"
    modelo = MENSAGENS_VALIDACAO.get(erro["type"])
    if modelo is None:
        return erro.get("msg", "Valor inválido")
    try:
        return modelo.format(**(erro.get("ctx") or {}))
    except (KeyError, IndexError):
        return modelo


def registrar_handlers(app: FastAPI) -> None:

    @app.exception_handler(exc.ErroDominio)
    async def erro_dominio(request: Request, e: exc.ErroDominio) -> JSONResponse:
        status = next((s for cls, s in STATUS_POR_EXCECAO.items() if isinstance(e, cls)), 409)
        detalhes = [{"field": d.field, "issue": d.issue} for d in e.detalhes]
        headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
        return JSONResponse(corpo_erro(request, e.codigo, e.mensagem, detalhes), status_code=status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def erro_validacao(request: Request, e: RequestValidationError) -> JSONResponse:
        erros = e.errors()
        if any(err["type"] == "json_invalid" for err in erros):
            return JSONResponse(
                corpo_erro(request, "REQUISICAO_MALFORMADA", "O corpo da requisição não é um JSON válido."),
                status_code=400,
            )
        detalhes = [{"field": _caminho_campo(err["loc"]), "issue": _mensagem_validacao(err)} for err in erros]
        return JSONResponse(
            corpo_erro(request, "VALIDACAO", "Um ou mais campos são inválidos.", detalhes), status_code=422
        )

    @app.exception_handler(StarletteHTTPException)
    async def erro_http(request: Request, e: StarletteHTTPException) -> JSONResponse:
        codigo, mensagem = CODIGO_POR_STATUS_HTTP.get(e.status_code, ("ERRO_HTTP", str(e.detail)))
        return JSONResponse(corpo_erro(request, codigo, mensagem), status_code=e.status_code)

    @app.exception_handler(Exception)
    async def erro_inesperado(request: Request, e: Exception) -> JSONResponse:
        # Detalhe técnico só no log; a resposta nunca expõe stack trace.
        logger.exception("Erro inesperado [requestId=%s] em %s", _request_id(request), request.url.path)
        return JSONResponse(
            corpo_erro(request, "ERRO_INTERNO", "Ocorreu um erro inesperado. Tente novamente mais tarde."),
            status_code=500,
        )
