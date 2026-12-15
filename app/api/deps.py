"""Dependências da API: sessão do banco, usuário autenticado e controle por perfil."""
from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decodificar_token
from app.domain.enums import Perfil
from app.domain.exceptions import AcessoNegado, NaoAutenticado
from app.domain.pagamentos import PaymentGateway
from app.infrastructure.db.models import Usuario
from app.infrastructure.db.repositories import usuarios as repo
from app.infrastructure.db.session import get_db
from app.infrastructure.payment.mock_gateway import MockPaymentGateway

# auto_error=False: a ausência de token é tratada aqui, para sair no formato de erro padrão.
_bearer = HTTPBearer(auto_error=False, description="Token JWT obtido em POST /auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_usuario_atual(
    db: DbSession,
    credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Usuario:
    if credenciais is None:
        raise NaoAutenticado("NAO_AUTENTICADO", "Token de acesso ausente. Faça login e envie o cabeçalho Authorization.")
    try:
        payload = decodificar_token(credenciais.credentials)
        usuario_id = int(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise NaoAutenticado("NAO_AUTENTICADO", "Token expirado. Faça login novamente.") from None
    except (jwt.PyJWTError, KeyError, ValueError):
        raise NaoAutenticado("NAO_AUTENTICADO", "Token inválido.") from None

    # O usuário é recarregado do banco: conta desativada ou perfil alterado valem na hora.
    usuario = repo.buscar_por_id(db, usuario_id)
    if usuario is None or not usuario.ativo:
        raise NaoAutenticado("NAO_AUTENTICADO", "Usuário do token não está ativo.")
    return usuario


UsuarioAtual = Annotated[Usuario, Depends(get_usuario_atual)]


def exigir_perfis(*perfis: Perfil) -> Callable[[Usuario], Usuario]:
    """Uso: usuario: Annotated[Usuario, Depends(exigir_perfis(Perfil.ADMIN))]"""
    permitidos = set(perfis)

    def _verificar(usuario: UsuarioAtual) -> Usuario:
        if usuario.perfil not in permitidos:
            raise AcessoNegado(
                "ACESSO_NEGADO",
                f"Esta ação exige o perfil {' ou '.join(sorted(p.value for p in permitidos))}.",
            )
        return usuario

    return _verificar


def get_request_id(request: Request) -> str | None:
    """Id da requisição (middleware X-Request-Id), repassado à auditoria."""
    return getattr(request.state, "request_id", None)


RequestId = Annotated[str | None, Depends(get_request_id)]


def get_gateway_pagamento() -> PaymentGateway:
    """Ponto único de troca do gateway: para um gateway real, basta devolver outra implementação aqui.
    Nos testes, é substituído via app.dependency_overrides."""
    return MockPaymentGateway()


GatewayPagamento = Annotated[PaymentGateway, Depends(get_gateway_pagamento)]
