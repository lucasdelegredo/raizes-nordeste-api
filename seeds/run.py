"""Popula o banco com dados de demonstração e de teste.

Uso:  python -m seeds.run

É idempotente: pode rodar quantas vezes quiser, pois só cria o que ainda não existe.
Senha de todos os usuários de teste: Senha@123  (somente para desenvolvimento).
"""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import gerar_hash_senha
from app.domain.enums import Perfil, TipoMovimentacaoEstoque, TipoUnidade
from app.infrastructure.db.models import (
    Estoque, ItemCardapio, MovimentacaoEstoque, Produto, Unidade, Usuario,
)
from app.infrastructure.db.session import SessionLocal

SENHA_PADRAO = "Senha@123"

UNIDADES = [
    # (nome, cidade, uf, tipo)
    ("Raízes Boa Viagem", "Recife", "PE", TipoUnidade.COMPLETA),
    ("Raízes Fortaleza Centro", "Fortaleza", "CE", TipoUnidade.REDUZIDA),
    ("Raízes Salvador Rio Vermelho", "Salvador", "BA", TipoUnidade.COMPLETA),
]

PRODUTOS = [
    # (nome, descrição, categoria, preço base)
    ("Tapioca de carne de sol", "Com queijo coalho e manteiga de garrafa", "TAPIOCAS", "15.90"),
    ("Tapioca de queijo coalho", "Com orégano", "TAPIOCAS", "12.50"),
    ("Cuscuz com ovo e queijo", "Cuscuz de milho recheado", "CUSCUZ", "18.00"),
    ("Cuscuz com charque", "Charque acebolada", "CUSCUZ", "21.00"),
    ("Bolo de macaxeira", "Fatia", "BOLOS", "8.00"),
    ("Suco de cajá", "Copo 400 ml", "BEBIDAS", "7.50"),
    ("Suco de graviola", "Copo 400 ml", "BEBIDAS", "7.50"),
    ("Café coado", "Xícara", "BEBIDAS", "4.50"),
    ("Café da manhã completo", "Cuscuz, tapioca, bolo, suco e café", "COMBOS", "32.00"),
    ("Pamonha", "Sazonal: período junino", "SAZONAIS", "8.50"),
]

# Unidades de formato REDUZIDO não têm itens que exigem cozinha completa.
FORA_DO_CARDAPIO_REDUZIDO = {"Cuscuz com charque", "Café da manhã completo"}
# Variação regional de preço (o preço de venda é da unidade, não do produto).
PRECO_REGIONAL = {("Raízes Fortaleza Centro", "Tapioca de carne de sol"): "14.90"}
# Produto sazonal: está no cardápio, mas indisponível fora do período.
INDISPONIVEIS = {"Pamonha"}

ESTOQUE_PADRAO = 50
# Saldo baixo de propósito, para demonstrar 409 ESTOQUE_INSUFICIENTE (teste T08).
ESTOQUE_ESPECIAL = {("Raízes Boa Viagem", "Bolo de macaxeira"): 2}

USUARIOS = [
    # (nome, e-mail, perfil, unidade)
    ("Administrador da Rede", "admin@raizes.com", Perfil.ADMIN, None),
    ("Gerente Recife", "gerente.recife@raizes.com", Perfil.GERENTE, "Raízes Boa Viagem"),
    ("Atendente Recife", "atendente.recife@raizes.com", Perfil.ATENDENTE, "Raízes Boa Viagem"),
    ("Cozinha Recife", "cozinha.recife@raizes.com", Perfil.COZINHA, "Raízes Boa Viagem"),
    ("Gerente Fortaleza", "gerente.fortaleza@raizes.com", Perfil.GERENTE, "Raízes Fortaleza Centro"),
    ("Atendente Fortaleza", "atendente.fortaleza@raizes.com", Perfil.ATENDENTE, "Raízes Fortaleza Centro"),
    ("Maria Cliente", "cliente@raizes.com", Perfil.CLIENTE, None),
    ("José Cliente", "cliente2@raizes.com", Perfil.CLIENTE, None),
]


def _unidades(db: Session) -> dict[str, Unidade]:
    resultado = {}
    for nome, cidade, uf, tipo in UNIDADES:
        unidade = db.scalar(select(Unidade).where(Unidade.nome == nome))
        if unidade is None:
            unidade = Unidade(nome=nome, cidade=cidade, uf=uf, tipo=tipo)
            db.add(unidade)
        resultado[nome] = unidade
    db.flush()
    return resultado


def _produtos(db: Session) -> dict[str, Produto]:
    resultado = {}
    for nome, descricao, categoria, preco in PRODUTOS:
        produto = db.scalar(select(Produto).where(Produto.nome == nome))
        if produto is None:
            produto = Produto(nome=nome, descricao=descricao, categoria=categoria, preco_base=Decimal(preco))
            db.add(produto)
        resultado[nome] = produto
    db.flush()
    return resultado


def _cardapio_e_estoque(db: Session, unidades: dict[str, Unidade], produtos: dict[str, Produto],
                        admin: Usuario) -> None:
    for nome_unidade, unidade in unidades.items():
        for nome_produto, produto in produtos.items():
            if unidade.tipo == TipoUnidade.REDUZIDA and nome_produto in FORA_DO_CARDAPIO_REDUZIDO:
                continue

            item = db.scalar(select(ItemCardapio).where(
                ItemCardapio.unidade_id == unidade.id, ItemCardapio.produto_id == produto.id))
            if item is None:
                preco = PRECO_REGIONAL.get((nome_unidade, nome_produto))
                db.add(ItemCardapio(
                    unidade_id=unidade.id, produto_id=produto.id,
                    preco=Decimal(preco) if preco else produto.preco_base,
                    disponivel=nome_produto not in INDISPONIVEIS,
                ))

            estoque = db.scalar(select(Estoque).where(
                Estoque.unidade_id == unidade.id, Estoque.produto_id == produto.id))
            if estoque is None:
                qtd = ESTOQUE_ESPECIAL.get((nome_unidade, nome_produto), ESTOQUE_PADRAO)
                estoque = Estoque(unidade_id=unidade.id, produto_id=produto.id, quantidade=qtd)
                db.add(estoque)
                db.flush()
                # A carga inicial também vira movimentação: saldo = soma das movimentações.
                db.add(MovimentacaoEstoque(
                    estoque_id=estoque.id, tipo=TipoMovimentacaoEstoque.ENTRADA, quantidade=qtd,
                    usuario_id=admin.id, motivo="Carga inicial (seed)",
                ))
    db.flush()


def _usuarios(db: Session, unidades: dict[str, Unidade]) -> dict[str, Usuario]:
    resultado = {}
    senha_hash = None
    for nome, email, perfil, nome_unidade in USUARIOS:
        usuario = db.scalar(select(Usuario).where(Usuario.email == email))
        if usuario is None:
            senha_hash = senha_hash or gerar_hash_senha(SENHA_PADRAO)
            usuario = Usuario(
                nome=nome, email=email, senha_hash=senha_hash, perfil=perfil,
                unidade_id=unidades[nome_unidade].id if nome_unidade else None,
            )
            db.add(usuario)
        resultado[email] = usuario
    db.flush()
    return resultado


def executar() -> None:
    with SessionLocal() as db, db.begin():  # transação única: ou aplica tudo, ou nada
        unidades = _unidades(db)
        produtos = _produtos(db)
        usuarios = _usuarios(db, unidades)
        _cardapio_e_estoque(db, unidades, produtos, admin=usuarios["admin@raizes.com"])
        ids_unidades = {nome: u.id for nome, u in unidades.items()}
        id_bolo = produtos["Bolo de macaxeira"].id

    print("Seed aplicado com sucesso.\n")
    print(f"  Unidades: {len(unidades)}   Produtos: {len(produtos)}   Usuários: {len(usuarios)}\n")
    print(f"  Usuários de teste (senha: {SENHA_PADRAO})")
    for _, email, perfil, nome_unidade in USUARIOS:
        onde = f"{nome_unidade} (unidadeId {ids_unidades[nome_unidade]})" if nome_unidade else "-"
        print(f"    {perfil.value:<10} {email:<32} {onde}")
    print(f"\n  Teste T08: 'Bolo de macaxeira' (produtoId {id_bolo}) na unidadeId "
          f"{ids_unidades['Raízes Boa Viagem']} começa com apenas 2 unidades em estoque.")


if __name__ == "__main__":
    executar()
