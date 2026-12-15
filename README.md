# API Raízes do Nordeste

API REST (back-end) da rede de lanchonetes nordestinas **Raízes do Nordeste**, com matriz, várias unidades e atendimento multicanal (APP, TOTEM, BALCÃO, PICKUP, WEB).

**Fluxo crítico (MVP):** Pedido → Pagamento mock → Atualização de status.

> **Status:** ✅ fluxo crítico completo: Pedido → Pagamento mock → Atualização de status, com autenticação, auditoria e 105 testes automatizados.
> **Etapa atual:** documentação final (PDF).

## Progresso

| Fase | Etapa | Situação |
|---|---|---|
| Semana 1 — Análise e modelagem | Setup do projeto + requisitos | ✅ Concluída |
| | Casos de uso + feature crítica | ✅ Concluída |
| | DER + diagrama de classes + sequência | ✅ Concluída |
| | Contrato da API | ✅ Concluída |
| Semana 2 — Implementação do MVP | Base: models, migrations, seed | ✅ Concluída |
| | Autenticação JWT + erro padrão | ✅ Concluída |
| | Pedidos (criação, listagem, status) + consulta de auditoria | ✅ Concluída |
| | Pagamento mock (fecha o fluxo crítico) | ✅ Concluída |
| Semana 3 — Segurança, testes e documentação | Auditoria | ✅ Concluída (junto com os pedidos) |
| | Consentimento LGPD, fidelidade e estoque manual | 📄 Modelados no banco e documentados como proposta |
| | Coleção Postman + Swagger completo | ✅ Concluída |
| | README final e PDF | ⏳ |

## Stack

| Camada | Ferramenta |
|---|---|
| Linguagem | Python 3.12+ (testado até o 3.14) |
| API e Swagger | FastAPI |
| Validação | Pydantic v2 |
| ORM / migrations | SQLAlchemy 2.0 / Alembic |
| Banco | PostgreSQL 16 (Docker) |
| Auth | PyJWT + argon2 (pwdlib) |
| Testes | pytest + httpx · coleção Postman |

## Requisitos

- Python 3.12 ou superior
- Docker e Docker Compose (no Windows, Docker Desktop aberto)
- Git

## Como rodar

```bash
# 1. Clonar
git clone https://github.com/lucasdelegredo/raizes-nordeste-api.git
cd raizes-nordeste-api

# 2. Variáveis de ambiente
cp .env.example .env              # Windows: copy .env.example .env

# 3. Subir o banco
docker compose up -d

# 4. Ambiente virtual e dependências
python -m venv .venv
source .venv/bin/activate         # Windows (PowerShell): .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 5. Criar as tabelas (migrations) e popular com dados de teste (seed)
alembic upgrade head
python -m seeds.run

# 6. Iniciar a API
uvicorn app.main:app --reload
```

Para conferir se está tudo funcionando, acesse http://localhost:8000/health. Ele deve responder `"database": "ok"`.

### Banco de dados

| Comando | O que faz |
|---|---|
| `alembic upgrade head` | Cria ou atualiza as tabelas até a última migration |
| `alembic downgrade base` | Remove todas as tabelas (volta o banco a zero) |
| `alembic current` | Mostra em qual migration o banco está |
| `python -m seeds.run` | Insere os dados de teste. Pode rodar várias vezes: só cria o que ainda não existe |

Para **zerar o banco** e começar do início: `alembic downgrade base`, depois `alembic upgrade head` e `python -m seeds.run`.

### Dados de teste (seed)

Senha de **todos** os usuários: `Senha@123` (somente para desenvolvimento).

| Perfil | E-mail | Unidade |
|---|---|---|
| ADMIN | `admin@raizes.com` | — (rede inteira) |
| GERENTE | `gerente.recife@raizes.com` | 1 — Raízes Boa Viagem (Recife) |
| ATENDENTE | `atendente.recife@raizes.com` | 1 — Raízes Boa Viagem (Recife) |
| COZINHA | `cozinha.recife@raizes.com` | 1 — Raízes Boa Viagem (Recife) |
| GERENTE | `gerente.fortaleza@raizes.com` | 2 — Raízes Fortaleza Centro |
| ATENDENTE | `atendente.fortaleza@raizes.com` | 2 — Raízes Fortaleza Centro |
| CLIENTE | `cliente@raizes.com` | — |
| CLIENTE | `cliente2@raizes.com` | — |

Também são criadas 3 unidades (Recife e Salvador com cozinha completa, Fortaleza em formato reduzido) e 10 produtos com cardápio e estoque por unidade (50 de cada). Casos preparados para os testes:
- **Estoque insuficiente (T08):** "Bolo de macaxeira" (produto 5) na unidade 1 começa com só **2** unidades.
- **Preço regional:** "Tapioca de carne de sol" custa R$ 14,90 em Fortaleza e R$ 15,90 nas demais.
- **Produto sazonal:** "Pamonha" está no cardápio, mas indisponível.
- **Cardápio reduzido:** Fortaleza não vende "Cuscuz com charque" nem "Café da manhã completo".

## Documentação da API (Swagger)

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- Health check: http://localhost:8000/health

O Swagger é gerado automaticamente a partir do código e acompanha o [contrato da API](docs/contrato-api.md) conforme os endpoints são implementados.

## Autenticação

1. Faça login em `POST /auth/login` com um dos [usuários de teste](#dados-de-teste-seed).
2. Copie o `accessToken` da resposta.
3. Envie-o no cabeçalho `Authorization: Bearer <accessToken>`. No Swagger, clique em **Authorize** e cole o token.

O token vale 60 minutos. O segredo de assinatura (`JWT_SECRET` no `.env`) precisa ter **pelo menos 32 caracteres**; a API não inicia com um segredo menor. Para gerar um:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Padrão de erro

Toda falha, inclusive 401, 403, 404, 405 e 422, responde no mesmo formato:

```json
{
  "error": "VALIDACAO",
  "message": "Um ou mais campos são inválidos.",
  "details": [ { "field": "email", "issue": "E-mail inválido" } ],
  "timestamp": "2026-12-07T23:40:00Z",
  "path": "/usuarios",
  "requestId": "7f3c2a9e-5b1d-4c8e-9a2f-1d6e8b4c3a10"
}
```

O catálogo completo de códigos está no [contrato da API](docs/contrato-api.md#41-catálogo-de-códigos-de-erro). Cada resposta traz o cabeçalho `X-Request-Id`, que o cliente também pode enviar para rastrear a requisição.

## Pagamento mock

A API não processa pagamentos: ela solicita a um gateway externo, registra a tentativa e atualiza o pedido. Na entrega, o gateway é um **mock** com respostas determinísticas, escolhidas pelo campo `tokenPagamento`:

| `tokenPagamento` | Resultado |
|---|---|
| `tok_aprovado` | `201`, pagamento APROVADO, pedido vai para PAGO |
| `tok_recusado` | `201`, pagamento RECUSADO, pedido continua aguardando. Na **3ª recusa** o pedido é cancelado e o estoque volta |
| `tok_timeout` | `502 GATEWAY_INDISPONIVEL`, pedido inalterado; pode repetir com a mesma chave |

O cabeçalho `Idempotency-Key` é obrigatório: repetir a mesma chave devolve o mesmo pagamento (`200`), sem cobrar de novo. O gateway fica atrás da interface `PaymentGateway` (`app/domain/pagamentos.py`); trocar o mock por um gateway real exige mudar só `get_gateway_pagamento` em `app/api/deps.py`.

## Testes

```bash
pytest -v
```

São **105 testes automatizados** (autenticação, usuários, pedidos, pagamentos, auditoria, padrão de erro e coerência do Swagger), incluindo o **fluxo crítico completo** (pedido → pagamento → preparo → entrega) e um teste de **concorrência** que comprova que dois pedidos simultâneos não vendem a mesma última unidade.

Os testes automatizados usam um **banco separado**, `raizes_nordeste_test`, no mesmo PostgreSQL do Docker. Ele é criado automaticamente, recriado pelas migrations e populado pelo seed a cada execução, sem tocar nos dados de desenvolvimento. Basta o container do banco estar rodando.


## Coleção Postman

A coleção fica em [`docs/postman/raizes-nordeste.postman_collection.json`](docs/postman/raizes-nordeste.postman_collection.json): **40 requisições** em 5 pastas (Auth, Pedidos, Pagamento, Auditoria, Erros), com **158 verificações automáticas**. Os nomes que começam com T01–T17 correspondem ao [plano de testes](docs/plano-de-testes.md).

**Como executar:**
1. Com a API rodando e o seed aplicado, abra o Postman → **Import** → selecione o arquivo da coleção.
2. Clique na coleção → **Run** e execute na ordem das pastas. A pasta **1. Auth** faz login com cada perfil e guarda os tokens em variáveis (`{{tokenCliente}}`, `{{tokenAtendente}}`, …); as pastas seguintes os usam.
3. Se a API estiver em outro endereço, ajuste a variável `{{baseUrl}}` (padrão `http://localhost:8000`) na aba *Variables* da coleção.

Pela linha de comando, com o [Newman](https://www.npmjs.com/package/newman) (opcional):

```bash
npx newman run docs/postman/raizes-nordeste.postman_collection.json
```

A coleção pode ser executada várias vezes seguidas sem zerar o banco. Para voltar ao estado inicial: `alembic downgrade base`, `alembic upgrade head` e `python -m seeds.run`.

## Arquitetura

```
app/
├── domain/          # entidades, regras puras, enums (CanalPedido, StatusPedido)
├── application/     # casos de uso (criar_pedido, pagar_pedido...)
├── infrastructure/
│   ├── db/          # models SQLAlchemy, sessão, repositórios
│   ├── payment/     # gateway de pagamento mock (atrás de interface)
│   └── audit/       # gravação de auditoria
├── api/
│   ├── routers/     # um arquivo por recurso
│   └── schemas/     # contratos Pydantic de request/response
├── core/            # configuração
└── main.py
```

Regra central: **routers não contêm regra de negócio**. Eles recebem o request e chamam o caso de uso, e quem decide é o domínio.

## Documentos

| Documento | Conteúdo |
|---|---|
| [Requisitos](docs/requisitos.md) | RF e RNF, com priorização (implementado / simplificado / documentado) |
| [Casos de uso](docs/casos-de-uso.md) | Atores, diagrama, feature crítica "Realizar Pedido + Solicitar Pagamento" e regras de negócio (RN01–RN13) |
| [Modelagem](docs/modelagem.md) | DER, diagrama de classes, diagrama de sequência e decisões de modelagem |
| [Contrato da API](docs/contrato-api.md) | Rotas, perfis, exemplos de request/response, status codes, padrão de erro e situação de cada endpoint na entrega |
| [Plano de testes](docs/plano-de-testes.md) | Cenários T01–T17 com pré-condição, entrada, saída esperada e evidência na coleção Postman |
| [Destaques técnicos](docs/destaques-tecnicos.md) | Decisões e resultados técnicos com as evidências (rastreabilidade, concorrência, idempotência…) |

Diagramas em `docs/diagramas/`:

| Diagrama | Arquivo |
|---|---|
| Casos de uso | [casos-de-uso.png](docs/diagramas/casos-de-uso.png) |
| DER | [der.png](docs/diagramas/der.png) |
| Classes (domínio) | [classes.png](docs/diagramas/classes.png) |
| Sequência do fluxo crítico | [sequencia.png](docs/diagramas/sequencia.png) |
