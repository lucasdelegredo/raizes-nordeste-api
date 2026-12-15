from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.db.models import Pagamento


def buscar_por_chave(db: Session, idempotency_key: str) -> Pagamento | None:
    return db.scalar(select(Pagamento).where(Pagamento.idempotency_key == idempotency_key))


def buscar_por_id(db: Session, pagamento_id: int) -> Pagamento | None:
    return db.get(Pagamento, pagamento_id)


def listar_do_pedido(db: Session, pedido_id: int) -> list[Pagamento]:
    return list(db.scalars(select(Pagamento).where(Pagamento.pedido_id == pedido_id).order_by(Pagamento.id)))
