"""Exceções de domínio e de aplicação.

Não conhecem HTTP: cada classe carrega um código estável (ex.: ESTOQUE_INSUFICIENTE),
e a camada de API (app/api/errors.py) decide o status code correspondente.
"""
from dataclasses import dataclass, field


@dataclass
class Detalhe:
    field: str | None
    issue: str


@dataclass
class ErroDominio(Exception):
    codigo: str
    mensagem: str
    detalhes: list[Detalhe] = field(default_factory=list)

    def __str__(self) -> str:
        return f"{self.codigo}: {self.mensagem}"


class NaoAutenticado(ErroDominio):
    """Sem credencial válida (token ausente, inválido, expirado; login incorreto)."""


class AcessoNegado(ErroDominio):
    """Autenticado, mas sem permissão para a ação ou o recurso."""


class NaoEncontrado(ErroDominio):
    """Recurso inexistente (ou inativo, quando a regra assim definir)."""


class RegraDeNegocio(ErroDominio):
    """Violação de regra de negócio ou de estado (estoque, transição, duplicidade)."""


class Validacao(ErroDominio):
    """Dado com formato válido, mas incoerente com a regra (ex.: canal × perfil)."""


class GatewayIndisponivel(ErroDominio):
    """Falha ou timeout na integração externa de pagamento."""
