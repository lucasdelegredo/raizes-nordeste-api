from pydantic import EmailStr, Field

from app.api.schemas.base import CamelModel
from app.api.schemas.usuarios import UsuarioResumo


class LoginRequest(CamelModel):
    email: EmailStr = Field(examples=["cliente@raizes.com"])
    senha: str = Field(min_length=1, max_length=128, examples=["Senha@123"])


class TokenResponse(CamelModel):
    access_token: str = Field(examples=["eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."])
    token_type: str = Field(default="Bearer", examples=["Bearer"])
    expires_in: int = Field(examples=[3600], description="Validade do token em segundos")
    usuario: UsuarioResumo
