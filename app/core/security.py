"""Hash de senha (argon2) e emissão/validação de tokens JWT."""
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_hasher = PasswordHash.recommended()  # argon2id com parâmetros recomendados

# Hash "falso" usado quando o e-mail não existe: o login leva o mesmo tempo nos dois casos,
# o que impede descobrir quais e-mails estão cadastrados medindo o tempo de resposta.
_HASH_FICTICIO = _hasher.hash("senha-ficticia-para-tempo-constante")


def gerar_hash_senha(senha: str) -> str:
    return _hasher.hash(senha)


def verificar_senha(senha: str, senha_hash: str | None) -> bool:
    if senha_hash is None:
        _hasher.verify(senha, _HASH_FICTICIO)
        return False
    return _hasher.verify(senha, senha_hash)


@dataclass(frozen=True)
class TokenEmitido:
    access_token: str
    expires_in: int  # segundos


def criar_token_acesso(usuario_id: int, perfil: str, unidade_id: int | None) -> TokenEmitido:
    """Claims mínimas (minimização LGPD): id, perfil e unidade. Sem nome ou e-mail."""
    settings = get_settings()
    agora = datetime.now(UTC)
    validade = timedelta(minutes=settings.JWT_EXPIRES_MINUTES)
    payload = {
        "sub": str(usuario_id),
        "perfil": perfil,
        "unidadeId": unidade_id,
        "iat": agora,
        "exp": agora + validade,
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return TokenEmitido(access_token=token, expires_in=int(validade.total_seconds()))


def decodificar_token(token: str) -> dict:
    """Valida assinatura e expiração. Lança jwt.PyJWTError se o token for inválido."""
    settings = get_settings()
    return jwt.decode(
        token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM], options={"require": ["sub", "exp"]}
    )
