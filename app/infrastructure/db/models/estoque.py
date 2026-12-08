"""Estoque por unidade: saldo + histórico de movimentações."""
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import TipoMovimentacaoEstoque
from app.infrastructure.db.base import Base, atualizado_em, criado_em, pg_enum, pk
from app.infrastructure.db.models.rede import Produto


class Estoque(Base):
    __tablename__ = "estoques"

    id: Mapped[int] = pk()
    unidade_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("unidades.id"))
    produto_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("produtos.id"))
    quantidade: Mapped[int] = mapped_column(Integer, server_default="0")
    atualizado_em: Mapped[datetime] = atualizado_em()

    produto: Mapped[Produto] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("unidade_id", "produto_id"),
        # Segunda barreira: o domínio já impede, mas o banco também não aceita saldo negativo.
        CheckConstraint("quantidade >= 0", name="quantidade_nao_negativa"),
    )


class MovimentacaoEstoque(Base):
    __tablename__ = "movimentacoes_estoque"

    id: Mapped[int] = pk()
    estoque_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("estoques.id"), index=True)
    tipo: Mapped[TipoMovimentacaoEstoque] = mapped_column(pg_enum(TipoMovimentacaoEstoque, "tipo_mov_enum"))
    quantidade: Mapped[int] = mapped_column(Integer)
    pedido_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("pedidos.id"))
    usuario_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("usuarios.id"))
    motivo: Mapped[str | None] = mapped_column(String(255))
    criado_em: Mapped[datetime] = criado_em()

    __table_args__ = (CheckConstraint("quantidade > 0", name="quantidade_positiva"),)
