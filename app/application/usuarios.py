"""Casos de uso: cadastro de cliente e de funcionário."""
from sqlalchemy.orm import Session

from app.core.security import gerar_hash_senha
from app.domain.enums import Perfil
from app.domain.exceptions import Detalhe, NaoEncontrado, RegraDeNegocio, Validacao
from app.infrastructure.db.models import Usuario
from app.infrastructure.db.repositories import usuarios as repo

PERFIS_DE_LOJA = {Perfil.ATENDENTE, Perfil.COZINHA, Perfil.GERENTE}


def _garantir_email_livre(db: Session, email: str) -> None:
    if repo.email_existe(db, email):
        raise RegraDeNegocio(
            "EMAIL_JA_CADASTRADO", "Já existe uma conta com este e-mail.",
            [Detalhe("email", "E-mail já cadastrado")],
        )


def cadastrar_cliente(db: Session, nome: str, email: str, senha: str) -> Usuario:
    """Cadastro público: sempre cria perfil CLIENTE, sem unidade."""
    email = email.lower()
    _garantir_email_livre(db, email)
    usuario = repo.adicionar(db, Usuario(
        nome=nome.strip(), email=email, senha_hash=gerar_hash_senha(senha), perfil=Perfil.CLIENTE,
    ))
    db.commit()
    return usuario


def cadastrar_funcionario(db: Session, nome: str, email: str, senha: str,
                          perfil: Perfil, unidade_id: int | None) -> Usuario:
    """Somente ADMIN (a permissão é verificada na API). Funcionário de loja exige unidade ativa."""
    if perfil == Perfil.CLIENTE:
        raise Validacao("VALIDACAO", "Use o cadastro público para clientes.",
                        [Detalhe("perfil", "Perfil inválido para funcionário")])
    if perfil in PERFIS_DE_LOJA and unidade_id is None:
        raise Validacao("VALIDACAO", "Um ou mais campos são inválidos.",
                        [Detalhe("unidadeId", f"Obrigatório para o perfil {perfil.value}")])
    if perfil == Perfil.ADMIN and unidade_id is not None:
        raise Validacao("VALIDACAO", "Um ou mais campos são inválidos.",
                        [Detalhe("unidadeId", "ADMIN não pertence a uma unidade; envie null")])
    if unidade_id is not None and repo.buscar_unidade_ativa(db, unidade_id) is None:
        raise NaoEncontrado("UNIDADE_NAO_ENCONTRADA", "Unidade não encontrada ou inativa.",
                            [Detalhe("unidadeId", f"Unidade {unidade_id} não existe")])

    email = email.lower()
    _garantir_email_livre(db, email)
    usuario = repo.adicionar(db, Usuario(
        nome=nome.strip(), email=email, senha_hash=gerar_hash_senha(senha),
        perfil=perfil, unidade_id=unidade_id,
    ))
    db.commit()
    return usuario
