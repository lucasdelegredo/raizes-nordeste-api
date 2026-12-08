"""Usuários (clientes e funcionários) e consentimentos LGPD."""
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, func, text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import FinalidadeConsentimento, Perfil
from app.infrastructure.db.base import Base, atualizado_em, criado_em, pg_enum, pk


class Usuario(Base):
    """Minimização LGPD: apenas nome, e-mail e hash da senha."""
    __tablename__ = "usuarios"

    id: Mapped[int] = pk()
    nome: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    perfil: Mapped[Perfil] = mapped_column(pg_enum(Perfil, "perfil_enum"))
    unidade_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("unidades.id"))
    ativo: Mapped[bool] = mapped_column(Boolean, server_default=true())
    criado_em: Mapped[datetime] = criado_em()
    atualizado_em: Mapped[datetime] = atualizado_em()

    __table_args__ = (
        # Funcionários de loja pertencem a uma unidade; CLIENTE e ADMIN não.
        CheckConstraint(
            "(perfil IN ('CLIENTE', 'ADMIN') AND unidade_id IS NULL) OR "
            "(perfil IN ('ATENDENTE', 'COZINHA', 'GERENTE') AND unidade_id IS NOT NULL)",
            name="unidade_conforme_perfil",
        ),
    )


class Consentimento(Base):
    """Evidência LGPD: quem consentiu, para qual finalidade, qual versão do termo e quando.
    A revogação preenche `revogado_em` em vez de apagar o registro."""
    __tablename__ = "consentimentos"

    id: Mapped[int] = pk()
    usuario_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("usuarios.id"))
    finalidade: Mapped[FinalidadeConsentimento] = mapped_column(
        pg_enum(FinalidadeConsentimento, "finalidade_enum")
    )
    versao_termo: Mapped[str] = mapped_column(String(20))
    concedido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # No máximo UM consentimento ativo por usuário e finalidade; o histórico fica preservado.
        Index(
            "uq_consentimentos_ativo_por_finalidade", "usuario_id", "finalidade",
            unique=True, postgresql_where=text("revogado_em IS NULL"),
        ),
    )
