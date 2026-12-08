"""Rede e catálogo: unidades, produtos e cardápio por unidade."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, String, Text, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import TipoUnidade
from app.infrastructure.db.base import Base, Dinheiro, criado_em, pg_enum, pk


class Unidade(Base):
    __tablename__ = "unidades"

    id: Mapped[int] = pk()
    nome: Mapped[str] = mapped_column(String(120), unique=True)
    cidade: Mapped[str] = mapped_column(String(80))
    uf: Mapped[str] = mapped_column(String(2))
    tipo: Mapped[TipoUnidade] = mapped_column(pg_enum(TipoUnidade, "tipo_unidade_enum"))
    ativa: Mapped[bool] = mapped_column(Boolean, server_default=true())
    criado_em: Mapped[datetime] = criado_em()

    __table_args__ = (CheckConstraint("char_length(uf) = 2", name="uf_duas_letras"),)


class Produto(Base):
    """Catálogo da rede. O preço de venda fica no cardápio de cada unidade."""
    __tablename__ = "produtos"

    id: Mapped[int] = pk()
    nome: Mapped[str] = mapped_column(String(120), unique=True)
    descricao: Mapped[str | None] = mapped_column(Text)
    categoria: Mapped[str] = mapped_column(String(60))
    preco_base: Mapped[Decimal] = mapped_column(Dinheiro)
    ativo: Mapped[bool] = mapped_column(Boolean, server_default=true())  # exclusão lógica
    criado_em: Mapped[datetime] = criado_em()

    __table_args__ = (CheckConstraint("preco_base > 0", name="preco_base_positivo"),)


class ItemCardapio(Base):
    """Associação N:N unidade × produto, com preço e disponibilidade próprios da unidade."""
    __tablename__ = "itens_cardapio"

    id: Mapped[int] = pk()
    unidade_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("unidades.id"))
    produto_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("produtos.id"))
    preco: Mapped[Decimal] = mapped_column(Dinheiro)
    disponivel: Mapped[bool] = mapped_column(Boolean, server_default=true())

    produto: Mapped[Produto] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("unidade_id", "produto_id"),
        CheckConstraint("preco > 0", name="preco_positivo"),
    )
