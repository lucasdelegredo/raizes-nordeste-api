"""Engine e sessão do SQLAlchemy 2.0."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

# Sessão do banco sempre em UTC: datas saem no padrão do contrato (ISO 8601, "Z").
engine = create_engine(
    settings.DATABASE_URL, pool_pre_ping=True, connect_args={"options": "-c timezone=utc"}
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Dependência do FastAPI: abre uma sessão por request e fecha ao final."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
