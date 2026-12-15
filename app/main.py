"""Ponto de entrada da API. Aqui só se monta a aplicação: nenhuma regra de negócio."""
import logging

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app.api.errors import registrar_handlers
from app.api.middleware import registrar_middlewares
from app.api.routers import auditoria, auth, health, pagamentos, pedidos, usuarios
from app.core.config import get_settings

settings = get_settings()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "API REST da rede de lanchonetes **Raízes do Nordeste**.\n\n"
        "Fluxo crítico (MVP): Pedido → Pagamento mock → Atualização de status.\n\n"
        "**Como autenticar:** faça `POST /auth/login`, copie o `accessToken` e clique em **Authorize**.\n\n"
        "Todos os erros seguem o mesmo formato: `error`, `message`, `details`, `timestamp`, `path`, `requestId`."
    ),
)

registrar_middlewares(app)
registrar_handlers(app)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(usuarios.router)
app.include_router(pedidos.router)
app.include_router(pagamentos.router)
app.include_router(auditoria.router)


@app.get("/", include_in_schema=False)
def raiz() -> RedirectResponse:
    """Quem abre o endereço base cai direto na documentação."""
    return RedirectResponse(url="/docs")
