# Plano de testes — API Raízes do Nordeste

Versão 1.0 — 14/12/2026

A API foi validada de duas formas complementares:

| Forma | Onde | Quantidade | Como executar |
|---|---|---|---|
| **Coleção Postman** (exigida pelo roteiro) | `docs/postman/raizes-nordeste.postman_collection.json` | 40 requisições, 158 verificações automáticas | Postman → *Run collection* (ou `newman run`) |
| **Testes automatizados** (pytest) | `tests/` | 105 testes | `pytest -v` |

**Pré-condições gerais:** Docker com o PostgreSQL rodando, migrations aplicadas (`alembic upgrade head`) e seed aplicado (`python -m seeds.run`). Usuários de teste com a senha `Senha@123` (ver README).

**Ordem de execução da coleção:** as pastas rodam em sequência — **1. Auth** (guarda os tokens de cada perfil nas variáveis da coleção), **2. Pedidos**, **3. Pagamento**, **4. Auditoria**, **5. Erros**. Variáveis: `{{baseUrl}}` (padrão `http://localhost:8000`), `{{token}}`, `{{tokenCliente}}`, `{{tokenAtendente}}`, `{{tokenCozinha}}`, `{{tokenGerente}}`, `{{tokenAdmin}}`, `{{pedidoId}}`, `{{pedidoBalcaoId}}`, `{{idempotencyKey}}`.

**Verificações em todas as requisições:** toda resposta de erro (≥ 400) é conferida contra o formato padrão (`error`, `message`, `details`, `timestamp`, `path`, `requestId`), e toda resposta deve trazer o cabeçalho `X-Request-Id`.

**Resultado da execução (14/12/2026):** 40/40 requisições e 158/158 verificações aprovadas, em quatro execuções seguidas (a primeira com banco recém-criado; as demais sem reiniciar o banco).

---

## Cenários obrigatórios do roteiro (T01–T13) e extras (T14–T17)

**Resumo:** 8 cenários positivos e 8 negativos executados (mínimo exigido: 6 positivos e 4 negativos).

| ID | Tipo | Endpoint + método | Pré-condição | Entrada | Saída esperada | Evidência (requisição na coleção) | Teste pytest |
|---|---|---|---|---|---|---|---|
| **T01** | Positivo | `POST /auth/login` | Seed aplicado | `{"email": "cliente@raizes.com", "senha": "Senha@123"}` | **200**; `accessToken` (JWT), `tokenType: "Bearer"`, `expiresIn: 3600`, `usuario.perfil: "CLIENTE"` | *1. Auth › T01 - Login válido (CLIENTE)* | `test_t01_login_valido_retorna_token` |
| **T02** | Negativo | `GET /pedidos` | — | Sem cabeçalho `Authorization` | **401**; `error: "NAO_AUTENTICADO"`, cabeçalho `WWW-Authenticate: Bearer` | *5. Erros › T02 - Acesso sem token (401)* | `test_t02_acesso_sem_token_401`, `test_t02_listar_sem_token_401` |
| **T03** | Negativo | `POST /usuarios/funcionarios` e `GET /auditoria` | Logado como CLIENTE | Cadastro de funcionário / consulta de auditoria | **403**; `error: "ACESSO_NEGADO"` | *5. Erros › T03 - Perfil sem permissão: CLIENTE cadastrando funcionário (403)* e *… consultando auditoria (403)* | `test_t03_cliente_nao_cadastra_funcionario_403`, `test_auditoria_proibida_para_cliente_403` |
| **T04** | Negativo | `POST /pedidos` | Logado como CLIENTE | Corpo sem `canalPedido` | **422**; `error: "VALIDACAO"`, `details` com `{"field": "canalPedido", "issue": "Campo obrigatório"}` | *5. Erros › T04 - Campo obrigatório ausente: canalPedido (422)* | `test_t04_canal_pedido_ausente_422` |
| **T05** | Negativo | `POST /pedidos` e `POST /usuarios` | Logado como CLIENTE (pedido) | `quantidade: -1` / `email: "ana-sem-arroba"` | **422**; `error: "VALIDACAO"`, `field: "itens[0].quantidade"` / `field: "email"` | *5. Erros › T05 - Formato inválido: quantidade negativa (422)* e *… e-mail no cadastro (422)* | `test_t05_quantidade_negativa_422`, `test_t05_email_invalido_422` |
| **T06** | Positivo | `POST /pedidos` | Logado como CLIENTE; estoque disponível | `{"unidadeId": 1, "canalPedido": "TOTEM", "itens": [{"produtoId": 1, "quantidade": 2}, {"produtoId": 6, "quantidade": 1}]}` | **201**; `status: "AGUARDANDO_PAGAMENTO"`, `canalPedido: "TOTEM"`, `total: 39.3` (calculado pela API), estoque reservado | *2. Pedidos › T06 - Criar pedido válido (CLIENTE, TOTEM)* | `test_t06_pedido_valido_201_total_calculado_e_estoque_reservado` |
| **T07** | Negativo | `POST /pedidos` | Logado como CLIENTE | `produtoId: 9999` / `unidadeId: 9999` | **404**; `error: "PRODUTO_NAO_ENCONTRADO"` / `"UNIDADE_NAO_ENCONTRADA"` | *5. Erros › T07 - Produto inexistente (404)* e *… Unidade inexistente (404)* | `test_t07_produto_inexistente_404`, `test_t07_unidade_inexistente_404` |
| **T08** | Negativo | `POST /pedidos` | Logado como ATENDENTE (Recife); bolo (produto 5) com saldo baixo na unidade 1 | `{"unidadeId": 1, "canalPedido": "BALCAO", "itens": [{"produtoId": 5, "quantidade": 99}]}` | **409**; `error: "ESTOQUE_INSUFICIENTE"`, `details[0].issue: "Bolo de macaxeira: solicitado 99, disponível N"`; nada é gravado | *5. Erros › T08 - Estoque insuficiente (409)* | `test_t08_estoque_insuficiente_409_e_nada_e_gravado` |
| **T09** | Positivo | `POST /pagamentos` | Pedido do T06 em `AGUARDANDO_PAGAMENTO` | Cabeçalho `Idempotency-Key: <uuid>`; `{"pedidoId": …, "tokenPagamento": "tok_aprovado"}` | **201**; `status: "APROVADO"`, `statusPedido: "PAGO"` | *3. Pagamento › T09 - Pagamento aprovado (tok_aprovado)* | `test_t09_pagamento_aprovado_pedido_vira_pago` |
| **T10** | Positivo | `POST /pagamentos` | Pedido de balcão em `AGUARDANDO_PAGAMENTO` | `tokenPagamento: "tok_recusado"` | **201**; `status: "RECUSADO"`, `motivoRecusa: "Saldo insuficiente"`, `statusPedido: "AGUARDANDO_PAGAMENTO"`, `tentativasRestantes: 2`, mensagem "…Você pode tentar novamente." | *3. Pagamento › T10 - Pagamento recusado (tok_recusado)* | `test_t10_pagamento_recusado_status_e_mensagem_coerentes` |
| **T11** | Positivo | `GET /pedidos?canalPedido=TOTEM` | Logado como CLIENTE; pedido TOTEM criado | Query `canalPedido=TOTEM&page=1&limit=10` | **200**; resposta paginada só com pedidos `TOTEM` | *2. Pedidos › T11 - Listar pedidos filtrando por canal (TOTEM)* | `test_t11_filtro_por_canal_retorna_somente_o_canal` |
| **T12** | Negativo | `PATCH /pedidos/{id}/status` | Pedido em `AGUARDANDO_PAGAMENTO`; logado como COZINHA | `{"status": "PRONTO"}` | **409**; `error: "TRANSICAO_INVALIDA"` | *2. Pedidos › T12 - Transição de status inválida (AGUARDANDO_PAGAMENTO → PRONTO)* | `test_t12_transicao_inexistente_409` |
| **T13** | Positivo | `GET /auditoria?entidade=pedido&entidadeId={id}` | Pedido de balcão percorreu o fluxo completo; logado como GERENTE | — | **200**; registros `PEDIDO_CRIADO` e `STATUS_ALTERADO`, com a sequência `AGUARDANDO_PAGAMENTO → PAGO → EM_PREPARO → PRONTO → ENTREGUE` | *4. Auditoria › T13 - Ação sensível gera auditoria (histórico do pedido de balcão)* | `test_t13_criacao_e_mudanca_de_status_geram_auditoria`, `test_fluxo_critico_completo_pedido_pagamento_preparo_entrega` |
| T14 | Positivo (extra) | `POST /pagamentos` | Pagamento do T09 concluído | Mesma `Idempotency-Key` do T09 | **200**; o **mesmo** pagamento (mesmo `id`), sem nova cobrança | *3. Pagamento › T14 - Repetir a mesma Idempotency-Key (sem nova cobrança)* | `test_t14_mesma_chave_devolve_o_mesmo_pagamento_sem_nova_cobranca` |
| T15 | Negativo (extra) | `POST /pagamentos` | Pedido em `AGUARDANDO_PAGAMENTO` | `tokenPagamento: "tok_timeout"` | **502**; `error: "GATEWAY_INDISPONIVEL"`; pedido inalterado; repetir com a mesma chave aprova | *3. Pagamento › T15 - Gateway indisponível (tok_timeout)* e a requisição seguinte | `test_t15_timeout_502_pedido_intacto_e_repeticao_com_a_mesma_chave` |
| T16 | — | `GET /fidelidade/saldo` | — | — | Não executado: fidelidade documentada como proposta nesta entrega (decisão D43) | — | — |
| T17 | Positivo (extra) | `POST /pedidos/{id}/cancelamentos` | Pedido em `AGUARDANDO_PAGAMENTO`; logado como o CLIENTE dono | `{"motivo": "Cliente desistiu"}` | **200**; `status: "CANCELADO"`; estoque reservado devolvido; auditoria `PEDIDO_CANCELADO` | *2. Pedidos › T17 - Cancelar pedido (devolve o estoque)* | `test_t17_cancelamento_devolve_estoque_e_audita` |

> **Observação sobre o T03.** O roteiro sugere como exemplo um CLIENTE em `POST /estoque`. Na entrega, a movimentação manual de estoque ficou documentada como proposta (decisão D43), então o T03 é demonstrado com duas outras rotas restritas: `POST /usuarios/funcionarios` (só ADMIN) e `GET /auditoria` (só GERENTE e ADMIN).

---

## Outros cenários cobertos pela coleção

| Requisição | Resultado esperado |
|---|---|
| *1. Auth › Login com senha errada (401)* | 401 `CREDENCIAIS_INVALIDAS`, mesma mensagem para e-mail inexistente |
| *1. Auth › Dados do usuário logado* | 200, sem senha na resposta |
| *2. Pedidos › Criar pedido de balcão (ATENDENTE, BALCAO)* | 201, canal `BALCAO` |
| *2. Pedidos › Listar fila da cozinha (status=PAGO)* | 200, só pedidos `PAGO` da unidade da cozinha |
| *3. Pagamento › Cozinha: PAGO → EM_PREPARO*, *EM_PREPARO → PRONTO*, *Atendente: PRONTO → ENTREGUE* | 200 em cada transição: fluxo completo até a entrega |
| *3. Pagamento › Tentativas de pagamento do pedido de balcão* | 200, tentativas `RECUSADO` e `APROVADO` (o timeout foi reprocessado no mesmo registro) |
| *5. Erros › Token inválido (401)* | 401 `NAO_AUTENTICADO` |
| *5. Erros › Canal incompatível com o perfil* | 422 `CANAL_INVALIDO_PARA_PERFIL` |
| *5. Erros › Produto indisponível: pamonha fora do período* | 409 `PRODUTO_INDISPONIVEL` |
| *5. Erros › Pagamento sem Idempotency-Key* | 422 `VALIDACAO` |
| *5. Erros › Pagar pedido já pago com chave nova* | 409 `PEDIDO_NAO_AGUARDA_PAGAMENTO` |
| *5. Erros › Rota inexistente* | 404 `RECURSO_NAO_ENCONTRADO`, no formato padrão |

## Testes automatizados (pytest) — resumo

| Arquivo | Testes | Cobre |
|---|---|---|
| `tests/test_auth.py` | 13 | T01, T02, T03; token inválido, expirado e falsificado; claims mínimas |
| `tests/test_usuarios.py` | 11 | T05 (e-mail); cadastro sem dados sensíveis; senha em hash argon2; e-mail duplicado; funcionários |
| `tests/test_pedidos.py` | 50 | T04–T08, T11–T13, T17; canal × perfil; escopo por perfil; paginação; máquina de estados; **concorrência** |
| `tests/test_pagamentos.py` | 20 | T09, T10, T14, T15; 3ª recusa; troca de gateway; **fluxo crítico completo** |
| `tests/test_erros.py` | 9 | Formato padrão em 404/405/400; `X-Request-Id`; coerência dos exemplos do Swagger |
| `tests/test_health.py` | 2 | Health check com banco real; rotas no OpenAPI |
| **Total** | **105** | |
