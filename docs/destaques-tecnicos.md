# Decisões técnicas e aprendizados

Aqui ficam as partes do projeto que deram mais trabalho ou que eu considero mais importantes, com o motivo de cada decisão e onde ela aparece no código e nos testes.

## 1. Rastreabilidade com `X-Request-Id`

Toda requisição recebe um identificador. Se o cliente mandar um `X-Request-Id` válido, a API usa esse; se não mandar, gera um UUID. O mesmo valor volta no cabeçalho da resposta, aparece no corpo de qualquer erro (`requestId`) e fica gravado na auditoria.

Na prática, isso permite pegar o id de uma resposta e achar no banco exatamente o que aconteceu naquela requisição. É a mesma ideia do *correlation id* usado em sistemas distribuídos.

Por segurança, um id enviado pelo cliente só é aceito se tiver até 64 caracteres e apenas letras, números, `-`, `_` ou `.`. Qualquer outra coisa, como `<script>`, é descartada e substituída.

- Código: `app/api/middleware.py`, `app/api/errors.py`, `app/infrastructure/audit/auditoria.py`
- Testes: `test_t13_criacao_e_mudanca_de_status_geram_auditoria`, `test_request_id_malicioso_e_substituido`

## 2. Um bug que só apareceu rodando contra o PostgreSQL

A criação de pedidos trava as linhas de estoque com `SELECT ... FOR UPDATE`. Na primeira execução dos testes, 29 falharam com o erro *"FOR UPDATE cannot be applied to the nullable side of an outer join"*.

O motivo: o model `Estoque` carrega o produto junto (`lazy="joined"`), e o SQLAlchemy fazia isso com um `LEFT JOIN`. O PostgreSQL não deixa travar a tabela do lado opcional de um *outer join*. A correção foi travar só a tabela de estoque, com `with_for_update(of=Estoque)`.

Esse erro não aparecia lendo o código nem testando pelo Swagger. Foi por isso que optei por rodar os testes num PostgreSQL de verdade, e não num SQLite.

- Código: `app/infrastructure/db/repositories/pedidos.py` (`travar_estoques`)

## 3. Concorrência: a última unidade só é vendida uma vez

Decidi reservar o estoque na criação do pedido, e não no pagamento, para que no horário de pico ninguém pague por um item que acabou enquanto pagava. Para comprovar que a reserva funciona, criei um teste que deixa um produto com 1 unidade e dispara duas compras ao mesmo tempo, em duas threads.

O resultado é sempre o mesmo: uma compra passa, a outra recebe `409 ESTOQUE_INSUFICIENTE` e o saldo termina em 0, nunca em −1. O `FOR UPDATE` faz a segunda transação esperar a primeira terminar. As linhas são travadas sempre na mesma ordem (por `produto_id`), o que evita *deadlock* em pedidos com vários itens.

- Teste: `test_concorrencia_dois_pedidos_pela_ultima_unidade_so_um_vende`

## 4. Pedido, estoque e auditoria na mesma transação

Criar um pedido envolve validar, travar o estoque, gravar o pedido e os itens, baixar o saldo, registrar as movimentações e gravar a auditoria. Tudo isso acontece numa única transação: se algum passo falhar, nada é gravado.

A auditoria fica na mesma transação de propósito. Assim não existe ação sem registro, nem registro de uma ação que não aconteceu. Um pedido recusado por falta de estoque, por exemplo, não gera auditoria, porque ele nunca existiu.

- Teste: `test_t08_estoque_insuficiente_409_e_nada_e_gravado` (com um item disponível e outro em falta, nenhum saldo muda)

## 5. Pagamento idempotente

Todo `POST /pagamentos` exige o cabeçalho `Idempotency-Key`, e três cuidados garantem que um pedido nunca seja cobrado duas vezes:

1. A chave é única no banco. Repetir a chave de um pagamento já concluído devolve `200` com o mesmo pagamento, sem chamar o gateway.
2. O pedido é travado antes de a chave ser consultada. Se duas requisições chegarem juntas, a segunda espera e encontra o resultado da primeira.
3. Timeout é tratado como "resultado desconhecido". O pagamento fica como `ERRO`, o pedido não muda, a resposta é `502` e a mesma chave pode ser reenviada. A nova tentativa reaproveita o mesmo registro.

O ponto que mais me chamou atenção aqui é que, numa integração externa, "não sei o resultado" precisa ser um estado próprio. Aprovar ou recusar no escuro pode gerar cobrança ou cancelamento indevido.

- Testes: `test_t14_mesma_chave_devolve_o_mesmo_pagamento_sem_nova_cobranca`, `test_t15_timeout_502_pedido_intacto_e_repeticao_com_a_mesma_chave`, `test_mesma_chave_em_outro_pedido_409`

## 6. Gateway de pagamento desacoplado

O domínio só conhece a interface `PaymentGateway` (`app/domain/pagamentos.py`). O mock fica na infraestrutura e chega ao caso de uso por injeção de dependência (`get_gateway_pagamento`, em `app/api/deps.py`). Para trocar o mock por um gateway real, basta alterar essa função.

Para ter certeza de que isso funciona, um teste troca o gateway em tempo de execução e verifica que o fluxo continua igual, sem nenhuma mudança no caso de uso.

- Teste: `test_gateway_pode_ser_trocado_sem_mudar_o_caso_de_uso`

## 7. Login que não revela quais e-mails existem

E-mail inexistente, senha errada e conta inativa recebem a mesma resposta: `401 CREDENCIAIS_INVALIDAS`. Quando o e-mail não existe, a API ainda verifica a senha contra um hash fictício, para que o tempo de resposta seja o mesmo. Assim não dá para descobrir quem está cadastrado, nem pela mensagem nem medindo o tempo.

- Código: `app/application/auth.py`, `app/core/security.py`
- Teste: `test_login_email_inexistente_mesma_resposta_que_senha_errada`

## 8. Permissão vem do token, não da URL

Na listagem de pedidos, o escopo do perfil é aplicado depois dos filtros. O cliente só vê os próprios pedidos e o funcionário só vê os da sua unidade, mesmo que mande `?unidadeId=3`. Um parâmetro na URL pode restringir a consulta, mas nunca ampliar.

Na máquina de estados, separei dois tipos de erro: se a transição não existe (ex.: `AGUARDANDO_PAGAMENTO → PRONTO`), a resposta é `409`, porque o problema é o estado do pedido; se a transição existe mas é de outro perfil (ex.: atendente tentando `PAGO → EM_PREPARO`), a resposta é `403`, porque o problema é permissão.

- Testes: `test_funcionario_so_ve_a_propria_unidade_mesmo_pedindo_outra`, `test_t12_*`, `test_transicao_existente_com_perfil_errado_403`

## 9. Mesmo formato de erro em toda a API

Todos os erros, inclusive os gerados pelo próprio FastAPI (401, 404 de rota inexistente, 405, 422, JSON malformado) e o 500, saem no mesmo formato: `error`, `message`, `details`, `timestamp`, `path` e `requestId`. As mensagens estão em português e apontam o campo com problema (ex.: `itens[0].quantidade`). O 500 nunca expõe detalhes internos.

Testando pelo Swagger, percebi que o exemplo documentado do erro 401 mostrava `VALIDACAO` e `/pedidos`, ou seja, a resposta real estava certa, mas a documentação não. Corrigi com um exemplo por status e por rota e adicionei testes que percorrem todo o OpenAPI. Se algum endpoint novo tiver um exemplo de erro incoerente, o pytest falha.

- Código: `app/api/errors.py`, `app/api/schemas/base.py`
- Testes: `tests/test_erros.py`

## 10. O banco também protege as regras

As regras mais críticas são validadas no código e também no PostgreSQL, com `CHECK`, `UNIQUE` e índices únicos parciais:

- estoque nunca negativo;
- atendente, cozinha e gerente sempre com unidade; cliente e admin sem;
- no máximo um consentimento ativo por finalidade, o que permite revogar e conceder de novo sem perder o histórico;
- um pedido só gera crédito de pontos uma vez.

Se um bug passar pelo código, o banco ainda recusa o dado inválido.

Também conferi que o banco criado pelas migrations bate com o DER, coluna por coluna, nas 12 tabelas. Nesse processo descobri que o `downgrade` gerado pelo Alembic não remove os tipos `ENUM` do PostgreSQL, então acrescentei essa parte à mão na migration.

## 11. Dados pessoais só o necessário (LGPD)

- Cadastro com nome, e-mail e senha (guardada como hash Argon2). Sem CPF, telefone ou data de nascimento, porque o sistema não precisa deles.
- Token JWT com id, perfil e unidade, sem nome nem e-mail.
- Respostas com schemas próprios de saída, então a senha e o hash nunca aparecem.
- E-mails mascarados na auditoria (`maria@x.com` vira `m***@x.com`).
- Pedido de balcão pode ser anônimo.

## 12. Testes

São 105 testes com pytest, rodando num banco separado (`raizes_nordeste_test`) que é recriado pelas migrations a cada execução, o que também testa as próprias migrations. O banco de desenvolvimento não é tocado.

Um dos testes percorre o fluxo inteiro sem atalhos: o atendente registra o pedido no balcão, o pagamento é aprovado, a cozinha prepara e o atendente entrega. No fim, a auditoria mostra a sequência `AGUARDANDO_PAGAMENTO → PAGO → EM_PREPARO → PRONTO → ENTREGUE`.

Quando adicionei os testes de pagamento, um teste antigo começou a falhar. A API estava certa: o problema era que os testes novos consumiam o estoque do seed antes dele. Resolvi com uma reposição de estoque no banco de teste, para que nenhum teste dependa da ordem em que roda.

A coleção Postman complementa os testes automatizados: são 40 requisições e 158 verificações, que conferem status, código de erro, campos da resposta e regras como "o total do pedido é a soma dos subtotais". Um teste geral da coleção confere que toda resposta de erro segue o formato padrão e traz o `X-Request-Id`.

## O que eu levo deste projeto

- Testar contra o banco real encontra problemas que a leitura do código não encontra.
- Uma decisão de negócio fica muito mais sólida quando um teste prova que ela funciona.
- Revisar a documentação do Swagger também faz parte de testar.
- O banco deve proteger as regras críticas, e não só a aplicação.
- Segurança e LGPD aparecem em detalhes pequenos: a mensagem do login, o conteúdo do token, o mascaramento na auditoria.
- Testes não podem depender da ordem em que rodam.
