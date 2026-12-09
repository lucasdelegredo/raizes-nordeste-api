from fastapi import APIRouter

from app.api.deps import DbSession
from app.api.schemas.auth import LoginRequest, TokenResponse
from app.api.schemas.base import respostas_erro
from app.api.schemas.usuarios import UsuarioResumo
from app.application import auth as casos_de_uso

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Autentica e emite o token de acesso (JWT)",
    description="Público. Use o `accessToken` retornado no cabeçalho `Authorization: Bearer <token>`. "
                "Validade: 60 minutos.",
    responses=respostas_erro(401, 422),
)
def login(dados: LoginRequest, db: DbSession) -> TokenResponse:
    resultado = casos_de_uso.autenticar(db, dados.email, dados.senha)
    return TokenResponse(
        access_token=resultado.token.access_token,
        expires_in=resultado.token.expires_in,
        usuario=UsuarioResumo.model_validate(resultado.usuario),
    )
