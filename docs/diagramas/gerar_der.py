"""Gera o DER (notação pé-de-galinha) com Graphviz.

Uso (dentro de docs/diagramas):
    python gerar_der.py            # gera der.dot
    dot -Tsvg der.dot -o der.svg
    dot -Tpng -Gdpi=130 der.dot -o der.png
"""

BROWN, HEAD, PKC, FKC = "#8B5A2B", "#F6D9A8", "#7A1F1F", "#1F4E7A"

# tabela: [(coluna, tipo, marcador)]  marcador: PK, FK, UK, "" ; "?" no tipo = nullable
TABELAS = {
    "usuarios": [
        ("id", "BIGSERIAL", "PK"), ("nome", "VARCHAR(120)", ""), ("email", "VARCHAR(160)", "UK"),
        ("senha_hash", "VARCHAR(255)", ""), ("perfil", "perfil_enum", ""),
        ("unidade_id", "BIGINT ?", "FK"), ("ativo", "BOOLEAN", ""),
        ("criado_em", "TIMESTAMPTZ", ""), ("atualizado_em", "TIMESTAMPTZ", ""),
    ],
    "unidades": [
        ("id", "BIGSERIAL", "PK"), ("nome", "VARCHAR(120)", "UK"), ("cidade", "VARCHAR(80)", ""),
        ("uf", "CHAR(2)", ""), ("tipo", "tipo_unidade_enum", ""), ("ativa", "BOOLEAN", ""),
        ("criado_em", "TIMESTAMPTZ", ""),
    ],
    "produtos": [
        ("id", "BIGSERIAL", "PK"), ("nome", "VARCHAR(120)", "UK"), ("descricao", "TEXT ?", ""),
        ("categoria", "VARCHAR(60)", ""), ("preco_base", "NUMERIC(10,2)", ""),
        ("ativo", "BOOLEAN", ""), ("criado_em", "TIMESTAMPTZ", ""),
    ],
    "itens_cardapio": [
        ("id", "BIGSERIAL", "PK"), ("unidade_id", "BIGINT", "FK"), ("produto_id", "BIGINT", "FK"),
        ("preco", "NUMERIC(10,2)", ""), ("disponivel", "BOOLEAN", ""),
    ],
    "estoques": [
        ("id", "BIGSERIAL", "PK"), ("unidade_id", "BIGINT", "FK"), ("produto_id", "BIGINT", "FK"),
        ("quantidade", "INTEGER", ""), ("atualizado_em", "TIMESTAMPTZ", ""),
    ],
    "movimentacoes_estoque": [
        ("id", "BIGSERIAL", "PK"), ("estoque_id", "BIGINT", "FK"), ("tipo", "tipo_mov_enum", ""),
        ("quantidade", "INTEGER", ""), ("pedido_id", "BIGINT ?", "FK"), ("usuario_id", "BIGINT ?", "FK"),
        ("motivo", "VARCHAR(255) ?", ""), ("criado_em", "TIMESTAMPTZ", ""),
    ],
    "pedidos": [
        ("id", "BIGSERIAL", "PK"), ("unidade_id", "BIGINT", "FK"), ("cliente_id", "BIGINT ?", "FK"),
        ("criado_por_id", "BIGINT", "FK"), ("canal_pedido", "canal_pedido_enum", ""),
        ("status", "status_pedido_enum", ""), ("total", "NUMERIC(10,2)", ""),
        ("tentativas_recusadas", "SMALLINT", ""), ("criado_em", "TIMESTAMPTZ", ""),
        ("atualizado_em", "TIMESTAMPTZ", ""),
    ],
    "itens_pedido": [
        ("id", "BIGSERIAL", "PK"), ("pedido_id", "BIGINT", "FK"), ("produto_id", "BIGINT", "FK"),
        ("quantidade", "INTEGER", ""), ("preco_unitario", "NUMERIC(10,2)", ""),
        ("subtotal", "NUMERIC(10,2)", ""),
    ],
    "pagamentos": [
        ("id", "BIGSERIAL", "PK"), ("pedido_id", "BIGINT", "FK"), ("idempotency_key", "VARCHAR(80)", "UK"),
        ("valor", "NUMERIC(10,2)", ""), ("status", "status_pagamento_enum", ""),
        ("gateway_transacao_id", "VARCHAR(80) ?", ""), ("motivo_recusa", "VARCHAR(255) ?", ""),
        ("payload_enviado", "JSONB", ""), ("payload_recebido", "JSONB ?", ""),
        ("criado_em", "TIMESTAMPTZ", ""), ("atualizado_em", "TIMESTAMPTZ", ""),
    ],
    "consentimentos": [
        ("id", "BIGSERIAL", "PK"), ("usuario_id", "BIGINT", "FK"), ("finalidade", "finalidade_enum", ""),
        ("versao_termo", "VARCHAR(20)", ""), ("concedido_em", "TIMESTAMPTZ", ""),
        ("revogado_em", "TIMESTAMPTZ ?", ""),
    ],
    "movimentacoes_fidelidade": [
        ("id", "BIGSERIAL", "PK"), ("usuario_id", "BIGINT", "FK"), ("pedido_id", "BIGINT ?", "FK"),
        ("tipo", "tipo_fidelidade_enum", ""), ("pontos", "INTEGER", ""), ("criado_em", "TIMESTAMPTZ", ""),
    ],
    "auditoria": [
        ("id", "BIGSERIAL", "PK"), ("usuario_id", "BIGINT ?", "FK"), ("acao", "VARCHAR(60)", ""),
        ("entidade", "VARCHAR(60)", ""), ("entidade_id", "BIGINT", ""),
        ("dados_antes", "JSONB ?", ""), ("dados_depois", "JSONB ?", ""),
        ("request_id", "VARCHAR(64) ?", ""), ("criado_em", "TIMESTAMPTZ", ""),
    ],
}

# (filha, coluna_fk, pai, filha_card, pai_card)
#   filha_card: "N0" zero-ou-muitos | "N1" um-ou-muitos | "11" exatamente um | "01" zero-ou-um
#   pai_card:   "1" obrigatório | "0" opcional (FK nullable)
RELACOES = [
    ("usuarios", "unidade_id", "unidades", "N0", "0"),
    ("itens_cardapio", "unidade_id", "unidades", "N0", "1"),
    ("itens_cardapio", "produto_id", "produtos", "N0", "1"),
    ("estoques", "unidade_id", "unidades", "N0", "1"),
    ("estoques", "produto_id", "produtos", "N0", "1"),
    ("movimentacoes_estoque", "estoque_id", "estoques", "N0", "1"),
    ("movimentacoes_estoque", "pedido_id", "pedidos", "N0", "0"),
    ("pedidos", "unidade_id", "unidades", "N0", "1"),
    ("pedidos", "cliente_id", "usuarios", "N0", "0"),
    ("itens_pedido", "pedido_id", "pedidos", "N1", "1"),
    ("itens_pedido", "produto_id", "produtos", "N0", "1"),
    ("pagamentos", "pedido_id", "pedidos", "N0", "1"),
    ("consentimentos", "usuario_id", "usuarios", "N0", "1"),
    ("movimentacoes_fidelidade", "usuario_id", "usuarios", "N0", "1"),
    ("movimentacoes_fidelidade", "pedido_id", "pedidos", "N0", "0"),
    ("auditoria", "usuario_id", "usuarios", "N0", "0"),
]
# FKs omitidas no desenho para não poluir (constam no dicionário de dados):
#   pedidos.criado_por_id -> usuarios.id ; movimentacoes_estoque.usuario_id -> usuarios.id

ARROW_FILHA = {"N0": "crowodot", "N1": "crowtee", "11": "teetee", "01": "teeodot"}
ARROW_PAI = {"1": "teetee", "0": "teeodot"}


def tabela_html(nome, cols):
    linhas = [f'<TR><TD COLSPAN="3" BGCOLOR="{HEAD}"><B>{nome}</B></TD></TR>']
    for col, tipo, marca in cols:
        nullable = tipo.endswith("?")
        tipo = tipo.rstrip(" ?")
        cor = PKC if marca == "PK" else (FKC if marca == "FK" else "#222222")
        nome_col = f"<B>{col}</B>" if marca == "PK" else col
        marca_txt = f'<FONT COLOR="{cor}"><B>{marca}</B></FONT>' if marca else ""
        tipo_txt = f'<FONT COLOR="#666666">{tipo}{" (null)" if nullable else ""}</FONT>'
        linhas.append(
            f'<TR><TD ALIGN="LEFT" PORT="{col}">{marca_txt}</TD>'
            f'<TD ALIGN="LEFT"><FONT COLOR="{cor}">{nome_col}</FONT></TD>'
            f'<TD ALIGN="LEFT" PORT="{col}_out">{tipo_txt}</TD></TR>'
        )
    return (f'  {nome} [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="4" '
            f'COLOR="{BROWN}">' + "".join(linhas) + "</TABLE>>];")


def gerar():
    out = [
        "digraph DER {",
        '  graph [rankdir=LR, splines=true, nodesep=0.45, ranksep=1.3, fontname="DejaVu Sans", pad=0.4,',
        '         label="DER — API Raízes do Nordeste (PostgreSQL)", labelloc=t, fontsize=20];',
        '  node [shape=plain, fontname="DejaVu Sans", fontsize=11];',
        f'  edge [color="{BROWN}", penwidth=1.3, dir=both, arrowsize=0.9];',
    ]
    for nome, cols in TABELAS.items():
        out.append(tabela_html(nome, cols))
    for filha, fk, pai, fc, pc in RELACOES:
        out.append(f'  {pai}:id_out:e -> {filha}:{fk}:w [arrowhead={ARROW_FILHA[fc]}, arrowtail={ARROW_PAI[pc]}];')
    # agrupamentos para um layout mais legível
    out.append("}")
    return "\n".join(out)


if __name__ == "__main__":
    with open("der.dot", "w", encoding="utf-8") as f:
        f.write(gerar())
