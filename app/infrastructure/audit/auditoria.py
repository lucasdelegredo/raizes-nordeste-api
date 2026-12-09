"""Gravação e consulta de auditoria.

O registro é adicionado na MESMA sessão/transação da operação auditada:
se a operação falhar e houver rollback, o registro some junto; se ela for confirmada,
o registro é confirmado junto. Nunca existe ação sensível sem rastro (nem rastro sem ação).
"""
import re
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.infrastructure.db.models import Auditoria

_EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*(@[A-Za-z0-9.-]+)")


def mascarar(valor: Any) -> Any:
    """LGPD: mascara e-mails em qualquer texto gravado na auditoria (maria@x.com → m***@x.com)."""
    if isinstance(valor, str):
        return _EMAIL.sub(r"\1***\2", valor)
    if isinstance(valor, dict):
        return {k: mascarar(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [mascarar(v) for v in valor]
    return valor


def registrar(
    db: Session, *, acao: str, entidade: str, entidade_id: int, usuario_id: int | None,
    antes: dict | None = None, depois: dict | None = None, request_id: str | None = None,
) -> Auditoria:
    registro = Auditoria(
        acao=acao, entidade=entidade, entidade_id=entidade_id, usuario_id=usuario_id,
        dados_antes=mascarar(antes), dados_depois=mascarar(depois), request_id=request_id,
    )
    db.add(registro)
    return registro


def listar(
    db: Session, *, entidade: str | None, entidade_id: int | None, acao: str | None,
    usuario_id: int | None, data_inicio: datetime | None, data_fim: datetime | None,
    page: int, limit: int,
) -> tuple[list[Auditoria], int]:
    filtros = []
    if entidade:
        filtros.append(Auditoria.entidade == entidade)
    if entidade_id is not None:
        filtros.append(Auditoria.entidade_id == entidade_id)
    if acao:
        filtros.append(Auditoria.acao == acao)
    if usuario_id is not None:
        filtros.append(Auditoria.usuario_id == usuario_id)
    if data_inicio:
        filtros.append(Auditoria.criado_em >= data_inicio)
    if data_fim:
        filtros.append(Auditoria.criado_em <= data_fim)

    total = db.scalar(select(func.count()).select_from(Auditoria).where(*filtros)) or 0
    itens = db.scalars(
        select(Auditoria).where(*filtros).order_by(Auditoria.id.desc()).offset((page - 1) * limit).limit(limit)
    ).all()
    return list(itens), total
