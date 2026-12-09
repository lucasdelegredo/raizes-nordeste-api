from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import DbSession, UsuarioAtual, exigir_perfis
from app.api.schemas.base import respostas_erro
from app.api.schemas.usuarios import FuncionarioCreate, UsuarioCreate, UsuarioResponse
from app.application import usuarios as casos_de_uso
from app.domain.enums import Perfil
from app.infrastructure.db.models import Usuario

router = APIRouter(prefix="/usuarios", tags=["Usuários"])


@router.post(
    "",
    response_model=UsuarioResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cadastra um cliente",
    description="Público. Sempre cria o perfil `CLIENTE`. Senha: mínimo de 8 caracteres, com letra e número.",
    responses=respostas_erro(400, 409, 422, rota="/usuarios", exemplos={
        409: {"error": "EMAIL_JA_CADASTRADO", "message": "Já existe uma conta com este e-mail.",
              "details": [{"field": "email", "issue": "E-mail já cadastrado"}]},
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "email", "issue": "E-mail inválido"},
                          {"field": "senha", "issue": "A senha deve conter ao menos uma letra e um número"}]},
    }),
)
def cadastrar_cliente(dados: UsuarioCreate, db: DbSession) -> Usuario:
    return casos_de_uso.cadastrar_cliente(db, dados.nome, dados.email, dados.senha)


@router.get(
    "/me",
    response_model=UsuarioResponse,
    summary="Dados do usuário logado",
    responses=respostas_erro(401, rota="/usuarios/me"),
)
def meus_dados(usuario: UsuarioAtual) -> Usuario:
    return usuario


@router.post(
    "/funcionarios",
    response_model=UsuarioResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cadastra um funcionário (ADMIN)",
    description="`unidadeId` é obrigatório para ATENDENTE, COZINHA e GERENTE, e deve ser `null` para ADMIN.",
    responses=respostas_erro(400, 401, 403, 404, 409, 422, rota="/usuarios/funcionarios", exemplos={
        404: {"error": "UNIDADE_NAO_ENCONTRADA", "message": "Unidade não encontrada ou inativa.",
              "details": [{"field": "unidadeId", "issue": "Unidade 9999 não existe"}]},
        409: {"error": "EMAIL_JA_CADASTRADO", "message": "Já existe uma conta com este e-mail.",
              "details": [{"field": "email", "issue": "E-mail já cadastrado"}]},
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "unidadeId", "issue": "Obrigatório para o perfil ATENDENTE"}]},
    }),
)
def cadastrar_funcionario(
    dados: FuncionarioCreate,
    db: DbSession,
    _admin: Annotated[Usuario, Depends(exigir_perfis(Perfil.ADMIN))],
) -> Usuario:
    return casos_de_uso.cadastrar_funcionario(
        db, dados.nome, dados.email, dados.senha, dados.perfil, dados.unidade_id
    )
