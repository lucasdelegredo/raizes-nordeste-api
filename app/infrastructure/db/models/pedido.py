"""Fluxo crítico: pedidos, itens e pagamentos."""
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Integer, SmallInteger, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import CanalPedido, StatusPagamento, StatusPedido
from app.infrastructure.db.base import Base, Dinheiro, atualizado_em, criado_em, pg_enum, pk
from app.infrastructure.db.models.rede import Produto


class Pedido(Base):
    __tablename__ = "pedidos"

    id: Mapped[int] = pk()
    unidade_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("unidades.id"))
    cliente_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("usuarios.id"), index=True)
    criado_por_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("usuarios.id"))
    canal_pedido: Mapped[CanalPedido] = mapped_column(pg_enum(CanalPedido, "canal_pedido_enum"))
    status: Mapped[StatusPedido] = mapped_column(
        pg_enum(StatusPedido, "status_pedido_enum"), server_default=StatusPedido.AGUARDANDO_PAGAMENTO.value
    )
    total: Mapped[Decimal] = mapped_column(Dinheiro)
    tentativas_recusadas: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    criado_em: Mapped[datetime] = criado_em()
    atualizado_em: Mapped[datetime] = atualizado_em()

    itens: Mapped[list["ItemPedido"]] = relationship(
        back_populates="pedido", cascade="all, delete-orphan", lazy="selectin", order_by="ItemPedido.id"
    )
    pagamentos: Mapped[list["Pagamento"]] = relationship(
        back_populates="pedido", lazy="selectin", order_by="Pagamento.id"
    )

    @property
    def quantidade_itens(self) -> int:
        return sum(item.quantidade for item in self.itens)

    __table_args__ = (
        CheckConstraint("total >= 0", name="total_nao_negativo"),
        CheckConstraint("tentativas_recusadas BETWEEN 0 AND 3", name="tentativas_recusadas_ate_3"),
        Index("ix_pedidos_canal_pedido_status", "canal_pedido", "status"),   # filtro por canal (RF13)
        Index("ix_pedidos_unidade_id_status", "unidade_id", "status"),       # fila da cozinha/balcão
    )


class ItemPedido(Base):
    """Preço copiado no momento da compra: mudança no cardápio não altera pedidos antigos (RN05)."""
    __tablename__ = "itens_pedido"

    id: Mapped[int] = pk()
    pedido_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("pedidos.id", ondelete="CASCADE"))
    produto_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("produtos.id"))
    quantidade: Mapped[int] = mapped_column(Integer)
    preco_unitario: Mapped[Decimal] = mapped_column(Dinheiro)
    subtotal: Mapped[Decimal] = mapped_column(Dinheiro)

    pedido: Mapped[Pedido] = relationship(back_populates="itens")
    produto: Mapped[Produto] = relationship(lazy="joined")

    @property
    def nome(self) -> str:
        return self.produto.nome

    __table_args__ = (
        UniqueConstraint("pedido_id", "produto_id"),
        CheckConstraint("quantidade > 0", name="quantidade_positiva"),
        CheckConstraint("preco_unitario > 0", name="preco_unitario_positivo"),
        CheckConstraint("subtotal >= 0", name="subtotal_nao_negativo"),
    )


class Pagamento(Base):
    """Cada tentativa de pagamento é um registro (pagamento desacoplado do pedido)."""
    __tablename__ = "pagamentos"

    id: Mapped[int] = pk()
    pedido_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("pedidos.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), unique=True)  # RN08
    valor: Mapped[Decimal] = mapped_column(Dinheiro)
    status: Mapped[StatusPagamento] = mapped_column(
        pg_enum(StatusPagamento, "status_pagamento_enum"), server_default=StatusPagamento.PENDENTE.value
    )
    gateway_transacao_id: Mapped[str | None] = mapped_column(String(80))
    motivo_recusa: Mapped[str | None] = mapped_column(String(255))
    payload_enviado: Mapped[dict[str, Any]] = mapped_column(JSONB)
    payload_recebido: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    criado_em: Mapped[datetime] = criado_em()
    atualizado_em: Mapped[datetime] = atualizado_em()

    pedido: Mapped[Pedido] = relationship(back_populates="pagamentos")

    __table_args__ = (CheckConstraint("valor > 0", name="valor_positivo"),)
