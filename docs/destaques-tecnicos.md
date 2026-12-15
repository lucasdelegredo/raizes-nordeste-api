# Destaques técnicos e aprendizados — API Raízes do Nordeste

Atualizado em 14/12/2026 (até a coleção Postman)

Este documento reúne as decisões e os resultados técnicos que mais mostram domínio do projeto. Cada item diz **o que foi feito**, **por que importa**, **onde está no código**, **qual evidência comprova** e **como explicar em poucas frases**. Ele serve para:
- montar as seções do **PDF** (a coluna "Seção do PDF" diz onde cada item entra);
- preparar a **defesa** e entrevistas técnicas.

---

## Mapa rápido

| # | Destaque | Seção do PDF |
|---|---|---|
| 1 | Rastreabilidade ponta a ponta com `X-Request-Id` | LGPD, privacidade e segurança (logs e auditoria) |
| 2 | Bug real encontrado pelos testes (`FOR UPDATE` + `LEFT JOIN`) | Plano de testes · Conclusão |
| 3 | Teste de concorrência: a última unidade só é vendida uma vez | Plano de testes · Análise (decisão do estoque) |
| 4 | Transação "tudo ou nada": pedido, estoque e auditoria juntos | Diagramas (sequência) · API (regras) |
| 5 | Login que não revela quais e-mails existem | LGPD, privacidade e segurança |
| 6 | Erro padronizado em toda a API, com testes que vigiam o Swagger | API e endpoints · Entrega técnica |
| 7 | Banco igual ao DER, comprovado automaticamente | Diagramas (DER) · Entrega técnica |
| 8 | Restrições no banco como segunda barreira | Diagramas (DER) |
| 9 | Minimização de dados (LGPD) no token, no cadastro e na auditoria | LGPD, privacidade e segurança |
| 10 | Escopo por perfil: um filtro nunca amplia o que o usuário vê | LGPD, privacidade e segurança · API |
| 11 | 409 × 403 na máquina de estados | API e endpoints |
| 12 | Testes num banco separado, recriado pelas migrations | Plano de testes · Entrega técnica |
| 13 | Pagamento idempotente, mesmo com requisições simultâneas e timeout | Análise (tolerância a falhas) · API |
| 14 | Gateway desacoplado, comprovado trocando o gateway num teste | Diagramas (arquitetura) · Análise |
| 15 | Fluxo crítico de ponta a ponta num único teste, com a auditoria contando a história | Plano de testes · Conclusão |
| 16 | Coleção Postman com verificações automáticas, executada antes da entrega | Plano de testes · Entrega técnica |

---

## 1. Rastreabilidade ponta a ponta com `X-Request-Id`

**O que foi feito.** Toda requisição recebe um identificador único (`X-Request-Id`): o enviado pelo cliente, se for seguro, ou um UUID gerado pela API. O mesmo valor aparece:
- no **cabeçalho da resposta** (`x-request-id`);
- no **corpo de todo erro** (`requestId`);
- no **registro de auditoria** gravado no banco (`auditoria.request_id`).

**Por que importa.** Permite seguir uma requisição específica desde a chegada na API até o registro no banco. Quando um cliente reclama ("meu pedido deu erro às 14h"), basta o id da resposta para achar exatamente o que aconteceu. É a mesma ideia do *correlation id* usado em sistemas distribuídos.

**Onde está.** `app/api/middleware.py` (gera e devolve o id) · `app/api/errors.py` (inclui no erro) · `app/infrastructure/audit/auditoria.py` (grava no banco).

**Evidência.** Teste manual em 08/12: o pedido 1 foi criado com `x-request-id: 1cb4eeac-d505-496b-9050-ff5151c9c104`, e o registro `PEDIDO_CRIADO` em `GET /auditoria?entidade=pedido&entidadeId=1` tem o **mesmo** `requestId` (prints guardados). Teste automatizado: `test_t13_criacao_e_mudanca_de_status_geram_auditoria` envia `X-Request-Id: req-t13` e confere o valor na auditoria.

**Segurança.** O id enviado pelo cliente só é aceito se tiver até 64 caracteres seguros (letras, números, `-`, `_`, `.`). Um valor malicioso, como `<script>`, é descartado e substituído (`test_request_id_malicioso_e_substituido`).

**Como explicar.** *"Cada requisição carrega um id que volta na resposta e fica gravado na auditoria. Com ele eu ligo o que o cliente viu ao que aconteceu no banco."*

---

## 2. Bug real encontrado pelos testes (`FOR UPDATE` + `LEFT JOIN`)

**O que aconteceu.** A criação de pedidos trava as linhas de estoque com `SELECT ... FOR UPDATE`. Ao rodar os testes, 29 falharam com o erro do PostgreSQL *"FOR UPDATE cannot be applied to the nullable side of an outer join"*.

**Causa.** O model `Estoque` carrega o produto automaticamente (`relationship(lazy="joined")`). O SQLAlchemy fazia isso com um `LEFT JOIN`, e o PostgreSQL não permite travar a tabela que está no lado opcional de um *outer join*.

**Correção.** Travar explicitamente só a tabela de estoque: `with_for_update(of=Estoque)`, que gera `FOR UPDATE OF estoques`.

**Por que importa.** O erro não aparecia em leitura de código nem no Swagger; só apareceu ao executar a regra contra um **PostgreSQL real**. Mostra o valor de testar contra o mesmo banco de produção, e não contra um substituto como o SQLite.

**Onde está.** `app/infrastructure/db/repositories/pedidos.py`, função `travar_estoques` (com comentário explicando o motivo).

**Como explicar.** *"Os testes pegaram um bug que eu não veria lendo o código: o ORM fazia um LEFT JOIN, e o Postgres não deixa travar o lado opcional. Resolvi travando só a tabela de estoque com FOR UPDATE OF."*

---

## 3. Teste de concorrência: a última unidade só é vendida uma vez

**O que foi feito.** Um teste coloca o estoque de um produto em **1 unidade** e dispara **duas compras ao mesmo tempo**, em duas threads sincronizadas por uma barreira, cada uma com a sua sessão de banco.

**Resultado esperado e obtido.** Exatamente uma compra é concluída; a outra recebe `ESTOQUE_INSUFICIENTE`; o saldo final é 0, nunca −1. Estável em três execuções seguidas.

**Por que funciona.** O `FOR UPDATE` faz a segunda transação **esperar** a primeira terminar. Quando ela continua, já enxerga o saldo baixado. As linhas são travadas sempre na mesma ordem (por `produto_id`), o que evita *deadlock* entre pedidos com vários itens.

**Por que importa.** Comprova na prática a decisão D07 (reservar o estoque na criação do pedido), tomada pensando no **horário de pico** descrito no estudo de caso. Sem a trava, os dois pedidos leriam saldo 1 e a mesma tapioca seria vendida duas vezes.

**Onde está.** `tests/test_pedidos.py::test_concorrencia_dois_pedidos_pela_ultima_unidade_so_um_vende` · `app/infrastructure/db/repositories/pedidos.py::travar_estoques`.

**Como explicar.** *"Eu não só escolhi travar o estoque; eu provei com um teste em que dois clientes compram a última unidade ao mesmo tempo. Só um consegue."*

---

## 4. Transação "tudo ou nada": pedido, estoque e auditoria juntos

**O que foi feito.** Criar um pedido envolve validar, travar o estoque, gravar o pedido e os itens, baixar o saldo, registrar as movimentações e gravar a auditoria. Tudo isso acontece numa **única transação**: se qualquer passo falhar, nada é gravado.

**Detalhe importante.** A auditoria é gravada **na mesma transação** da operação. Não existe ação sensível sem registro, nem registro de uma ação que não aconteceu. Por isso um pedido recusado por falta de estoque (409) **não** gera auditoria: ele não existiu.

**Evidência.** `test_t08_estoque_insuficiente_409_e_nada_e_gravado`: com um item disponível e outro em falta, nenhum pedido é criado e **nenhum** saldo muda, nem o do item disponível.

**Como explicar.** *"O pedido, a baixa de estoque e a auditoria entram juntos ou não entram. Se um item falta, o banco fica exatamente como estava."*

---

## 5. Login que não revela quais e-mails existem

**O que foi feito.** E-mail inexistente, senha errada e conta inativa recebem **a mesma resposta**: `401 CREDENCIAIS_INVALIDAS`, "E-mail ou senha inválidos.". Além disso, quando o e-mail não existe, a API verifica a senha contra um hash fictício, para que o tempo de resposta seja o mesmo nos dois casos.

**Por que importa.** Impede a *enumeração de usuários*: um atacante não consegue descobrir quais e-mails estão cadastrados, nem pela mensagem nem medindo o tempo.

**Onde está.** `app/application/auth.py` · `app/core/security.py` (`_HASH_FICTICIO`).

**Evidência.** `test_login_email_inexistente_mesma_resposta_que_senha_errada`.

---

## 6. Erro padronizado em toda a API, com testes que vigiam o Swagger

**O que foi feito.** Todos os erros, inclusive os gerados pelo próprio FastAPI (401, 404 de rota inexistente, 405, 422 de validação, JSON malformado) e o 500, saem no formato do roteiro (`error`, `message`, `details`, `timestamp`, `path`, `requestId`). As mensagens de validação estão em português e apontam o campo em camelCase (ex.: `itens[0].quantidade`). O erro 500 nunca expõe detalhes técnicos.

**Aprendizado com a minha revisão.** Ao testar no Swagger, percebi que o **exemplo** documentado do erro 401 mostrava `VALIDACAO` e `/pedidos`. A resposta real estava certa, mas a documentação não. Corrigimos com um exemplo por status e por rota, e criamos **testes que varrem todo o OpenAPI**: qualquer endpoint futuro com exemplo de erro incoerente faz o pytest falhar.

**Onde está.** `app/api/errors.py` · `app/api/schemas/base.py` (`respostas_erro`) · `tests/test_erros.py`.

---

## 7. Banco igual ao DER, comprovado automaticamente

**O que foi feito.** A migration inicial foi validada em PostgreSQL 16 com o ciclo `upgrade` → `downgrade` → `upgrade` e com o `alembic check` (sem diferença entre models e banco). Depois, um script comparou as colunas do DER com as do banco real: **idênticas nas 12 tabelas**, inclusive quais aceitam nulo.

**Aprendizado.** O `downgrade` gerado automaticamente pelo Alembic não remove os tipos `ENUM` do PostgreSQL, e sem isso o banco não podia ser recriado. A correção foi adicionada manualmente na migration.

**Onde está.** `alembic/versions/…_schema_inicial.py` · `docs/diagramas/gerar_der.py`.

---

## 8. Restrições no banco como segunda barreira

**O que foi feito.** As regras validadas no domínio também são garantidas pelo PostgreSQL (`CHECK`, `UNIQUE`, índices únicos parciais). Exemplos:
- estoque nunca negativo;
- ATENDENTE, COZINHA e GERENTE obrigatoriamente com unidade; CLIENTE e ADMIN sem;
- no máximo um consentimento **ativo** por finalidade (índice parcial `WHERE revogado_em IS NULL`), o que permite revogar e conceder de novo sem perder o histórico;
- um pedido só gera crédito de pontos uma vez.

**Evidência.** Na etapa da base, tentativas de gravar estoque negativo, atendente sem unidade, 4 tentativas de pagamento e canal `DRIVE` foram todas recusadas pelo banco.

**Como explicar.** *"Se um bug passar pelo código, o banco ainda recusa o dado inválido."*

---

## 9. Minimização de dados (LGPD)

- **Cadastro:** apenas nome, e-mail e hash da senha (argon2). Sem CPF, telefone ou data de nascimento, porque o MVP não precisa.
- **Token JWT:** carrega só id, perfil e unidade, sem nome nem e-mail (`test_token_tem_apenas_claims_minimas`).
- **Respostas:** schemas de saída próprios, então senha e hash nunca aparecem (`test_cadastro_cliente_201_sem_dados_sensiveis`).
- **Auditoria:** e-mails são mascarados antes da gravação (`maria@x.com` → `m***@x.com`).
- **Pedido de balcão:** pode ser anônimo; o cliente só é identificado se quiser (RN04).

---

## 10. Escopo por perfil: um filtro nunca amplia o que o usuário vê

**O que foi feito.** Na listagem de pedidos, o escopo é aplicado **depois** dos filtros do usuário: CLIENTE vê só os próprios pedidos; funcionário vê só os da sua unidade, mesmo que envie `?unidadeId=3`.

**Evidência.** `test_funcionario_so_ve_a_propria_unidade_mesmo_pedindo_outra` · `test_cliente_so_ve_os_proprios_pedidos`.

**Como explicar.** *"O parâmetro da URL só pode restringir a consulta, nunca ampliar. A permissão vem do token, não do que o cliente manda."*

---

## 11. 409 × 403 na máquina de estados

**Regra.** Se a transição **não existe** (ex.: `AGUARDANDO_PAGAMENTO → PRONTO`), a resposta é `409 TRANSICAO_INVALIDA`, porque é um problema de estado do pedido. Se ela existe, mas **é de outro perfil** (ex.: ATENDENTE tentando `PAGO → EM_PREPARO`), a resposta é `403 ACESSO_NEGADO`, porque é um problema de permissão.

**Onde está.** `app/domain/pedidos.py::validar_transicao` (regra pura, sem banco nem HTTP) · testes `test_t12_*` e `test_transicao_existente_com_perfil_errado_403`.

---

## 12. Testes num banco separado, recriado pelas migrations

**O que foi feito.** O pytest cria sozinho o banco `raizes_nordeste_test` no mesmo PostgreSQL do Docker, recria as tabelas **pelas migrations** (o que também testa as migrations) e aplica o seed. Os dados de desenvolvimento nunca são tocados.

**Números.** 105 testes automatizados (14/12), cobrindo todos os cenários T01–T13 do roteiro e os extras T14, T15 e T17.

**Aprendizado.** Ao incluir os testes de pagamento, um teste antigo falhou: os novos testes consumiam o estoque do seed antes dele. A API estava certa (respondeu `409 ESTOQUE_INSUFICIENTE`); o problema era a dependência entre testes. A solução foi uma reposição grande de estoque no banco de teste, registrada como movimentação de entrada, para que nenhum teste dependa da ordem de execução.

---

## 13. Pagamento idempotente, mesmo com requisições simultâneas e timeout

**O que foi feito.** Todo `POST /pagamentos` exige o cabeçalho `Idempotency-Key`. Três cuidados garantem que um pedido nunca seja cobrado duas vezes:
1. **Chave única no banco** (`pagamentos.idempotency_key UNIQUE`). Repetir a chave de um pagamento já concluído devolve **200** com o mesmo pagamento, sem chamar o gateway.
2. **Trava do pedido antes de consultar a chave** (`SELECT ... FOR UPDATE` no pedido). Duas requisições simultâneas para o mesmo pedido são processadas uma de cada vez, e a segunda encontra o resultado da primeira.
3. **Timeout tratado como "resultado desconhecido".** O pagamento fica `ERRO`, o pedido não muda, a resposta é `502`, e a mesma chave pode ser repetida: a tentativa é reprocessada **no mesmo registro**, sem duplicar.

**Evidência.** `test_t14_mesma_chave_devolve_o_mesmo_pagamento_sem_nova_cobranca` · `test_t15_timeout_502_pedido_intacto_e_repeticao_com_a_mesma_chave` · `test_mesma_chave_em_outro_pedido_409`. Teste manual pela API (14/12): `tok_timeout` → 502; mesma chave com `tok_aprovado` → 201; mesma chave de novo → mesmo pagamento (mesma transação `mock_54c69285`).

**Como explicar.** *"Se a rede cair no meio do pagamento, o app pode reenviar com a mesma chave sem medo de cobrar duas vezes. E, se o gateway não responder, eu não invento um resultado: registro como erro e deixo o pedido como estava."*

---

## 14. Gateway desacoplado, comprovado trocando o gateway num teste

**O que foi feito.** O domínio define só o **contrato** do gateway (`PaymentGateway`, em `app/domain/pagamentos.py`). O mock fica na infraestrutura (`app/infrastructure/payment/mock_gateway.py`) e é entregue ao caso de uso por injeção de dependência (`get_gateway_pagamento`, em `app/api/deps.py`).

**Evidência.** `test_gateway_pode_ser_trocado_sem_mudar_o_caso_de_uso` substitui o mock por outro gateway em tempo de execução, e o fluxo funciona sem nenhuma mudança no caso de uso, que recebe o valor certo (o total do pedido).

**Por que importa.** O estudo de caso diz que a rede *"não processa pagamentos diretamente"* e que a integração exige cuidado com falhas. Trocar o mock por um gateway real exige mudar uma única função.

---

## 15. Fluxo crítico de ponta a ponta num único teste

**O que foi feito.** `test_fluxo_critico_completo_pedido_pagamento_preparo_entrega` executa o fluxo inteiro **sem atalhos**: o atendente registra o pedido no balcão (total 24,90 calculado pela API), o pagamento é aprovado pelo mock, a cozinha prepara, o atendente entrega. No fim, a consulta de auditoria do pedido mostra a sequência exata: `AGUARDANDO_PAGAMENTO → PAGO → EM_PREPARO → PRONTO → ENTREGUE`.

**Por que importa.** O roteiro avisa que entregar muitos endpoints não compensa se o fluxo principal não estiver fechado e testável. Este teste é a prova de que o fluxo está fechado.

---

## 16. Coleção Postman com verificações automáticas, executada antes da entrega

**O que foi feito.** A coleção tem 40 requisições em 5 pastas e **158 verificações automáticas** (`pm.test`): status code, código de erro, campos da resposta e regras (ex.: o total do pedido é igual à soma dos subtotais). Um teste no nível da coleção confere que **toda** resposta de erro está no formato padrão e que toda resposta traz o `X-Request-Id`. Os tokens de cada perfil e os ids criados são guardados em variáveis, então a coleção roda inteira sem edição manual.

**Evidência.** Executada com o Newman (o executor de linha de comando do Postman) contra a API real: 40/40 requisições e 158/158 verificações aprovadas em quatro execuções seguidas, a primeira com banco recém-criado e as outras três sem reiniciar o banco.

**Por que importa.** O roteiro avisa que não basta descrever os testes: eles precisam ser executáveis pela coleção. Com as verificações automáticas, o corretor vê o resultado de cada cenário no *Runner* do Postman, sem precisar conferir cada resposta à mão.

---

## Aprendizados gerais

1. **Testar contra o banco real encontra o que a leitura de código não encontra** (destaque 2).
2. **Uma decisão de negócio vale mais quando é comprovada por teste** (destaque 3).
3. **Revisar a documentação gerada também é testar.** O problema dos exemplos do Swagger foi encontrado na minha revisão manual e virou um teste automatizado (destaque 6).
4. **O banco deve proteger as regras mais críticas**, e não só a aplicação (destaque 8).
5. **Segurança e LGPD aparecem em detalhes pequenos:** a mensagem de login, as claims do token, o mascaramento na auditoria.
6. **Em integração externa, "não sei o resultado" é um estado válido.** Tratar o timeout como erro explícito, sem aprovar nem recusar, evita cobranças e cancelamentos indevidos (destaque 13).
7. **Testes não podem depender da ordem em que rodam** (destaque 12).
