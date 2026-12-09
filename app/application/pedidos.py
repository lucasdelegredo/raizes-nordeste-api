"""Casos de uso de pedidos (UC04, UC06, UC07, UC10, UC11).

Cada caso de uso orquestra: valida as regras do domínio, usa os repositórios, grava a
auditoria e confirma a transação. Se qualquer passo falhar, nada é gravado (rollback).
"""
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy.orm import Session

from app.domain import pedidos as regras
from app.domain.enums import CanalPedido, Perfil, StatusPedido, TipoMovimentacaoEstoque
from app.domain.exceptions import AcessoNegado, Detalhe, NaoEncontrado, RegraDeNegocio, Validacao
from app.infrastructure.audit import auditoria
from app.infrastructure.db.models import ItemPedido, MovimentacaoEstoque, Pedido, Usuario
from app.infrastructure.db.repositories import pedidos as repo
from app.infrastructure.db.repositories import usuarios as repo_usuarios

PERFIS_DE_LOJA = {Perfil.ATENDENTE, Perfil.COZINHA, Perfil.GERENTE}


@dataclass
class NovoPedido:
    unidade_id: int
    canal_pedido: CanalPedido
    itens: list[tuple[int, int]]          # [(produto_id, quantidade)] na ordem do request
    cliente_id: int | None = None


@dataclass
class Pagina:
    itens: list = field(default_factory=list)
    total: int = 0


# --- Regras de acesso ----------------------------------------------------------------

def verificar_acesso(usuario: Usuario, pedido: Pedido) -> None:
    """CLIENTE: só os próprios pedidos. Funcionário de loja: só os da própria unidade. ADMIN: todos."""
    if usuario.perfil == Perfil.ADMIN:
        return
    if usuario.perfil == Perfil.CLIENTE and pedido.cliente_id == usuario.id:
        return
    if usuario.perfil in PERFIS_DE_LOJA and pedido.unidade_id == usuario.unidade_id:
        return
    raise AcessoNegado("ACESSO_NEGADO", "Você não tem acesso a este pedido.")


def _carregar_pedido(db: Session, usuario: Usuario, pedido_id: int, travar: bool = False) -> Pedido:
    pedido = repo.buscar_pedido(db, pedido_id, travar=travar)
    if pedido is None:
        raise NaoEncontrado("PEDIDO_NAO_ENCONTRADO", f"Pedido {pedido_id} não encontrado.")
    verificar_acesso(usuario, pedido)
    return pedido


def _retrato(pedido: Pedido) -> dict:
    """Estado do pedido gravado na auditoria (valores em texto: JSON não tem Decimal)."""
    return {
        "status": pedido.status.value,
        "canalPedido": pedido.canal_pedido.value,
        "unidadeId": pedido.unidade_id,
        "clienteId": pedido.cliente_id,
        "total": str(pedido.total),
        "itens": [{"produtoId": i.produto_id, "quantidade": i.quantidade} for i in pedido.itens],
    }


# --- UC04: realizar pedido ------------------------------------------------------------

def _resolver_cliente(db: Session, usuario: Usuario, cliente_id: int | None) -> int | None:
    """RN04: o CLIENTE é sempre o dono (vem do token). O ATENDENTE pode identificar um cliente."""
    if usuario.perfil == Perfil.CLIENTE:
        return usuario.id
    if cliente_id is None:
        return None  # pedido de balcão anônimo (minimização LGPD)
    cliente = repo_usuarios.buscar_por_id(db, cliente_id)
    if cliente is None or cliente.perfil != Perfil.CLIENTE or not cliente.ativo:
        raise Validacao("VALIDACAO", "Um ou mais campos são inválidos.",
                        [Detalhe("clienteId", f"Cliente {cliente_id} não encontrado")])
    return cliente.id


def criar_pedido(db: Session, usuario: Usuario, dados: NovoPedido, request_id: str | None = None) -> Pedido:
    # 1. Canal compatível com o perfil (RN03)
    regras.validar_canal(usuario.perfil, dados.canal_pedido)

    # 2. Funcionário só registra pedidos da própria unidade
    if usuario.perfil == Perfil.ATENDENTE and dados.unidade_id != usuario.unidade_id:
        raise AcessoNegado("ACESSO_NEGADO", "O atendente só registra pedidos da própria unidade.")

    # 3. Unidade existe e está ativa (RN02)
    if repo_usuarios.buscar_unidade_ativa(db, dados.unidade_id) is None:
        raise NaoEncontrado("UNIDADE_NAO_ENCONTRADA", "Unidade não encontrada ou inativa.",
                            [Detalhe("unidadeId", f"Unidade {dados.unidade_id} não existe")])

    cliente_id = _resolver_cliente(db, usuario, dados.cliente_id)

    # 4. Produtos existem no cardápio da unidade e estão disponíveis
    consolidado = regras.consolidar_itens(dados.itens)
    produto_ids = sorted(consolidado)
    cardapio = repo.buscar_itens_cardapio(db, dados.unidade_id, produto_ids)

    fora_do_cardapio = [
        Detalhe(f"itens[{indice}].produtoId", f"Produto {pid} não existe no cardápio desta unidade")
        for pid, (_, indice) in consolidado.items() if pid not in cardapio
    ]
    if fora_do_cardapio:
        raise NaoEncontrado("PRODUTO_NAO_ENCONTRADO",
                            "Um ou mais produtos não existem no cardápio desta unidade.", fora_do_cardapio)

    indisponiveis = [
        Detalhe(f"itens[{indice}].produtoId", f"{cardapio[pid].produto.nome} está indisponível no momento")
        for pid, (_, indice) in consolidado.items() if not cardapio[pid].disponivel
    ]
    if indisponiveis:
        raise RegraDeNegocio("PRODUTO_INDISPONIVEL", "Um ou mais produtos estão indisponíveis.", indisponiveis)

    # 5. Trava o estoque (FOR UPDATE) e confere o saldo de TODOS os itens antes de gravar
    estoques = repo.travar_estoques(db, dados.unidade_id, produto_ids)
    faltando = []
    for pid, (quantidade, indice) in consolidado.items():
        disponivel = estoques[pid].quantidade if pid in estoques else 0
        if quantidade > disponivel:
            faltando.append(Detalhe(
                f"itens[{indice}].quantidade",
                f"{cardapio[pid].produto.nome}: solicitado {quantidade}, disponível {disponivel}",
            ))
    if faltando:
        raise RegraDeNegocio("ESTOQUE_INSUFICIENTE", "Não há quantidade suficiente para um ou mais itens.", faltando)

    # 6. Monta o pedido com o preço do cardápio da unidade (RN05: nunca o valor enviado)
    pedido = Pedido(
        unidade_id=dados.unidade_id, cliente_id=cliente_id, criado_por_id=usuario.id,
        canal_pedido=dados.canal_pedido, status=StatusPedido.AGUARDANDO_PAGAMENTO, total=Decimal("0.00"),
    )
    for pid in produto_ids:
        quantidade, _ = consolidado[pid]
        item_cardapio = cardapio[pid]
        pedido.itens.append(ItemPedido(
            produto_id=pid, produto=item_cardapio.produto, quantidade=quantidade,
            preco_unitario=item_cardapio.preco,
            subtotal=regras.calcular_subtotal(item_cardapio.preco, quantidade),
        ))
    pedido.total = regras.calcular_total([i.subtotal for i in pedido.itens])
    db.add(pedido)
    db.flush()  # gera o id do pedido

    # 7. Reserva o estoque (RN06) e registra cada movimentação
    for item in pedido.itens:
        estoque = estoques[item.produto_id]
        estoque.quantidade -= item.quantidade
        db.add(MovimentacaoEstoque(
            estoque_id=estoque.id, tipo=TipoMovimentacaoEstoque.RESERVA, quantidade=item.quantidade,
            pedido_id=pedido.id, usuario_id=usuario.id, motivo=f"Reserva do pedido {pedido.id}",
        ))

    # 8. Auditoria e confirmação: tudo ou nada
    auditoria.registrar(db, acao="PEDIDO_CRIADO", entidade="pedido", entidade_id=pedido.id,
                        usuario_id=usuario.id, depois=_retrato(pedido), request_id=request_id)
    db.commit()
    db.refresh(pedido)
    return pedido


# --- UC06 / UC11: consultar -------------------------------------------------------------

def obter_pedido(db: Session, usuario: Usuario, pedido_id: int) -> Pedido:
    return _carregar_pedido(db, usuario, pedido_id)


def listar_pedidos(db: Session, usuario: Usuario, filtros: repo.FiltrosPedido, page: int, limit: int) -> Pagina:
    if filtros.data_inicio and filtros.data_fim and filtros.data_inicio > filtros.data_fim:
        raise Validacao("VALIDACAO", "Um ou mais campos são inválidos.",
                        [Detalhe("dataInicio", "Deve ser anterior ou igual a dataFim")])

    # Escopo automático por perfil: o filtro do usuário nunca amplia o que ele pode ver.
    if usuario.perfil == Perfil.CLIENTE:
        filtros.cliente_id, filtros.unidade_id = usuario.id, None
    elif usuario.perfil in PERFIS_DE_LOJA:
        filtros.unidade_id = usuario.unidade_id

    itens, total = repo.listar_pedidos(db, filtros, page, limit)
    return Pagina(itens=itens, total=total)


# --- UC10: atualizar status -------------------------------------------------------------

def alterar_status(db: Session, usuario: Usuario, pedido_id: int, novo: StatusPedido,
                   request_id: str | None = None) -> Pedido:
    pedido = _carregar_pedido(db, usuario, pedido_id, travar=True)
    regras.validar_transicao(pedido.status, novo, usuario.perfil)

    antes = {"status": pedido.status.value}
    pedido.status = novo
    auditoria.registrar(db, acao="STATUS_ALTERADO", entidade="pedido", entidade_id=pedido.id,
                        usuario_id=usuario.id, antes=antes, depois={"status": novo.value}, request_id=request_id)
    db.commit()
    db.refresh(pedido)
    return pedido


# --- UC07: cancelar --------------------------------------------------------------------

def cancelar_e_devolver_estoque(db: Session, pedido: Pedido, usuario_id: int | None, motivo: str,
                                request_id: str | None = None) -> None:
    """Cancela e devolve o estoque reservado (RN07), sem confirmar a transação.
    Reutilizado pelo pagamento na 3ª recusa (usuario_id=None → ação do sistema)."""
    estoques = repo.travar_estoques(db, pedido.unidade_id, sorted(i.produto_id for i in pedido.itens))
    for item in pedido.itens:
        estoque = estoques[item.produto_id]
        estoque.quantidade += item.quantidade
        db.add(MovimentacaoEstoque(
            estoque_id=estoque.id, tipo=TipoMovimentacaoEstoque.ESTORNO_RESERVA, quantidade=item.quantidade,
            pedido_id=pedido.id, usuario_id=usuario_id, motivo=f"Cancelamento do pedido {pedido.id}",
        ))
    antes = {"status": pedido.status.value}
    pedido.status = StatusPedido.CANCELADO
    auditoria.registrar(db, acao="PEDIDO_CANCELADO", entidade="pedido", entidade_id=pedido.id,
                        usuario_id=usuario_id, antes=antes,
                        depois={"status": StatusPedido.CANCELADO.value, "motivo": motivo,
                                "estoqueDevolvido": [{"produtoId": i.produto_id, "quantidade": i.quantidade}
                                                     for i in pedido.itens]},
                        request_id=request_id)


def cancelar_pedido(db: Session, usuario: Usuario, pedido_id: int, motivo: str,
                    request_id: str | None = None) -> Pedido:
    pedido = _carregar_pedido(db, usuario, pedido_id, travar=True)
    regras.validar_cancelamento(pedido.status, usuario.perfil)
    cancelar_e_devolver_estoque(db, pedido, usuario.id, motivo.strip(), request_id)
    db.commit()
    db.refresh(pedido)
    return pedido
