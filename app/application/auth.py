"""Caso de uso: autenticar (login)."""
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.security import TokenEmitido, criar_token_acesso, verificar_senha
from app.domain.exceptions import NaoAutenticado
from app.infrastructure.db.models import Usuario
from app.infrastructure.db.repositories import usuarios as repo


@dataclass(frozen=True)
class ResultadoLogin:
    token: TokenEmitido
    usuario: Usuario


def autenticar(db: Session, email: str, senha: str) -> ResultadoLogin:
    usuario = repo.buscar_por_email(db, email)
    senha_ok = verificar_senha(senha, usuario.senha_hash if usuario else None)

    # Mensagem única para e-mail inexistente, senha errada ou conta inativa:
    # não revela quais e-mails estão cadastrados.
    if usuario is None or not senha_ok or not usuario.ativo:
        raise NaoAutenticado("CREDENCIAIS_INVALIDAS", "E-mail ou senha inválidos.")

    token = criar_token_acesso(usuario.id, usuario.perfil.value, usuario.unidade_id)
    return ResultadoLogin(token=token, usuario=usuario)
