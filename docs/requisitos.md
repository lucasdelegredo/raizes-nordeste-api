# Análise e Requisitos — API Raízes do Nordeste

Versão 1.0 — 15/12/2026 (situação final da entrega)

## Legenda de prioridade

| Nível | Significado |
|---|---|
| **Implementado** | Código e testes (pytest e coleção Postman). Faz parte do MVP. |
| **Simplificado** | Implementado em versão reduzida, com a limitação explicada. |
| **Proposto** | Analisado, modelado e documentado (contrato e tabelas no banco), sem implementação nesta entrega. |

**Critério de priorização:** é implementado tudo o que é necessário para fechar o fluxo crítico (Pedido → Pagamento mock → Atualização de status) e o que o roteiro exige em qualquer fluxo (persistência real, autenticação JWT com perfis, erro padronizado, auditoria). Fica como proposta o que agrega valor de negócio sem bloquear o fluxo crítico.

**Resumo:** RF — 15 implementados, 1 simplificado, 11 propostos · RNF — 14 implementados, 1 simplificado, 3 propostos.

## Requisitos Funcionais (RF)

| ID | Requisito | Prioridade | Justificativa |
|---|---|---|---|
| RF01 | Cadastrar cliente (nome, e-mail e senha) | Implementado | Base para pedidos identificados; cadastro público sempre com perfil CLIENTE |
| RF02 | Autenticar usuário e emitir token JWT | Implementado | Requisito mínimo do roteiro |
| RF03 | Controlar o acesso por perfil (CLIENTE, ATENDENTE, COZINHA, GERENTE, ADMIN) e por unidade | Implementado | Cada ator tem permissões próprias; funcionário só atua na própria unidade |
| RF04 | Listar e detalhar as unidades da rede | Proposto | Unidades vêm do seed e são validadas na criação do pedido; a consulta pela API fica proposta |
| RF05 | Gerenciar unidades (criar, editar, desativar) | Proposto | Não bloqueia o fluxo crítico; contrato definido e tabela modelada |
| RF06 | Manter o catálogo de produtos (CRUD, consulta paginada) | Proposto | Produtos vêm do seed; exclusão lógica já modelada (coluna ativo) |
| RF07 | Consultar o cardápio por unidade (preço e disponibilidade locais) | Proposto | O cardápio já é usado internamente na criação do pedido (preço e disponibilidade); a consulta pela API fica proposta |
| RF08 | Registrar entrada e saída manual de estoque | Proposto | As movimentações automáticas (reserva e estorno) estão implementadas; as manuais ficam propostas |
| RF09 | Consultar o saldo de estoque por unidade | Proposto | Saldo e histórico existem no banco; a consulta pela API fica proposta |
| RF10 | Bloquear a venda de produto sem estoque suficiente | Implementado | Regra do fluxo crítico (409 ESTOQUE_INSUFICIENTE), com travamento de linha |
| RF11 | Criar pedido com unidade, itens e canalPedido obrigatório | Implementado | Núcleo do fluxo crítico e da multicanalidade |
| RF12 | Calcular o total do pedido no servidor, com o preço do cardápio da unidade | Implementado | Nunca confiar em valor enviado pelo cliente |
| RF13 | Listar pedidos com filtros por canal, status e período, com paginação | Implementado | Rastreabilidade por canal; escopo automático por perfil |
| RF14 | Consultar o detalhe de um pedido | Implementado | Acompanhamento do pedido pelo cliente e pela loja |
| RF15 | Atualizar o status do pedido conforme a máquina de estados e o perfil | Implementado | Cozinha → preparo e pronto; atendente → entregue |
| RF16 | Cancelar pedido em estados permitidos, devolvendo o estoque | Implementado | Operação sensível e auditada |
| RF17 | Solicitar pagamento a um serviço externo (mock) e registrar cada tentativa | Implementado | Pagamento desacoplado; a rede não processa pagamentos |
| RF18 | Atualizar o pedido conforme o resultado do pagamento | Implementado | Fecha o fluxo crítico; 3ª recusa cancela o pedido |
| RF19 | Registrar e revogar consentimento LGPD (finalidade, versão do termo, data) | Proposto | Tabela modelada (um consentimento ativo por finalidade); endpoints propostos |
| RF20 | Acumular pontos de fidelidade por pedido pago | Proposto | Depende do consentimento; tabela de extrato modelada |
| RF21 | Consultar saldo e extrato e resgatar pontos | Proposto | Contrato definido; resgate como débito no extrato |
| RF22 | Registrar auditoria das ações sensíveis | Implementado | Criação, status, cancelamento e resultado de pagamento, na mesma transação |
| RF23 | Consultar os registros de auditoria | Implementado | Restrito a GERENTE e ADMIN |
| RF24 | Aplicar promoções e campanhas | Proposto | Desconto calculado pelo servidor na criação do pedido, uma promoção por pedido (a de maior benefício), com vigência por unidade e canal |
| RF25 | Controlar produtos sazonais (ex.: período junino) | Simplificado | Produto indisponível no cardápio não é vendido (409 PRODUTO_INDISPONIVEL); a janela automática por data fica proposta |
| RF26 | Emitir relatórios consolidados da matriz | Proposto | Consultas agregadas sobre pedidos e itens; proposta |
| RF27 | Cadastrar funcionários (somente ADMIN) | Implementado | Unidade obrigatória para ATENDENTE, COZINHA e GERENTE |

## Requisitos Não Funcionais (RNF)

| ID | Requisito | Prioridade | Como é atendido |
|---|---|---|---|
| RNF01 | Senhas armazenadas somente como hash | Implementado | Argon2 (pwdlib); senha nunca retornada |
| RNF02 | Autenticação por token nas rotas protegidas | Implementado | JWT de 60 minutos, assinado com segredo de 32+ caracteres |
| RNF03 | Autorização por perfil e por unidade | Implementado | Dependência exigir_perfis e regras de acesso no caso de uso |
| RNF04 | Nenhum dado sensível nas respostas | Implementado | Schemas de saída próprios; payloads do gateway não são expostos |
| RNF05 | Padrão único de erro em toda a API (inclusive 401, 403, 404 e 422) | Implementado | Handlers globais; mensagens em português com o campo afetado |
| RNF06 | Auditoria das ações sensíveis (quem, o quê, quando, antes e depois) | Implementado | Tabela auditoria, gravada na mesma transação |
| RNF07 | LGPD: minimização, consentimento e mascaramento | Simplificado | Minimização e mascaramento implementados; consentimento proposto |
| RNF08 | LGPD: retenção e anonimização | Proposto | Política descrita na seção 5 |
| RNF09 | Integração de pagamento desacoplada | Implementado | Interface PaymentGateway com implementação mock injetada |
| RNF10 | Tolerância a falhas no pagamento | Implementado | Idempotency-Key, timeout tratado como erro (502) e repetição segura |
| RNF11 | Consistência transacional e concorrência (pedido + estoque) | Implementado | Transação única e SELECT ... FOR UPDATE; teste de concorrência |
| RNF12 | Documentação OpenAPI/Swagger com exemplos e status codes | Implementado | Gerada pelo FastAPI em /docs; exemplos de erro por status |
| RNF13 | Reprodutibilidade do ambiente | Implementado | Docker Compose, .env.example, migrations, seed e README |
| RNF14 | Paginação em listagens | Implementado | Parâmetros page e limit (máximo de 100) |
| RNF15 | Desempenho e disponibilidade nos horários de pico | Proposto | Estratégia descrita na seção 2.7 |
| RNF16 | Escalabilidade para novas unidades | Proposto | Modelo já parametrizado por unidade; estratégia na seção 2.7 |
| RNF17 | Rastreabilidade das requisições | Implementado | X-Request-Id na resposta, no erro e na auditoria |
| RNF18 | Testabilidade e validação automatizada | Implementado | 105 testes (pytest) e coleção Postman com 158 verificações |

## Rastreabilidade com o plano de testes

| Teste | Requisitos cobertos |
|---|---|
| T01 Login válido | RF02 |
| T02 Acesso sem token | RNF02, RNF05 |
| T03 Perfil sem permissão | RF03, RF27, RNF03 |
| T04 `canalPedido` ausente | RF11, RNF05 |
| T05 Formato inválido | RF01, RF11, RNF05 |
| T06 Pedido válido | RF11, RF12 |
| T07 Produto/unidade inexistente | RF11 |
| T08 Estoque insuficiente | RF10, RNF11 |
| T09 Pagamento aprovado | RF17, RF18 |
| T10 Pagamento recusado | RF17, RF18 |
| T11 Filtro por canal | RF13 |
| T12 Transição inválida | RF15 |
| T13 Auditoria | RF22, RF23, RNF06, RNF17 |
| T14 Idempotência | RNF10 |
| T15 Gateway indisponível | RNF09, RNF10 |
| T17 Cancelamento devolve estoque | RF16 |

As decisões de modelagem que antes ficavam em aberto aqui foram resolvidas em [casos-de-uso.md](casos-de-uso.md) e [modelagem.md](modelagem.md).
