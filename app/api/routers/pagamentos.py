from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Response, status

from app.api.deps import DbSession, GatewayPagamento, RequestId, UsuarioAtual, exigir_perfis
from app.api.schemas.base import respostas_erro
from app.api.schemas.pagamentos import PagamentoCreate, PagamentoOut, PagamentoResultado
from app.application import pagamentos as casos_de_uso
from app.domain.enums import Perfil
from app.infrastructure.db.models import Pagamento, Usuario

router = APIRouter(prefix="/pagamentos", tags=["Pagamentos"])

IdempotencyKey = Annotated[str, Header(
    alias="Idempotency-Key", min_length=8, max_length=80, pattern=r"^[A-Za-z0-9\-_]+$",
    description="Obrigatório. Identificador único da tentativa (ex.: um UUID). Repetir a mesma chave "
                "devolve o mesmo resultado, sem cobrar de novo.",
    examples=["3f8a1c52-9d4e-4b7a-8c21-6e5f0a9b7d13"],
)]


@router.post(
    "",
    response_model=PagamentoResultado,
    status_code=status.HTTP_201_CREATED,
    summary="Solicita o pagamento do pedido ao gateway mock (UC05)",
    description=(
        "**CLIENTE** (dono do pedido) ou **ATENDENTE** (unidade do pedido). O valor cobrado é sempre o total "
        "do pedido.\n\n"
        "| `tokenPagamento` | Resultado |\n|---|---|\n"
        "| `tok_aprovado` | **201** APROVADO, pedido vai para PAGO |\n"
        "| `tok_recusado` | **201** RECUSADO, pedido continua aguardando (na 3ª recusa é cancelado e o estoque volta) |\n"
        "| `tok_timeout` | **502** GATEWAY_INDISPONIVEL, pedido inalterado; repita com a mesma chave |\n"
        "| outro valor | **201** RECUSADO (token inválido) |\n\n"
        "Por que 201 também na recusa? A tentativa de pagamento foi **criada e registrada**; o resultado de "
        "negócio vem no campo `status`.\n\n"
        "**Idempotência:** a mesma `Idempotency-Key` já concluída devolve **200** com o mesmo pagamento, sem "
        "chamar o gateway de novo."
    ),
    responses={
        200: {"model": PagamentoResultado, "description": "Repetição idempotente: pagamento já registrado"},
        **respostas_erro(400, 401, 403, 404, 409, 422, 502, rota="/pagamentos", exemplos={
            403: {"error": "ACESSO_NEGADO", "message": "Você não tem acesso a este pedido."},
            404: {"error": "PEDIDO_NAO_ENCONTRADO", "message": "Pedido 9999 não encontrado.",
                  "details": [{"field": "pedidoId", "issue": "Pedido 9999 não existe"}]},
            409: {"error": "PEDIDO_NAO_AGUARDA_PAGAMENTO", "message": "O pedido está PAGO e não aguarda pagamento."},
            422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
                  "details": [{"field": "Idempotency-Key", "issue": "Campo obrigatório"}]},
            502: {"error": "GATEWAY_INDISPONIVEL",
                  "message": "O serviço de pagamento não respondeu. O pedido continua aguardando pagamento; "
                             "tente novamente com a mesma Idempotency-Key."},
        }),
    },
)
def solicitar_pagamento(
    dados: PagamentoCreate,
    idempotency_key: IdempotencyKey,
    response: Response,
    db: DbSession,
    gateway: GatewayPagamento,
    request_id: RequestId,
    usuario: Annotated[Usuario, Depends(exigir_perfis(Perfil.CLIENTE, Perfil.ATENDENTE))],
) -> PagamentoResultado:
    resultado = casos_de_uso.solicitar_pagamento(
        db, gateway, usuario, dados.pedido_id, dados.token_pagamento, idempotency_key, request_id
    )
    if resultado.repetido:
        response.status_code = status.HTTP_200_OK
    return PagamentoResultado(
        **PagamentoOut.model_validate(resultado.pagamento).model_dump(),
        status_pedido=resultado.pedido.status,
        tentativas_restantes=resultado.tentativas_restantes,
        mensagem=resultado.mensagem,
    )


@router.get(
    "/{id}",
    response_model=PagamentoOut,
    summary="Consulta um pagamento",
    responses=respostas_erro(401, 403, 404, 422, rota="/pagamentos/{id}", exemplos={
        403: {"error": "ACESSO_NEGADO", "message": "Você não tem acesso a este pedido."},
        404: {"error": "RECURSO_NAO_ENCONTRADO", "message": "Pagamento 9999 não encontrado."},
        422: {"error": "VALIDACAO", "message": "Um ou mais campos são inválidos.",
              "details": [{"field": "id", "issue": "Deve ser maior que 0"}]},
    }),
)
def obter_pagamento(id: Annotated[int, Path(gt=0)], db: DbSession, usuario: UsuarioAtual) -> Pagamento:
    return casos_de_uso.obter_pagamento(db, usuario, id)
