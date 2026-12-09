"""Consultas de pedidos, cardápio e estoque usadas pelos casos de uso."""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.enums import CanalPedido, StatusPedido
from app.infrastructure.db.models import Estoque, ItemCardapio, Pedido, Produto


def buscar_itens_cardapio(db: Session, unidade_id: int, produto_ids: list[int]) -> dict[int, ItemCardapio]:
    """Itens do cardápio da unidade cujo produto está ativo no catálogo."""
    itens = db.scalars(
        select(ItemCardapio)
        .join(Produto, Produto.id == ItemCardapio.produto_id)
        .where(ItemCardapio.unidade_id == unidade_id, ItemCardapio.produto_id.in_(produto_ids),
               Produto.ativo.is_(True))
    ).all()
    return {item.produto_id: item for item in itens}


def travar_estoques(db: Session, unidade_id: int, produto_ids: list[int]) -> dict[int, Estoque]:
    """SELECT ... FOR UPDATE: trava as linhas de estoque até o fim da transação.

    Dois pedidos simultâneos pelo mesmo item esperam um pelo outro, em vez de os dois
    lerem o mesmo saldo e venderem a mesma última unidade. A ordenação por produto_id
    faz todas as transações travarem as linhas na mesma ordem, evitando deadlock.
    """
    estoques = db.scalars(
        select(Estoque)
        .where(Estoque.unidade_id == unidade_id, Estoque.produto_id.in_(produto_ids))
        .order_by(Estoque.produto_id)
        # "OF estoques": trava só as linhas de estoque. O produto vem junto por LEFT JOIN
        # (relationship lazy="joined"), e o PostgreSQL não aceita FOR UPDATE no lado opcional do join.
        .with_for_update(of=Estoque)
    ).all()
    return {e.produto_id: e for e in estoques}


def buscar_pedido(db: Session, pedido_id: int, travar: bool = False) -> Pedido | None:
    return db.get(Pedido, pedido_id, with_for_update=travar)


@dataclass
class FiltrosPedido:
    canal_pedido: CanalPedido | None = None
    status: StatusPedido | None = None
    unidade_id: int | None = None
    cliente_id: int | None = None
    data_inicio: datetime | None = None
    data_fim: datetime | None = None


def listar_pedidos(db: Session, f: FiltrosPedido, page: int, limit: int) -> tuple[list[Pedido], int]:
    condicoes = []
    if f.canal_pedido:
        condicoes.append(Pedido.canal_pedido == f.canal_pedido)
    if f.status:
        condicoes.append(Pedido.status == f.status)
    if f.unidade_id is not None:
        condicoes.append(Pedido.unidade_id == f.unidade_id)
    if f.cliente_id is not None:
        condicoes.append(Pedido.cliente_id == f.cliente_id)
    if f.data_inicio:
        condicoes.append(Pedido.criado_em >= f.data_inicio)
    if f.data_fim:
        condicoes.append(Pedido.criado_em <= f.data_fim)

    total = db.scalar(select(func.count()).select_from(Pedido).where(*condicoes)) or 0
    pedidos = db.scalars(
        select(Pedido).where(*condicoes).order_by(Pedido.criado_em.desc(), Pedido.id.desc())
        .offset((page - 1) * limit).limit(limit)
    ).all()
    return list(pedidos), total
