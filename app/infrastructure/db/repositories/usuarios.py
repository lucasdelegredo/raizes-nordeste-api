"""Acesso a dados de usuários e unidades (consultas usadas pelos casos de uso)."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.infrastructure.db.models import Unidade, Usuario


def buscar_por_id(db: Session, usuario_id: int) -> Usuario | None:
    return db.get(Usuario, usuario_id)


def buscar_por_email(db: Session, email: str) -> Usuario | None:
    return db.scalar(select(Usuario).where(func.lower(Usuario.email) == email.lower()))


def email_existe(db: Session, email: str) -> bool:
    return buscar_por_email(db, email) is not None


def adicionar(db: Session, usuario: Usuario) -> Usuario:
    db.add(usuario)
    db.flush()  # gera o id sem encerrar a transação
    return usuario


def buscar_unidade_ativa(db: Session, unidade_id: int) -> Unidade | None:
    return db.scalar(select(Unidade).where(Unidade.id == unidade_id, Unidade.ativa.is_(True)))
