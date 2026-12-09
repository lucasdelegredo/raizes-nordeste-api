"""Regras de negócio do pedido (RN03, RN11, cancelamento). Python puro: sem banco e sem HTTP."""
from decimal import ROUND_HALF_UP, Decimal

from app.domain.enums import CanalPedido, Perfil, StatusPedido
from app.domain.exceptions import AcessoNegado, Detalhe, RegraDeNegocio, Validacao

S = StatusPedido

# --- RN03: canal × perfil -------------------------------------------------------------
CANAIS_POR_PERFIL: dict[Perfil, set[CanalPedido]] = {
    Perfil.CLIENTE: {CanalPedido.APP, CanalPedido.WEB, CanalPedido.TOTEM, CanalPedido.PICKUP},
    Perfil.ATENDENTE: {CanalPedido.BALCAO},
}


def validar_canal(perfil: Perfil, canal: CanalPedido) -> None:
    permitidos = CANAIS_POR_PERFIL.get(perfil, set())
    if canal not in permitidos:
        aceitos = ", ".join(sorted(c.value for c in permitidos)) or "nenhum"
        raise Validacao(
            "CANAL_INVALIDO_PARA_PERFIL",
            f"O canal {canal.value} não pode ser usado pelo perfil {perfil.value}.",
            [Detalhe("canalPedido", f"Canais aceitos para {perfil.value}: {aceitos}")],
        )


# --- RN11: máquina de estados ---------------------------------------------------------
# Transições feitas por PATCH /pedidos/{id}/status e quem pode executá-las.
# AGUARDANDO_PAGAMENTO → PAGO só acontece pelo pagamento aprovado (sistema),
# e → CANCELADO só pelo endpoint de cancelamento.
TRANSICOES_DE_STATUS: dict[tuple[StatusPedido, StatusPedido], set[Perfil]] = {
    (S.PAGO, S.EM_PREPARO): {Perfil.COZINHA},
    (S.EM_PREPARO, S.PRONTO): {Perfil.COZINHA},
    (S.PRONTO, S.ENTREGUE): {Perfil.ATENDENTE},
}

# Cancelamento: status atual → perfis que podem cancelar.
CANCELAMENTO_PERMITIDO: dict[StatusPedido, set[Perfil]] = {
    S.AGUARDANDO_PAGAMENTO: {Perfil.CLIENTE, Perfil.ATENDENTE, Perfil.GERENTE},
    S.PAGO: {Perfil.GERENTE},  # estorno do pagamento: apenas documentado
}


def validar_transicao(atual: StatusPedido, novo: StatusPedido, perfil: Perfil) -> None:
    """Transição inexistente → 409. Transição existente sem permissão do perfil → 403."""
    perfis = TRANSICOES_DE_STATUS.get((atual, novo))
    if perfis is None:
        raise RegraDeNegocio(
            "TRANSICAO_INVALIDA",
            f"Não é possível mudar o pedido de {atual.value} para {novo.value}.",
            [Detalhe("status", _proximos_status_texto(atual))],
        )
    if perfil not in perfis:
        raise AcessoNegado(
            "ACESSO_NEGADO",
            f"A transição {atual.value} → {novo.value} é exclusiva do perfil "
            f"{' ou '.join(sorted(p.value for p in perfis))}.",
        )


def validar_cancelamento(atual: StatusPedido, perfil: Perfil) -> None:
    perfis = CANCELAMENTO_PERMITIDO.get(atual)
    if perfis is None:
        raise RegraDeNegocio(
            "PEDIDO_NAO_CANCELAVEL",
            f"Pedidos com status {atual.value} não podem ser cancelados.",
        )
    if perfil not in perfis:
        raise AcessoNegado(
            "ACESSO_NEGADO",
            f"Pedidos com status {atual.value} só podem ser cancelados pelo perfil "
            f"{' ou '.join(sorted(p.value for p in perfis))}.",
        )


def _proximos_status_texto(atual: StatusPedido) -> str:
    proximos = sorted(novo.value for (de, novo) in TRANSICOES_DE_STATUS if de == atual)
    return f"A partir de {atual.value}, o próximo status permitido é: {', '.join(proximos)}" if proximos \
        else f"Não há mudança de status manual a partir de {atual.value}"


# --- RN05: valores calculados no back-end ---------------------------------------------
CENTAVOS = Decimal("0.01")


def calcular_subtotal(preco_unitario: Decimal, quantidade: int) -> Decimal:
    return (preco_unitario * quantidade).quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def calcular_total(subtotais: list[Decimal]) -> Decimal:
    return sum(subtotais, Decimal("0.00")).quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def consolidar_itens(itens: list[tuple[int, int]]) -> dict[int, tuple[int, int]]:
    """Soma quantidades de produtos repetidos.
    Retorna {produto_id: (quantidade_total, índice da 1ª ocorrência no request)}."""
    consolidado: dict[int, tuple[int, int]] = {}
    for indice, (produto_id, quantidade) in enumerate(itens):
        qtd_atual, primeiro = consolidado.get(produto_id, (0, indice))
        consolidado[produto_id] = (qtd_atual + quantidade, primeiro)
    return consolidado
