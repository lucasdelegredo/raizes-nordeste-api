"""Fidelidade (extrato de pontos) e auditoria de ações sensíveis."""
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import TipoMovimentacaoFidelidade
from app.infrastructure.db.base import Base, criado_em, pg_enum, pk


class MovimentacaoFidelidade(Base):
    """Extrato de pontos. O saldo é calculado (créditos − resgates), sem coluna de saldo."""
    __tablename__ = "movimentacoes_fidelidade"

    id: Mapped[int] = pk()
    usuario_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("usuarios.id"), index=True)
    pedido_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("pedidos.id"))
    tipo: Mapped[TipoMovimentacaoFidelidade] = mapped_column(
        pg_enum(TipoMovimentacaoFidelidade, "tipo_fidelidade_enum")
    )
    pontos: Mapped[int] = mapped_column(Integer)  # sempre positivo; o sentido vem do tipo
    criado_em: Mapped[datetime] = criado_em()

    __table_args__ = (
        CheckConstraint("pontos > 0", name="pontos_positivos"),
        # Um pedido só gera crédito de pontos uma vez.
        Index("uq_movimentacoes_fidelidade_credito_por_pedido", "pedido_id",
              unique=True, postgresql_where=text("tipo = 'CREDITO'")),
    )


class Auditoria(Base):
    """Quem fez o quê, em qual entidade e quando. `usuario_id` nulo = ação do sistema."""
    __tablename__ = "auditoria"

    id: Mapped[int] = pk()
    usuario_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("usuarios.id"))
    acao: Mapped[str] = mapped_column(String(60))
    entidade: Mapped[str] = mapped_column(String(60))
    entidade_id: Mapped[int] = mapped_column(BigInteger)
    dados_antes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    dados_depois: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    request_id: Mapped[str | None] = mapped_column(String(64))
    criado_em: Mapped[datetime] = criado_em()

    __table_args__ = (
        Index("ix_auditoria_entidade_entidade_id", "entidade", "entidade_id"),
        Index("ix_auditoria_criado_em", "criado_em"),
    )
