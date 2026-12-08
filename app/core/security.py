"""Hash de senha (argon2). O JWT entra aqui na etapa de autenticação."""
from pwdlib import PasswordHash

_hasher = PasswordHash.recommended()  # argon2id com parâmetros recomendados


def gerar_hash_senha(senha: str) -> str:
    return _hasher.hash(senha)


def verificar_senha(senha: str, senha_hash: str) -> bool:
    return _hasher.verify(senha, senha_hash)
