"""Contratos de usuários. Os schemas de SAÍDA nunca têm senha nem hash (RNF04)."""
import re
from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from app.api.schemas.base import CamelModel
from app.domain.enums import Perfil


def _validar_senha_forte(senha: str) -> str:
    if not re.search(r"[A-Za-z]", senha) or not re.search(r"\d", senha):
        raise ValueError("A senha deve conter ao menos uma letra e um número")
    return senha


class UsuarioCreate(CamelModel):
    nome: str = Field(min_length=2, max_length=120, examples=["Maria Cliente"])
    email: EmailStr = Field(examples=["maria@exemplo.com"])
    senha: str = Field(min_length=8, max_length=128, examples=["Senha@123"])

    _senha = field_validator("senha")(_validar_senha_forte)


class FuncionarioCreate(UsuarioCreate):
    nome: str = Field(min_length=2, max_length=120, examples=["João Atendente"])
    email: EmailStr = Field(examples=["joao@raizes.com"])
    perfil: Perfil = Field(examples=["ATENDENTE"])
    unidade_id: int | None = Field(default=None, gt=0, examples=[1])


class UsuarioResumo(CamelModel):
    id: int = Field(examples=[5])
    nome: str = Field(examples=["Maria Cliente"])
    perfil: Perfil = Field(examples=["CLIENTE"])
    unidade_id: int | None = Field(examples=[None])


class UsuarioResponse(CamelModel):
    id: int = Field(examples=[12])
    nome: str = Field(examples=["Maria Cliente"])
    email: str = Field(examples=["maria@exemplo.com"])
    perfil: Perfil = Field(examples=["CLIENTE"])
    unidade_id: int | None = Field(examples=[None])
    criado_em: datetime
