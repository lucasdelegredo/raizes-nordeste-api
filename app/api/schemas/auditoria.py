from datetime import datetime
from typing import Any

from pydantic import Field

from app.api.schemas.base import CamelModel


class AuditoriaOut(CamelModel):
    id: int = Field(examples=[501])
    usuario_id: int | None = Field(description="Nulo quando a ação foi do sistema", examples=[7])
    acao: str = Field(examples=["PEDIDO_CRIADO"])
    entidade: str = Field(examples=["pedido"])
    entidade_id: int = Field(examples=[42])
    dados_antes: dict[str, Any] | None = Field(examples=[None])
    dados_depois: dict[str, Any] | None = Field(examples=[{"status": "AGUARDANDO_PAGAMENTO", "total": "39.30"}])
    request_id: str | None = Field(examples=["7f3c2a9e-5b1d-4c8e-9a2f-1d6e8b4c3a10"])
    criado_em: datetime
