from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession, exigir_perfis
from app.api.schemas.auditoria import AuditoriaOut
from app.api.schemas.base import respostas_erro
from app.api.schemas.paginacao import LimitParam, PageParam, Pagina
from app.domain.enums import Perfil
from app.infrastructure.audit import auditoria
from app.infrastructure.db.models import Usuario

router = APIRouter(prefix="/auditoria", tags=["Auditoria"])


@router.get(
    "",
    response_model=Pagina[AuditoriaOut],
    summary="Consulta registros de ações sensíveis",
    description=(
        "**GERENTE** e **ADMIN**. Ações: `PEDIDO_CRIADO`, `STATUS_ALTERADO`, `PEDIDO_CANCELADO` "
        "(e, nas próximas etapas, pagamentos, estoque e consentimentos). Mais recentes primeiro.\n\n"
        "Exemplo: `?entidade=pedido&entidadeId=42`. Dados pessoais aparecem mascarados."
    ),
    responses=respostas_erro(401, 403, 422, rota="/auditoria", exemplos={
        403: {"error": "ACESSO_NEGADO", "message": "Esta ação exige o perfil ADMIN ou GERENTE."},
    }),
)
def consultar_auditoria(
    db: DbSession,
    _usuario: Annotated[Usuario, Depends(exigir_perfis(Perfil.GERENTE, Perfil.ADMIN))],
    entidade: Annotated[str | None, Query(max_length=60, examples=["pedido"])] = None,
    entidade_id: Annotated[int | None, Query(alias="entidadeId", gt=0)] = None,
    acao: Annotated[str | None, Query(max_length=60, examples=["PEDIDO_CRIADO"])] = None,
    usuario_id: Annotated[int | None, Query(alias="usuarioId", gt=0)] = None,
    data_inicio: Annotated[datetime | None, Query(alias="dataInicio")] = None,
    data_fim: Annotated[datetime | None, Query(alias="dataFim")] = None,
    page: PageParam = 1,
    limit: LimitParam = 10,
) -> Pagina[AuditoriaOut]:
    itens, total = auditoria.listar(db, entidade=entidade, entidade_id=entidade_id, acao=acao,
                                    usuario_id=usuario_id, data_inicio=data_inicio, data_fim=data_fim,
                                    page=page, limit=limit)
    return Pagina[AuditoriaOut].montar([AuditoriaOut.model_validate(a) for a in itens], total, page, limit)
