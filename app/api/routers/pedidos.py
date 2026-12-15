"""Rotas de pedidos: recebem o request, chamam o caso de uso e devolvem a resposta.
Nenhuma regra de negócio aqui: quem decide é app/domain/pedidos.py."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.api.deps import DbSession, RequestId, UsuarioAtual, exigir_perfis
from app.api.schemas.base import respostas_erro
from app.api.schemas.paginacao import LimitParam, PageParam, Pagina
from app.api.schemas.pagamentos import PagamentoOut
from app.api.schemas.pedidos import CancelamentoIn, PedidoCreate, PedidoOut, PedidoResumo, StatusUpdate
from app.application import pagamentos as pagamentos_casos_de_uso
from app.application import pedidos as casos_de_uso
from app.domain.enums import CanalPedido, Perfil, StatusPedido
from app.infrastructure.db.models import Pedido, Usuario
from app.infrastructure.db.repositories.pedidos import FiltrosPedido

router = APIRouter(prefix="/pedidos", tags=["Pedidos"])

PedidoId = Annotated[int, Path(gt=0, description="Id do pedido")]

_DETALHE_PEDIDO = "/pedidos/{id}"


@router.post(
    "",
    response_model=PedidoOut,
    status_code=status.HTTP_201_CREATED,
    summary="Cria um pedido e reserva o estoque (UC04)",
    description=(
        "**CLIENTE** (canais APP, WEB, TOTEM, PICKUP) ou **ATENDENTE** (canal BALCAO, na própria unidade).\n\n"
        "O total é calculado pela API com o preço do cardápio da unidade. Produtos repetidos têm as "
        "quantidades somadas. O estoque é verificado e reservado numa única transação: se algum item "
        "faltar, nada é gravado."
    ),
    responses=respostas_erro(400, 401, 403, 404, 409, 422, rota="/pedidos", exemplos={
        403: {"error": "ACESSO_NEGADO", "message": "O atendente só registra pedidos da própria unidade."},
        404: {"error": "PRODUTO_NAO_ENCONTRADO", "message": "Um ou mais produtos não existem no cardápio desta unidade.",
              "details": [{"field": "itens[0].produtoId", "issue": "Produto 9999 não existe no cardápio desta unidade"}]},
        409: {"error": "ESTOQUE_INSUFICIENTE", "message": "Não há quantidade suficiente para um ou mais itens.",
              "details": [{"field": "itens[0].quantidade", "issue": "Bolo de macaxeira: solicitado 5, disponível 2"}]},
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "canalPedido", "issue": "Campo obrigatório"}]},
    }),
)
def criar_pedido(
    dados: PedidoCreate,
    db: DbSession,
    request_id: RequestId,
    usuario: Annotated[Usuario, Depends(exigir_perfis(Perfil.CLIENTE, Perfil.ATENDENTE))],
) -> Pedido:
    return casos_de_uso.criar_pedido(db, usuario, casos_de_uso.NovoPedido(
        unidade_id=dados.unidade_id,
        canal_pedido=dados.canal_pedido,
        itens=[(i.produto_id, i.quantidade) for i in dados.itens],
        cliente_id=dados.cliente_id,
    ), request_id)


@router.get(
    "",
    response_model=Pagina[PedidoResumo],
    summary="Lista pedidos com filtros e paginação",
    description=(
        "Escopo automático: **CLIENTE** vê só os próprios pedidos; **ATENDENTE, COZINHA e GERENTE** veem os "
        "da própria unidade; **ADMIN** vê todos e pode filtrar por `unidadeId`. Mais recentes primeiro.\n\n"
        "Exemplos: `?canalPedido=TOTEM&status=AGUARDANDO_PAGAMENTO` · fila da cozinha: `?status=PAGO`"
    ),
    responses=respostas_erro(401, 422, rota="/pedidos", exemplos={
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "canalPedido",
                           "issue": "Valor inválido. Aceitos: 'APP', 'TOTEM', 'BALCAO', 'PICKUP' or 'WEB'"}]},
    }),
)
def listar_pedidos(
    db: DbSession,
    usuario: UsuarioAtual,
    canal_pedido: Annotated[CanalPedido | None, Query(alias="canalPedido")] = None,
    status_pedido: Annotated[StatusPedido | None, Query(alias="status")] = None,
    unidade_id: Annotated[int | None, Query(alias="unidadeId", gt=0, description="Somente ADMIN")] = None,
    data_inicio: Annotated[datetime | None, Query(alias="dataInicio", description="ISO 8601")] = None,
    data_fim: Annotated[datetime | None, Query(alias="dataFim", description="ISO 8601")] = None,
    page: PageParam = 1,
    limit: LimitParam = 10,
) -> Pagina[PedidoResumo]:
    filtros = FiltrosPedido(canal_pedido=canal_pedido, status=status_pedido, unidade_id=unidade_id,
                            data_inicio=data_inicio, data_fim=data_fim)
    pagina = casos_de_uso.listar_pedidos(db, usuario, filtros, page, limit)
    itens = [PedidoResumo.model_validate(p) for p in pagina.itens]
    return Pagina[PedidoResumo].montar(itens, pagina.total, page, limit)


@router.get(
    "/{id}",
    response_model=PedidoOut,
    summary="Detalha um pedido",
    responses=respostas_erro(401, 403, 404, 422, rota=_DETALHE_PEDIDO, exemplos={
        403: {"error": "ACESSO_NEGADO", "message": "Você não tem acesso a este pedido."},
        404: {"error": "PEDIDO_NAO_ENCONTRADO", "message": "Pedido 9999 não encontrado."},
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "id", "issue": "Deve ser maior que 0"}]},
    }),
)
def obter_pedido(id: PedidoId, db: DbSession, usuario: UsuarioAtual) -> Pedido:
    return casos_de_uso.obter_pedido(db, usuario, id)


@router.patch(
    "/{id}/status",
    response_model=PedidoOut,
    summary="Avança o status do pedido (UC10)",
    description=(
        "| De → Para | Perfil |\n|---|---|\n"
        "| PAGO → EM_PREPARO | COZINHA |\n| EM_PREPARO → PRONTO | COZINHA |\n| PRONTO → ENTREGUE | ATENDENTE |\n\n"
        "Transição inexistente → **409 TRANSICAO_INVALIDA**. Transição existente, mas de outro perfil → "
        "**403 ACESSO_NEGADO**. `PAGO` só pelo pagamento; `CANCELADO` só pelo cancelamento."
    ),
    responses=respostas_erro(401, 403, 404, 409, 422, rota="/pedidos/{id}/status", exemplos={
        403: {"error": "ACESSO_NEGADO", "message": "A transição PAGO → EM_PREPARO é exclusiva do perfil COZINHA."},
        404: {"error": "PEDIDO_NAO_ENCONTRADO", "message": "Pedido 9999 não encontrado."},
        409: {"error": "TRANSICAO_INVALIDA",
              "message": "Não é possível mudar o pedido de AGUARDANDO_PAGAMENTO para PRONTO.",
              "details": [{"field": "status",
                           "issue": "Não há mudança de status manual a partir de AGUARDANDO_PAGAMENTO"}]},
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "status", "issue": "Campo obrigatório"}]},
    }),
)
def alterar_status(id: PedidoId, dados: StatusUpdate, db: DbSession, request_id: RequestId,
                   usuario: UsuarioAtual) -> Pedido:
    return casos_de_uso.alterar_status(db, usuario, id, dados.status, request_id)


@router.post(
    "/{id}/cancelamentos",
    response_model=PedidoOut,
    status_code=status.HTTP_200_OK,
    summary="Cancela o pedido e devolve o estoque (UC07)",
    description=(
        "| Status atual | Quem pode cancelar |\n|---|---|\n"
        "| AGUARDANDO_PAGAMENTO | CLIENTE (dono), ATENDENTE, GERENTE |\n"
        "| PAGO | Somente GERENTE (estorno do pagamento apenas documentado) |\n"
        "| Demais | Ninguém → 409 PEDIDO_NAO_CANCELAVEL |\n\n"
        "O estoque reservado volta na mesma transação, e o cancelamento é auditado."
    ),
    responses=respostas_erro(401, 403, 404, 409, 422, rota="/pedidos/{id}/cancelamentos", exemplos={
        403: {"error": "ACESSO_NEGADO",
              "message": "Pedidos com status PAGO só podem ser cancelados pelo perfil GERENTE."},
        404: {"error": "PEDIDO_NAO_ENCONTRADO", "message": "Pedido 9999 não encontrado."},
        409: {"error": "PEDIDO_NAO_CANCELAVEL", "message": "Pedidos com status EM_PREPARO não podem ser cancelados."},
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "motivo", "issue": "Campo obrigatório"}]},
    }),
)
def cancelar_pedido(id: PedidoId, dados: CancelamentoIn, db: DbSession, request_id: RequestId,
                    usuario: UsuarioAtual) -> Pedido:
    return casos_de_uso.cancelar_pedido(db, usuario, id, dados.motivo, request_id)


@router.get(
    "/{id}/pagamentos",
    response_model=list[PagamentoOut],
    summary="Tentativas de pagamento do pedido",
    responses=respostas_erro(401, 403, 404, 422, rota="/pedidos/{id}/pagamentos", exemplos={
        403: {"error": "ACESSO_NEGADO", "message": "Você não tem acesso a este pedido."},
        404: {"error": "PEDIDO_NAO_ENCONTRADO", "message": "Pedido 9999 não encontrado."},
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "id", "issue": "Deve ser maior que 0"}]},
    }),
)
def listar_pagamentos(id: PedidoId, db: DbSession, usuario: UsuarioAtual) -> list:
    return pagamentos_casos_de_uso.listar_pagamentos_do_pedido(db, usuario, id)
